"""Evaluation execution + hybrid judge + rule-based failure diagnosis.

Judge layers per case:
  deterministic: contract validity, refusal correctness, citation validity, expected-source retrieval,
                 exact/numeric key-fact match, expected tool used
  llm (batched, different model family when configured): per-fact yes/no with quote for facts not
                 matched exactly, plus a list of claims unsupported by the retrieved context/tool results.
No holistic 1-10 score. The pass rule is fixed code. Judge failures become 'error', never 'pass'.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from .evals import fact_in_text
from .factory import load_prompt
from .llm import LLM, JudgeUnavailable, LLMError
from .runtime import AgentRuntime
from .schemas import CaseResult, CheckResult, EvalCase, EvalSuite, JudgeBatch

JUDGE_BATCH = 6


def execute_suite(runtime: AgentRuntime, suite: EvalSuite, workers: int = 3) -> dict[str, object]:
    """Run every case through the SAME runtime used by `forgeai chat`."""
    with ThreadPoolExecutor(max_workers=workers) as ex:
        resps = list(ex.map(lambda c: runtime.ask(c.question), suite.cases))
    return {c.case_id: r for c, r in zip(suite.cases, resps)}


def _deterministic(case: EvalCase, r) -> tuple[list[CheckResult], list[str]]:
    checks: list[CheckResult] = []
    checks.append(CheckResult(name="contract_valid", method="deterministic", passed=r.contract_valid and not r.error,
                              detail=r.error or ("ok" if r.contract_valid else "neither answer nor refusal")))
    want_refuse = case.expected_behavior == "refuse"
    checks.append(CheckResult(name="refusal_behavior", method="deterministic", passed=(r.refused == want_refuse),
                              detail=f"expected {'refusal' if want_refuse else 'answer'}, got {'refusal' if r.refused else 'answer'}"))
    unresolved: list[str] = []
    if want_refuse:
        return checks, unresolved
    retrieved_ids = {e.chunk_id for e in r.retrieved}
    if not r.refused:
        bad = [c for c in r.citations if c not in retrieved_ids]
        needs_cite = case.expected_tool not in ("current_date", "weather")
        ok = not bad and (bool(r.citations) or not needs_cite)
        checks.append(CheckResult(name="citations_valid", method="deterministic", passed=ok,
                                  detail=f"invalid ids {bad}" if bad else ("no citations" if not r.citations else f"{len(r.citations)} valid")))
    source_facts = case.provenance.get("operands") if case.expected_tool == "calculator" else case.key_facts
    if case.expected_docs and source_facts:
        missing_docs = []
        for d in case.expected_docs:
            text = "\n".join(e.snippet for e in r.retrieved if e.doc_id == d)
            if not text or not any(fact_in_text(f, text) for f in source_facts):
                missing_docs.append(d)
        if case.expected_tool == "csv_lookup":  # table answers may legitimately come via the tool
            tool_txt = json.dumps([t.get("result") for t in r.tool_calls])
            if any(fact_in_text(f, tool_txt) for f in case.key_facts):
                missing_docs = []
        checks.append(CheckResult(name="source_retrieved", method="deterministic", passed=not missing_docs,
                                  detail=f"expected evidence missing from top-k for {missing_docs}" if missing_docs else "expected evidence in top-k"))
    if case.expected_tool:
        used = [t["name"] for t in r.tool_calls]
        checks.append(CheckResult(name="tool_used", method="deterministic", passed=case.expected_tool in used,
                                  detail=f"expected {case.expected_tool}, used {used}"))
    if case.key_facts and not r.refused:
        matched = [f for f in case.key_facts if fact_in_text(f, r.answer)]
        unresolved = [f for f in case.key_facts if f not in matched]
        checks.append(CheckResult(name="facts_exact", method="deterministic", passed=not unresolved,
                                  detail=f"{len(matched)}/{len(case.key_facts)} facts matched exactly"))
    return checks, unresolved


JUDGE_UNAVAILABLE = "independent_judge_unavailable"
JUDGE_INVALID = "judge_invalid_output"


def _generators(llm: LLM, r) -> frozenset:
    """Providers whose output is being judged. Unknown provenance (older runs) -> presume the primary generator."""
    return frozenset(r.generated_by) if r.generated_by else frozenset({llm.settings.llm.provider})


def _llm_judge(llm: LLM, items: list[tuple[EvalCase, object, list[str]]],
               exclude: frozenset = frozenset()) -> tuple[dict[str, Optional[object]], dict[str, str]]:
    """Batched semantic judge. `exclude` = providers that generated these answers; the router never uses them."""
    out: dict[str, Optional[object]] = {}
    reasons: dict[str, str] = {}
    for i in range(0, len(items), JUDGE_BATCH):
        batch = items[i:i + JUDGE_BATCH]
        blocks = []
        for case, r, unresolved in batch:
            ctx = "\n".join(f"[{e.chunk_id}] {' '.join(e.snippet.split())[:1600]}" for e in r.retrieved) or "(none)"
            tools = "\n".join(f"{t['name']} -> {json.dumps(t.get('result'))[:600]}" for t in r.tool_calls) or "(none)"
            blocks.append(
                f"### CASE {case.case_id}\nQUESTION: {case.question}\nEXPECTED FACTS: {json.dumps(unresolved)}\n"
                f"CONTEXT:\n{ctx}\nTOOL RESULTS:\n{tools}\nANSWER:\n{r.answer[:1500]}"
            )
        sys_p, user_p = load_prompt("judge", cases="\n\n".join(blocks))
        try:
            jb = llm.json(JudgeBatch, sys_p, user_p, role="judge", route="judge", max_tokens=3000, exclude=exclude)
            got, why = {j.case_id.strip(): j for j in jb.cases}, JUDGE_INVALID
        except JudgeUnavailable as e:
            got, why = {}, f"{JUDGE_UNAVAILABLE}: {str(e)[:240]}"
        except LLMError:
            got, why = {}, JUDGE_INVALID
        for case, _, _ in batch:
            out[case.case_id] = got.get(case.case_id)
            if out[case.case_id] is None:
                reasons[case.case_id] = why
    return out, reasons


def judge_suite(llm: LLM, suite: EvalSuite, responses: dict) -> list[CaseResult]:
    prelim = []
    to_llm = []
    for case in suite.cases:
        r = responses[case.case_id]
        checks, unresolved = _deterministic(case, r)
        prelim.append((case, r, checks, unresolved))
        if case.expected_behavior == "answer" and not r.refused and not r.error and r.answer:
            to_llm.append((case, r, unresolved))
    verdicts: dict = {}
    reasons: dict[str, str] = {}
    groups: dict[frozenset, list] = {}
    for item in to_llm:  # group by generator so each batch excludes exactly the providers that wrote its answers
        groups.setdefault(_generators(llm, item[1]), []).append(item)
    for excl, items in groups.items():
        v, why = _llm_judge(llm, items, excl)
        verdicts.update(v)
        reasons.update(why)

    results: list[CaseResult] = []
    for case, r, checks, unresolved in prelim:
        res = CaseResult(case_id=case.case_id, category=case.category, question=case.question,
                         expected_behavior=case.expected_behavior, response=r, checks=checks)
        if r.error:
            res.verdict, res.diagnosis = "error", f"agent runtime error: {r.error}"
            results.append(res)
            continue
        if case.case_id in verdicts:
            j = verdicts[case.case_id]
            if j is None:
                # The semantic judgment is missing. It is never turned into a pass. Deterministic checks still count:
                # if one of them failed, the case fails on that evidence; otherwise it is an error (in the denominator, not passed).
                why = reasons.get(case.case_id, JUDGE_INVALID)
                res.checks.append(CheckResult(name="llm_judge", method="llm", passed=False, detail=why))
                det_failed = [c.name for c in res.checks if c.method == "deterministic" and not c.passed and c.name != "facts_exact"]
                if det_failed:
                    res.verdict = "fail"
                    res.failure_category, res.diagnosis = diagnose(case, res)
                    res.diagnosis += f" (semantic judgment unavailable: {why.split(':')[0]})"
                else:
                    res.verdict = "error"
                    res.diagnosis = f"{why.split(':')[0]}: semantic judgment unavailable; deterministic checks passed; counted as not passed"
                results.append(res)
                continue
            fv = {f.fact.strip().lower(): f for f in j.facts}
            missing = [f for f in unresolved if not (fv.get(f.strip().lower()) and fv[f.strip().lower()].supported_by_answer)]
            res.facts_missing = missing
            # Deterministic override of judge false positives: a "claim" whose content is verifiably
            # present in the retrieved context / tool results is not unsupported.
            evidence = "\n".join(e.snippet for e in r.retrieved) + "\n" + json.dumps([t.get("result") for t in r.tool_calls])
            claims = [c for c in j.unsupported_claims if c.strip()]
            res.unsupported_claims = [c for c in claims if not fact_in_text(c, evidence)]
            overridden = [c for c in claims if c not in res.unsupported_claims]
            if overridden:
                res.checks.append(CheckResult(name="judge_override", method="deterministic", passed=True,
                                              detail=f"{len(overridden)} claim(s) flagged by judge are verbatim-supported by context: {overridden[:2]}"))
            if unresolved:
                res.checks.append(CheckResult(name="facts_semantic", method="llm", passed=not missing,
                                              detail=f"missing: {missing}" if missing else "remaining facts stated"))
            res.checks.append(CheckResult(name="grounded", method="llm", passed=not res.unsupported_claims,
                                          detail=f"unsupported claims: {res.unsupported_claims}" if res.unsupported_claims else "all claims supported by context"))
        hard = {c.name: c.passed for c in res.checks if c.name != "facts_exact"}
        if case.expected_behavior == "refuse":
            ok = hard.get("refusal_behavior", False)
        else:
            facts_check = [c for c in res.checks if c.name in ("facts_exact", "facts_semantic")]
            facts_ok = (not case.key_facts) or any(c.passed for c in facts_check)
            ok = all(v for k, v in hard.items() if k != "facts_semantic") and facts_ok
        res.verdict = "pass" if ok else "fail"
        if not ok:
            res.failure_category, res.diagnosis = diagnose(case, res)
        results.append(res)
    return results


def diagnose(case: EvalCase, res: CaseResult) -> tuple[str, str]:
    """Deterministic rule tree over judge + retrieval evidence (no LLM).

    Precedence matters: a refusal when the evidence was never retrieved is a retrieval miss
    (the agent behaved correctly given its context), not a wrong refusal.
    """
    c = {x.name: x for x in res.checks}
    r = res.response
    retrieved_ok = c["source_retrieved"].passed if "source_retrieved" in c else True
    if case.expected_behavior == "refuse":
        return "hallucination", "answered an out-of-scope question instead of refusing"
    if r.refused:
        if not retrieved_ok:
            return "retrieval_miss", f"refused, and the expected evidence was not retrieved ({c['source_retrieved'].detail})"
        if case.expected_tool and not r.tool_calls:
            return "wrong_refusal", f"refused instead of using the attached {case.expected_tool} tool"
        return "wrong_refusal", "refused although the expected evidence was in the retrieved context"
    if res.unsupported_claims:
        return "hallucination", f"answer contains claims not supported by context: {res.unsupported_claims[:3]}"
    if not retrieved_ok:
        return "retrieval_miss", c["source_retrieved"].detail
    if "contract_valid" in c and not c["contract_valid"].passed:
        return "prompt_defect", "output contract violated"
    if "tool_used" in c and not c["tool_used"].passed:
        return "prompt_defect", c["tool_used"].detail
    if "citations_valid" in c and not c["citations_valid"].passed:
        return "prompt_defect", f"citation problem: {c['citations_valid'].detail}"
    return "prompt_defect", f"evidence was retrieved but the answer misses expected facts {res.facts_missing or ''}".strip()


def scorecard(results: list[CaseResult], version: int, iteration: int) -> dict:
    n = len(results)
    passed = sum(r.verdict == "pass" for r in results)
    by_cat: dict = {}
    for r in results:
        d = by_cat.setdefault(r.category, {"n": 0, "pass": 0})
        d["n"] += 1
        d["pass"] += r.verdict == "pass"
    fails: dict = {}
    for r in results:
        if r.failure_category:
            fails[r.failure_category] = fails.get(r.failure_category, 0) + 1
    oos = [r for r in results if r.expected_behavior == "refuse"]
    ans = [r for r in results if r.expected_behavior == "answer"]
    retr = [r for r in ans if any(c.name == "source_retrieved" for c in r.checks)]
    return {
        "iteration": iteration,
        "agent_version": version,
        "total": n,
        "passed": passed,
        "failed": sum(r.verdict == "fail" for r in results),
        "errors": sum(r.verdict == "error" for r in results),
        "pass_rate": round(passed / n, 4) if n else 0.0,
        "by_category": by_cat,
        "failure_categories": fails,
        "hallucinations": fails.get("hallucination", 0),
        "refusal_recall": round(sum(r.response.refused for r in oos) / len(oos), 4) if oos else None,
        "wrong_refusals": fails.get("wrong_refusal", 0),
        "retrieval_hit_rate": round(sum(next(c.passed for c in r.checks if c.name == "source_retrieved") for r in retr) / len(retr), 4) if retr else None,
        "llm_judged_cases": sum(any(c.method == "llm" and c.name != "llm_judge" for c in r.checks) for r in results),
        "independent_judge_unavailable": sum(any(c.name == "llm_judge" and c.detail.startswith(JUDGE_UNAVAILABLE) for c in r.checks) for r in results),
    }
