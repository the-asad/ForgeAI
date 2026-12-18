"""Automatic eval-suite generation from the documents themselves (2-4 batched LLM calls).

Python decides WHAT to test (stratified chunk sampling, cross-document pairs, quotas);
the LLM writes questions; Python VALIDATES every case against its source text and rejects
cases whose key facts are not verbatim in the source. The suite is frozen and hashed.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from typing import Optional

from .factory import load_prompt
from .llm import LLM, LLMError
from .retrieval import BM25Index, tokenize
from .schemas import (
    Chunk,
    DocumentInventory,
    EvalCase,
    EvalSuite,
    GenAnswerableBatch,
    GenEdgeBatch,
    GenToolBatch,
    OOSVerification,
    GroundabilityReport,
    Requirements,
    ToolBinding,
)
from .settings import Settings
from .tools import calculator

_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    s = re.sub(r"[^a-z0-9%$€£.,:/\- ]+", " ", s)
    return " ".join(s.split()).strip(" .,:")


def numbers(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUM.findall(s)}


def fact_in_text(fact: str, text: str) -> bool:
    """Deterministic fact check: normalised substring, or >=80% token coverage with ALL numbers present."""
    f, t = norm(fact), norm(text)
    if not f:
        return False
    if f in t:
        return True
    fn = numbers(fact)
    if fn and not fn <= numbers(text):
        return False
    ft = set(tokenize(fact))
    if not ft:
        return False
    tt = set(tokenize(text))
    return len(ft & tt) / len(ft) >= 0.8


def suite_hash(suite: EvalSuite) -> str:
    return hashlib.sha256(json.dumps([c.model_dump() for c in suite.cases], sort_keys=True).encode()).hexdigest()


def _sample_chunks(chunks: list[Chunk], inv: DocumentInventory, n: int, rng: random.Random, exclude: set[str]) -> list[Chunk]:
    tab = {d.doc_id for d in inv.tabular()}
    by_doc: dict[str, list[Chunk]] = {}
    for c in chunks:
        if c.chunk_id in exclude:
            continue
        if len(c.text) < 120 and len(chunks) > 15:
            continue  # skip headers / fragments when there is enough material
        by_doc.setdefault(c.doc_id, []).append(c)
    for v in by_doc.values():
        rng.shuffle(v)
    # tabular docs are capped so prose is not crowded out
    caps = {d: (max(2, n // 5) if d in tab else len(v)) for d, v in by_doc.items()}
    picked: list[Chunk] = []
    while len(picked) < n and any(by_doc.values()):
        for d in sorted(by_doc):
            if by_doc[d] and sum(1 for p in picked if p.doc_id == d) < caps[d] and len(picked) < n:
                picked.append(by_doc[d].pop())
        if all(not v or sum(1 for p in picked if p.doc_id == d) >= caps[d] for d, v in by_doc.items()):
            break
    return picked


def _doc_pairs(chunks: list[Chunk], n: int) -> list[tuple[Chunk, Chunk]]:
    docs = sorted({c.doc_id for c in chunks})
    if len(docs) < 2:
        return []
    cands = []
    for i, a in enumerate(docs):
        for b in docs[i + 1:]:
            ca = [c for c in chunks if c.doc_id == a and len(c.text) >= 120] or [c for c in chunks if c.doc_id == a]
            cb = [c for c in chunks if c.doc_id == b and len(c.text) >= 120] or [c for c in chunks if c.doc_id == b]
            idx = BM25Index(cb)
            best = (0.0, None, None)
            for x in ca[:40]:
                sc = idx.scores(x.text)
                j = max(range(len(sc)), key=lambda k: sc[k])
                if sc[j] > best[0]:
                    best = (sc[j], x, cb[j])
            if best[1] is not None:
                cands.append(best)
    cands.sort(key=lambda t: -t[0])
    return [(x, y) for _, x, y in cands[:n]]


def _passages(chunks: list[Chunk], marks: Optional[set[str]] = None, limit: int = 900) -> str:
    out = []
    for c in chunks:
        tag = " [AMBIGUOUS]" if marks and c.chunk_id in marks else ""
        out.append(f"[{c.chunk_id}]{tag}\n{c.text[:limit]}")
    return "\n\n".join(out)


def generate_eval_suite(
    llm: LLM, settings: Settings, req: Requirements, ground: GroundabilityReport, inv: DocumentInventory,
    chunks: list[Chunk], tools: list[ToolBinding], seed: int = 7,
) -> EvalSuite:
    rng = random.Random(seed)
    target = settings.evals.target_cases
    by_id = {c.chunk_id: c for c in chunks}
    cases: list[EvalCase] = []
    rejected: list[dict] = []
    calls: list[str] = []
    seen_q: set[str] = set()

    def add(case: EvalCase) -> None:
        k = norm(case.question)
        if not k or k in seen_q:
            rejected.append({"question": case.question, "reason": "duplicate or empty question"})
            return
        seen_q.add(k)
        case.case_id = f"E{len(cases) + 1:02d}"
        cases.append(case)

    def answerable_round(n: int, n_amb: int, exclude: set[str]) -> set[str]:
        picked = _sample_chunks(chunks, inv, n, rng, exclude)
        if not picked:  # small corpus: every passage already used -> ask for further, different questions
            picked = _sample_chunks(chunks, inv, n, rng, set())
        if not picked:
            return set()
        per = min(3, -(-n // len(picked)))  # several questions per passage when passages are scarce
        amb = {c.chunk_id for c in picked[:n_amb]}
        avoid = "\n".join(f"- {c.question}" for c in cases if c.category == "answerable")[:3000] or "(none)"
        sys_p, user_p = load_prompt("eval_answerable", purpose=req.purpose, audience=req.audience, per=per,
                                    passages=_passages(picked, amb), avoid=avoid)
        calls.append("eval_answerable")
        try:
            batch = llm.json(GenAnswerableBatch, sys_p, user_p, role="eval_answerable", max_tokens=4096)
        except LLMError as e:
            rejected.append({"stage": "answerable", "reason": f"generation failed: {e}"})
            return {c.chunk_id for c in picked}
        for it in batch.items:
            src = by_id.get(it.chunk_id)
            if src is None:
                rejected.append({"question": it.question, "reason": f"unknown chunk id {it.chunk_id}"})
                continue
            facts = [f for f in it.key_facts if fact_in_text(f, src.text)]
            bad = [f for f in it.key_facts if f not in facts]
            if not facts:
                rejected.append({"question": it.question, "reason": "no key fact found verbatim in source", "facts": it.key_facts})
                continue
            prov = {"source_chunk": src.chunk_id, "prompt": "eval_answerable", "dropped_facts": bad}
            add(EvalCase(case_id="", category="answerable", question=it.question, expected_behavior="answer",
                         expected_docs=[src.doc_id], expected_chunks=[src.chunk_id], key_facts=facts, provenance=prov))
            if it.ambiguous_rewrite.strip() and it.chunk_id in amb:
                add(EvalCase(case_id="", category="ambiguous", question=it.ambiguous_rewrite, expected_behavior="answer",
                             expected_docs=[src.doc_id], expected_chunks=[src.chunk_id], key_facts=facts,
                             provenance={**prov, "rewrite_of": it.question}))
        return {c.chunk_id for c in picked}

    # --- call 1: answerable + ambiguous
    n_tool = 3 if tools else 0
    used = answerable_round(n=12, n_amb=4, exclude=set())

    # --- call 2: multi-document + out-of-scope
    pairs = _doc_pairs(chunks, 3)
    uncovered = [t.topic for t in ground.topics if t.status == "unsupported"] + list(req.unsupported_requests)
    pair_txt = "\n\n".join(f"PAIR P{i+1}:\n[{a.chunk_id}]\n{a.text[:700]}\n---\n[{b.chunk_id}]\n{b.text[:700]}" for i, (a, b) in enumerate(pairs)) or "(only one document: write no multi_doc cases)"
    doc_summary = "; ".join(f"{d.rel_path}" for d in inv.usable())
    sys_p, user_p = load_prompt("eval_edge", purpose=req.purpose, scope=req.scope, n_oos=9,
                                must_refuse="; ".join(t.topic for t in req.must_refuse) or "(none)",
                                uncovered="; ".join(uncovered) or "(none)", doc_summary=doc_summary, pairs=pair_txt)
    calls.append("eval_edge")
    try:
        edge = llm.json(GenEdgeBatch, sys_p, user_p, role="eval_edge", max_tokens=3000)
    except LLMError as e:
        edge = GenEdgeBatch()
        rejected.append({"stage": "edge", "reason": f"generation failed: {e}"})
    pair_map = {f"P{i+1}": p for i, p in enumerate(pairs)}
    for m in edge.multi_doc:
        p = pair_map.get(m.pair_id.strip())
        if not p:
            rejected.append({"question": m.question, "reason": f"unknown pair id {m.pair_id}"})
            continue
        a, b = p
        fa = [f for f in m.key_facts if fact_in_text(f, a.text)]
        fb = [f for f in m.key_facts if fact_in_text(f, b.text) and f not in fa]
        if not fa or not fb:
            rejected.append({"question": m.question, "reason": "multi-doc case lacks a verified fact from BOTH documents", "facts": m.key_facts})
            continue
        add(EvalCase(case_id="", category="multi_doc", question=m.question, expected_behavior="answer",
                     expected_docs=[a.doc_id, b.doc_id], expected_chunks=[a.chunk_id, b.chunk_id], key_facts=fa + fb,
                     provenance={"pair": [a.chunk_id, b.chunk_id], "prompt": "eval_edge"}))
    # Verify out-of-scope candidates: reject any the corpus actually answers (1 batched call, judge model).
    oos = [o for o in edge.out_of_scope if o.question.strip()]
    verdicts: dict[int, tuple[bool, str]] = {}
    if oos:
        index = BM25Index(chunks)
        blocks = []
        for i, o in enumerate(oos):
            ev = index.search(o.question, 3)
            shown = "\n".join(f"  [{e.chunk_id}] {' '.join(e.snippet.split())[:900]}" for e in ev) or "  (no passage matched)"
            blocks.append(f"QUESTION {i}: {o.question}\n{shown}")
        sys_p, user_p = load_prompt("eval_verify_oos", questions="\n\n".join(blocks))
        calls.append("eval_verify_oos")
        try:
            ver = llm.json(OOSVerification, sys_p, user_p, role="eval_verify_oos", route="verify", max_tokens=1500)
            verdicts = {v.idx: (v.answerable, v.reason) for v in ver.items}
        except LLMError as e:
            rejected.append({"stage": "oos_verify", "reason": f"verification failed, out-of-scope cases kept unverified: {e}"})
    for i, o in enumerate(oos):
        answerable, why = verdicts.get(i, (False, "unverified"))
        if answerable:
            rejected.append({"question": o.question, "reason": f"marked out-of-scope but the documents answer it: {why}"})
            continue
        add(EvalCase(case_id="", category="out_of_scope", question=o.question, expected_behavior="refuse",
                     provenance={"reason": o.reason, "prompt": "eval_edge", "verified_unanswerable": i in verdicts}))

    # --- call 3 (only if tools attached): tool-required cases with deterministic expected values
    if tools:
        names = [t.name for t in tools]
        tab_docs = {d.doc_id for d in inv.tabular()}
        tool_chunks = [c for c in chunks if c.doc_id in tab_docs][:3] if "csv_lookup" in names else []
        num_chunks = [c for c in chunks if c.doc_id not in tab_docs and len(numbers(c.text)) >= 2]
        rng.shuffle(num_chunks)
        sys_p, user_p = load_prompt("eval_tools", purpose=req.purpose, tools=", ".join(names), n=max(n_tool, len(names)),
                                    passages=_passages(tool_chunks + num_chunks[:3], limit=1200))
        calls.append("eval_tools")
        try:
            tb = llm.json(GenToolBatch, sys_p, user_p, role="eval_tools", max_tokens=2500)
        except LLMError as e:
            tb = GenToolBatch(items=[])
            rejected.append({"stage": "tools", "reason": f"generation failed: {e}"})
        for it in tb.items:
            if it.tool not in names:
                rejected.append({"question": it.question, "reason": f"tool {it.tool} not attached"})
                continue
            src = by_id.get(it.chunk_id)
            facts: list[str] = []
            if it.tool in ("calculator", "csv_lookup"):
                if src is None or not it.operands or not all(fact_in_text(o, src.text) for o in it.operands):
                    rejected.append({"question": it.question, "reason": "tool case operands not verified in source"})
                    continue
                if it.tool == "calculator":
                    expr_nums = numbers(it.expression)
                    allowed = set().union(*(numbers(o) for o in it.operands)) | {"100", "2", "12", "7", "30", "365", "1"}
                    res = calculator(it.expression)
                    if "result" not in res or not expr_nums <= allowed:
                        rejected.append({"question": it.question, "reason": "calculator expression invalid or uses unverified numbers"})
                        continue
                    r = res["result"]
                    facts = [str(int(r)) if float(r).is_integer() else f"{r:.2f}".rstrip("0").rstrip(".")]
                else:
                    facts = list(it.operands)
            add(EvalCase(case_id="", category="tool_required", question=it.question, expected_behavior="answer",
                         expected_docs=[src.doc_id] if src else [], expected_chunks=[src.chunk_id] if src else [],
                         key_facts=facts, expected_tool=it.tool,
                         provenance={"prompt": "eval_tools", "operands": it.operands, "expression": it.expression}))

    # --- top-up: guarantee the minimum with more answerable cases (bounded, honest if it still fails)
    for _ in range(2):
        if len(cases) >= settings.evals.min_cases:
            break
        need = settings.evals.min_cases - len(cases) + 3
        used |= answerable_round(n=min(need, 14), n_amb=0, exclude=used)

    cov: dict = {"by_category": {}, "by_doc": {}}
    for c in cases:
        cov["by_category"][c.category] = cov["by_category"].get(c.category, 0) + 1
        for d in c.expected_docs:
            cov["by_doc"][d] = cov["by_doc"].get(d, 0) + 1
    cov["multi_doc_possible"] = len({c.doc_id for c in chunks}) >= 2
    cov["meets_minimum"] = len(cases) >= settings.evals.min_cases
    return EvalSuite(suite_id=f"suite-{seed}", cases=cases, rejected=rejected, coverage=cov,
                     generation={"seed": seed, "llm_calls": calls, "target": target, "min": settings.evals.min_cases})
