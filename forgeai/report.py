"""Final report, built ONLY from the stored run artifacts (every number computed here, never by an LLM).

`forgeai report <run_dir>` regenerates it at any time, proving it is derived from the evidence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


def _load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def _pct(x) -> str:
    return "n/a" if x is None else f"{x:.0%}"


_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def _nums(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(text or "")}


def attribute(r: dict) -> tuple[str, str]:
    """Where a failure most likely lies: agent / retrieval / judge / eval label. Fixed rules over stored evidence."""
    if r["verdict"] == "error":
        if any(c.get("name") == "llm_judge" and str(c.get("detail", "")).startswith("independent_judge_unavailable") for c in r.get("checks", [])):
            return "judge", ("No judge independent of the answer's provider was available. Deterministic checks passed, "
                             "but the semantic check could not run, so the case counts as not passed.")
        return "judge", "The judge or the runtime call failed, so the case could not be graded."
    resp = r.get("response") or {}
    if r["expected_behavior"] == "refuse" and not resp.get("refused"):
        retrieved = {x["chunk_id"]: x.get("snippet", "") for x in resp.get("retrieved", [])}
        cites = resp.get("citations", [])
        cited_text = " ".join(retrieved.get(c, "") for c in cites)
        if cites and all(c in retrieved for c in cites) and _nums(resp.get("answer", "")) <= _nums(cited_text) \
                and not r.get("unsupported_claims"):
            return "eval label (suspected)", ("The suite labelled this out of scope, but the agent's answer cites only retrieved chunks and every figure in it "
                                              "appears in those chunks. The corpus seems to cover this question, so the test label is the likely defect. Needs human confirmation.")
    if r.get("failure_category") == "retrieval_miss":
        return "retrieval", "The expected evidence was not in the retrieved context."
    return "agent", ""


def _judge_independence(d: Path, man: dict) -> str:
    """From logs/llm_calls.jsonl: which provider served each semantic-judge call vs the agent's provider."""
    log = d / "logs" / "llm_calls.jsonl"
    agent_p = (man.get("settings", {}).get("llm", {}) or {}).get("provider")
    if not log.exists() or not agent_p:
        return ""
    calls = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    judge = [c for c in calls if c.get("role") == "judge" and c.get("ok")]
    blocked = [c for c in calls if c.get("role") == "judge" and not c.get("ok") and "independent_judge_unavailable" in str(c.get("error"))]
    if not judge and not blocked:
        return ""
    same = [c for c in judge if c.get("provider") == agent_p]
    if not judge:
        return f"{len(blocked)} judge call(s) refused under the judge-independence policy (`independent_judge_unavailable`). No same-family judging."
    msg = f"{len(judge) - len(same)} of {len(judge)} judge batches ran on a different provider/model family from the agent ({agent_p})."
    if same:
        why = sorted({c.get("fallback_reason") or "?" for c in same})
        msg += (f" **{len(same)} batch(es) fell back to the agent's own family ({', '.join(why)})**, so the self-preference defence "
                "was weaker for those cases. Deterministic checks still applied. See logs/llm_calls.jsonl. "
                "(This run predates the judge-independence policy. Current code records `independent_judge_unavailable` instead.)")
    if blocked:
        msg += (f" {len(blocked)} judge call(s) were refused under the judge-independence policy "
                "(`independent_judge_unavailable`), and no same-family fallback was used.")
    return msg


def write_report(run_dir: Path | str) -> Path:
    d = Path(run_dir)
    man = _load(d / "manifest.json") or {}
    inv = _load(d / "document_inventory.json") or {}
    req = _load(d / "requirements.json")
    ground = _load(d / "groundability.json")
    tools = _load(d / "tool_selection.json")
    suite = _load(d / "eval_suite.json")
    final = _load(d / "final_agent.json")
    iters = sorted((d / "iterations").glob("iter_*"), key=lambda p: int(p.name.split("_")[1])) if (d / "iterations").exists() else []
    cards = [_load(i / "scorecard.json") for i in iters]
    actions = [_load(i / "action.json") for i in iters]

    L: list[str] = []
    L.append(f"# ForgeAI run report: `{d.name}`\n")
    status = man.get("status", "unknown")
    L.append(f"**Status:** {status}" + (f": {man.get('stop_reason')}" if man.get("stop_reason") else ""))
    if req:
        L.append(f"\n**Brief:** {req['brief']}\n")

    # ------------------------------------------------------------------ headline
    if cards:
        best = next((c for c in cards if final and c["agent_version"] == final["version"]), cards[-1])
        base = cards[0]
        L.append("## Headline\n")
        L.append(f"- Final agent: **version {final['version'] if final else '?'}** (`final_agent.json`), chosen as the best-scoring version, not simply the last one.")
        L.append(f"- Baseline pass rate (v0): **{_pct(base['pass_rate'])}** ({base['passed']}/{base['total']})")
        L.append(f"- Final pass rate: **{_pct(best['pass_rate'])}** ({best['passed']}/{best['total']}); errors: {best['errors']} (counted as not passed)")
        L.append(f"- Hallucinations in final agent: {best['hallucinations']}; out-of-scope refusal recall: {_pct(best['refusal_recall'])}; retrieval hit rate: {_pct(best['retrieval_hit_rate'])}")
        ju = best.get("independent_judge_unavailable", 0)
        if ju:
            L.append(f"- **Independent judge unavailable for {ju} case(s)** in the final evaluation: their semantic check is recorded as "
                     "`independent_judge_unavailable` and they count as not passed. The pipeline does not fall back to the agent's own provider to judge.")
        jl = _judge_independence(d, man)
        if jl:
            L.append(f"- Judge independence: {jl}")
        if best["pass_rate"] >= 1.0:
            L.append("- **Warning:** a 100% score means the generated suite may be too easy for this agent. Treat it with suspicion, and read the eval suite before trusting it.")
        L.append("")

    # ------------------------------------------------------------------ scorecard table
    if cards:
        cats = sorted({k for c in cards for k in c["by_category"]})
        L.append("## Per-iteration scorecard\n")
        L.append("Each candidate branches from the best version so far (`based on`). A reverted candidate is kept on disk as evidence but never becomes the parent of a later one.\n")
        L.append("| iter | agent v | based on | change | decision | pass rate | passed | errors | halluc. | wrong refusals | retrieval hit | " + " | ".join(cats) + " |")
        L.append("|" + "---|" * (11 + len(cats)))
        lineage = []
        best_v = None
        for c, a in zip(cards, actions):
            ch = f"`{a['target_field']}` ({a['category']})" if a else "baseline"
            dec = a["decision"] if a else "-"
            parent = f"v{best_v}" if (a and best_v is not None) else "-"
            if not a or a["decision"] == "kept":
                best_v = c["agent_version"]
            lineage.append(f"v{c['agent_version']}" + (f" ({dec}, from {parent})" if a else " (baseline)"))
            per = " | ".join(f"{c['by_category'].get(k, {}).get('pass', 0)}/{c['by_category'].get(k, {}).get('n', 0)}" for k in cats)
            L.append(f"| {c['iteration']} | v{c['agent_version']} | {parent} | {ch} | {dec} | {_pct(c['pass_rate'])} | {c['passed']}/{c['total']} | {c['errors']} | {c['hallucinations']} | {c['wrong_refusals']} | {_pct(c['retrieval_hit_rate'])} | {per} |")
        L.append("")
        L.append("Version lineage: " + " → ".join(lineage) + (f". Final: **v{final['version']}**." if final else ""))
        corr = man.get("artifact_corrections")
        if corr:
            L.append("\n**Artifact corrections applied after the run** (labels only; no result or score was changed):")
            L += [f"- {x}" for x in corr]
        L.append("")

    # ------------------------------------------------------------------ optimization log
    acts = [a for a in actions if a]
    if acts:
        L.append("## Optimization log (targeted changes)\n")
        for a in acts:
            L.append(f"### Iteration {a['iteration']}: {a['category']} → `{a['target_field']}` ({a['decision']})")
            L.append(f"- Why: {a['rationale']}")
            L.append(f"- Cases addressed: {', '.join(a['addressed_cases'])}")
            L.append(f"- Score before → after: {_pct(a['score_before'])} → {_pct(a['score_after'])}")
            L.append(f"- Fixed: {', '.join(a['fixed']) or 'none'}; regressed: {', '.join(a['regressed']) or 'none'}")
            L.append(f"- Leakage guard: {a['leakage_check']}")
            if isinstance(a["before"], str) and len(str(a["before"])) > 40:
                L.append(f"\n<details><summary>Diff</summary>\n\n**Before:**\n\n> {a['before']}\n\n**After:**\n\n> {a['after']}\n\n</details>\n")
            else:
                L.append(f"- Change: `{a['before']}` → `{a['after']}`")
            L.append("")
    elif cards:
        L.append(f"## Optimization log\n\nNo optimization action was applied: {man.get('stop_reason', '')}.\n")

    # ------------------------------------------------------------------ remaining failures
    if final and iters:
        fin_iter = next((i for i, c in zip(iters, cards) if c["agent_version"] == final["version"]), iters[-1])
        res = _load(fin_iter / "results.json")
        bad = [r for r in res if r["verdict"] != "pass"]
        L.append(f"## What still fails, and why ({len(bad)} of {len(res)} cases)\n")
        if bad:
            L.append("`failure category` is what the optimizer acted on (one of the four allowed categories). `attribution` says where the fault most likely lies: "
                     "**agent**, **retrieval**, **judge** (the judge call failed or could not decide), or **eval label** (the generated test itself looks wrong). "
                     "Attribution is computed by fixed rules from the stored evidence. It never changes the score: the frozen suite is scored as generated.\n")
            L.append("| case | type | verdict | failure category | attribution | diagnosis (from deterministic rules + judge evidence) |")
            L.append("|---|---|---|---|---|---|")
            for r in bad:
                q = r["question"].replace("|", "/")[:90]
                diag = r["diagnosis"].replace("|", "/")[:220]
                who, why = attribute(r)
                L.append(f"| {r['case_id']}: {q} | {r['category']} | {r['verdict']} | {r['failure_category'] or '-'} | {who} | {diag}{'. ' + why if why else ''} |")
            L.append("")
            counts: dict = {}
            for r in bad:
                k = attribute(r)[0]
                counts[k] = counts.get(k, 0) + 1
            L.append("Attribution summary: " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) + "\n")
            L.append("Why these remain: the optimizer may make at most 3 targeted changes and may only touch the fields allowed for each failure category. "
                     "Changes that did not improve the score were reverted. Failure categories with no applicable action left are listed above. "
                     "Some failures may also be judge or eval-generation errors. The eval suite is model-generated and was not hand-checked.\n")
        else:
            L.append("None. See the warning above about suites that are too easy.\n")

    notes = _load(d / "review_notes.json")
    if notes:
        L.append("## Human review notes (not used in scoring)\n")
        L.append("Written in a post-run review (by the developer with Claude Code) after reading the stored evidence. These notes explain results. They do not change any verdict or score.\n")
        for n in notes.get("notes", []):
            L.append(f"- **{n['case_id']}** ({n['classification']}): {n['note']}")
        L.append("")

    # ------------------------------------------------------------------ requirements / groundability
    if ground:
        L.append("## Groundability guard\n")
        L.append(f"Verdict: **{ground['verdict']}**, with {_pct(ground['supported_ratio'])} of must-answer topics supported by documents or tools.\n")
        L.append("| topic | status | evidence | rationale |")
        L.append("|---|---|---|---|")
        for t in ground["topics"]:
            ev = ", ".join(e["chunk_id"] for e in t["evidence"][:2])
            L.append(f"| {t['topic_id']} {t['topic']} | {t['status']} | {ev} | {t['rationale'][:150]} |")
        if ground["scope_adjustments"]:
            L.append("\n**Scope narrowed** (so the agent refuses these instead of hallucinating):")
            L += [f"- {s}" for s in ground["scope_adjustments"]]
        if ground["unsupported_requests"]:
            L.append("\n**Requested capabilities that no document or tool provides:**")
            L += [f"- {s}" for s in ground["unsupported_requests"]]
        L.append("")
    if req:
        L.append("## Intake\n")
        L.append(f"- Purpose: {req['purpose']}\n- Audience: {req['audience']}\n- Tone: {req['tone']}")
        L.append(f"- Clarifying questions asked: {len(req['clarifications'])} (limit 5, enforced in code)")
        for c in req["clarifications"]:
            L.append(f"  - Q: {c['question']}\n    - A ({c['answered_by']}): {c['answer']}")
        if req["assumptions"]:
            L.append(f"- **{len(req['assumptions'])} answers are assumptions**: no human answered (unattended mode).")
        L.append("")
    if tools:
        L.append("## Tool selection (deny by default)\n")
        L.append("| tool | selected | reason |")
        L.append("|---|---|---|")
        for t in tools["decisions"]:
            L.append(f"| {t['tool']} | {'yes' if t['selected'] else 'no'} | {t['reason'][:200]} |")
        L.append("")
    if suite:
        L.append("## Generated eval suite\n")
        cov = suite["coverage"]
        L.append(f"- {len(suite['cases'])} valid cases (minimum 20): " + ", ".join(f"{k}={v}" for k, v in cov.get("by_category", {}).items()))
        L.append(f"- {len(suite['rejected'])} generated cases were rejected by validation (key facts not found verbatim in the source, duplicates, unverifiable tool operands). See `eval_suite.json`.")
        L.append(f"- Generation prompts: `forgeai/prompts/eval_*.md`. The suite was frozen before optimization (sha256 `{man.get('eval_suite_sha256', '')[:16]}…`, checked after every iteration).")
        if not cov.get("multi_doc_possible", True):
            L.append("- Multi-document cases: not applicable (the corpus has a single usable document).")
        L.append("")
    docs = inv.get("documents", [])
    if docs:
        L.append("## Documents\n")
        for x in docs:
            L.append(f"- `{x['rel_path']}`: {x['status']}" + (f" ({x['note']})" if x.get("note") else ""))
        L.append("")

    # ------------------------------------------------------------------ limitations
    usage = man.get("llm_usage", {})
    L.append("## Known limitations of this evaluation\n")
    L += [
        "- The eval cases, the agent and the factory prompts come from LLMs. Similar models can share blind spots, so the score is a measurement and not proof.",
        "- The semantic judge runs on a different model family from the agent (when one is configured) and answers per-fact yes/no questions, not a holistic score. It has not been calibrated against human labels in this run.",
        "- Retrieval is lexical (BM25). Questions phrased with synonyms that never appear in the documents can be missed.",
        "- The optimizer was tuned and scored on the same suite. With no held-out split, the final score may be optimistic.",
        "- Scanned PDFs (no text layer) and unsupported file types are skipped and listed above.",
        f"- LLM usage: {usage.get('calls', '?')} calls ({usage.get('by_provider', {})}), {usage.get('cache_hits', 0)} cache hits, {usage.get('fallbacks', 0)} provider fallbacks. Elapsed: {man.get('elapsed_s', '?')}s.",
    ]
    out = d / "final_report.md"
    out.write_text("\n".join(L) + "\n")
    return out
