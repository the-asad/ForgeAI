"""Critic -> targeted optimizer.

Each failure category may change ONLY its whitelisted fields of the AgentDefinition.
Nothing may touch the eval suite, judge, requirements or tool set. Prompt patches replace one
section and pass a leakage guard so eval questions/answers cannot be pasted into the prompt.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Optional

from .evals import norm
from .factory import load_prompt
from .llm import LLM, LLMError
from .schemas import AgentDefinition, CaseResult, EvalSuite, OptimizationAction, PromptPatch

ALLOWED_FIELDS: dict[str, set[str]] = {
    "retrieval_miss": {"retrieval.top_k", "retrieval.chunk_size", "retrieval.chunk_overlap"},
    "prompt_defect": {"prompt.answer_rules", "prompt.tool_guidance"},
    "hallucination": {"prompt.grounding_rules"},
    "wrong_refusal": {"prompt.refusal_policy"},
}
# Bookkeeping fields every new version legitimately changes.
VERSION_FIELDS = {"version", "parent_version", "created_by"}
SEVERITY = {"hallucination": 4, "wrong_refusal": 3, "retrieval_miss": 2, "prompt_defect": 1}
DESCRIPTIONS = {
    "retrieval_miss": "the evidence needed to answer was not in the retrieved top-k context",
    "prompt_defect": "evidence was retrieved but the answer was incomplete, uncited, ignored a needed tool or broke the format",
    "hallucination": "the agent stated things not supported by its context, or answered questions it must refuse",
    "wrong_refusal": "the agent refused although the retrieved context contained the answer",
}
MAX_TOP_K = 12
MIN_CHUNK = 300


class ForbiddenChange(RuntimeError):
    pass


def _flatten(d: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(d, dict):
        out = {}
        for k, v in d.items():
            out.update(_flatten(v, f"{prefix}.{k}" if prefix else k))
        return out
    return {prefix: d}


def changed_paths(a: AgentDefinition, b: AgentDefinition) -> set[str]:
    fa, fb = _flatten(a.model_dump()), _flatten(b.model_dump())
    return {k for k in fa.keys() | fb.keys() if fa.get(k) != fb.get(k)}


def apply_change(agent: AgentDefinition, category: str, field: str, value: Any, created_by: str) -> AgentDefinition:
    """Return a NEW agent version with exactly one whitelisted field changed. Raises ForbiddenChange otherwise."""
    if field not in ALLOWED_FIELDS.get(category, set()):
        raise ForbiddenChange(f"category '{category}' may not modify '{field}'")
    data = agent.model_dump()
    section, key = field.split(".", 1)
    data[section][key] = value
    data["version"] = agent.version + 1
    data["parent_version"] = agent.version
    data["created_by"] = created_by
    new = AgentDefinition.model_validate(data)
    diff = changed_paths(agent, new) - VERSION_FIELDS
    if not diff <= {field}:
        raise ForbiddenChange(f"unexpected changes {sorted(diff)}")
    return new


def leakage_check(text: str, suite: EvalSuite) -> Optional[str]:
    """Return a reason if the patch copies eval questions (5-gram) or multi-word key facts verbatim."""
    t = norm(text)
    tw = t.split()
    grams = {" ".join(tw[i:i + 5]) for i in range(len(tw) - 4)}
    for c in suite.cases:
        qw = norm(c.question).split()
        for i in range(len(qw) - 4):
            if " ".join(qw[i:i + 5]) in grams:
                return f"copies wording of eval question {c.case_id}"
        for f in c.key_facts:
            nf = norm(f)
            if len(nf.split()) >= 3 and nf in t:
                return f"copies key fact of eval case {c.case_id}"
    return None


def _patterns(failed: list[CaseResult]) -> str:
    """Abstract failure patterns (no question text, no expected facts) for the prompt patcher."""
    cnt = Counter()
    for r in failed:
        d = r.diagnosis
        if "out-of-scope" in d:
            cnt["answered a question that is outside scope / must be refused"] += 1
        elif "not supported by context" in d:
            cnt["added details (numbers, conditions, names) not present in the context"] += 1
        elif "using the attached" in d:
            cnt["refused instead of calling an attached tool"] += 1
        elif d.startswith("refused although"):
            cnt["refused even though the context contained the answer (often phrased differently from the question)"] += 1
        elif "citation" in d:
            cnt["answers without valid context-id citations"] += 1
        elif "expected tool" in d or "tool" in d:
            cnt["did not call the attached tool when the question required it"] += 1
        elif "misses expected facts" in d:
            cnt["answer omitted specific figures/conditions that were in the context"] += 1
        else:
            cnt[d[:80]] += 1
        cnt[f"question type: {r.category}"] += 0
    cats = Counter(r.category for r in failed)
    lines = [f"- {k} ({v} cases)" for k, v in cnt.most_common() if v]
    lines.append("- affected question types: " + ", ".join(f"{k}={v}" for k, v in cats.items()))
    return "\n".join(lines)


def choose_category(results: list[CaseResult], exhausted: set[str]) -> Optional[str]:
    cnt = Counter(r.failure_category for r in results if r.verdict == "fail" and r.failure_category)
    ranked = sorted(((n * SEVERITY[c], c) for c, n in cnt.items() if c not in exhausted), reverse=True)
    return ranked[0][1] if ranked else None


def propose_action(
    llm: LLM, agent: AgentDefinition, category: str, results: list[CaseResult], suite: EvalSuite, iteration: int,
    tried: set[str],
) -> Optional[tuple[AgentDefinition, OptimizationAction]]:
    failed = [r for r in results if r.verdict == "fail" and r.failure_category == category]
    ids = [r.case_id for r in failed]
    created_by = f"optimizer:iter{iteration}:{category}"

    if category == "retrieval_miss":
        r = agent.retrieval
        if r.top_k < MAX_TOP_K and "retrieval.top_k" not in tried:
            field, before, after = "retrieval.top_k", r.top_k, min(MAX_TOP_K, r.top_k + 3)
            why = f"{len(failed)} answerable cases lacked their evidence in the top-{r.top_k}; widen retrieval to top-{after}"
        elif r.chunk_size > MIN_CHUNK and "retrieval.chunk_size" not in tried:
            field, before, after = "retrieval.chunk_size", r.chunk_size, max(MIN_CHUNK, int(r.chunk_size * 0.6))
            why = f"evidence still missed at top-{r.top_k}; smaller chunks ({after} chars) make BM25 matches more specific"
        else:
            return None
        new = apply_change(agent, category, field, after, created_by)
        return new, OptimizationAction(iteration=iteration, category=category, target_field=field, before=before, after=after,
                                       rationale=why, addressed_cases=ids, leakage_check="n/a (parameter change)")

    section = {"prompt_defect": "answer_rules", "hallucination": "grounding_rules", "wrong_refusal": "refusal_policy"}[category]
    field = f"prompt.{section}"
    if field in tried:
        return None
    current = getattr(agent.prompt, section)
    warning = ""
    for _attempt in range(2):
        sys_p, user_p = load_prompt("optimizer_patch", section=section, current=current, category=category,
                                    category_description=DESCRIPTIONS[category], n_failed=len(failed),
                                    patterns=_patterns(failed) + warning)
        try:
            patch = llm.json(PromptPatch, sys_p, user_p, role="optimizer", max_tokens=800)
        except LLMError:
            return None
        leak = leakage_check(patch.new_text, suite)
        if not leak and patch.new_text.strip() and patch.new_text.strip() != current.strip():
            new = apply_change(agent, category, field, patch.new_text.strip(), created_by)
            return new, OptimizationAction(iteration=iteration, category=category, target_field=field, before=current,
                                           after=patch.new_text.strip(), rationale=patch.rationale, addressed_cases=ids,
                                           leakage_check="passed")
        warning = f"\n\nYOUR PREVIOUS PATCH WAS REJECTED: {leak or 'no change'}. Write general rules only."
    return None
