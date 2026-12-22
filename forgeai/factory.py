"""Factory stages before evaluation: intake, groundability guard, agent generation."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable, Optional

from .llm import LLM
from .retrieval import BM25Index
from .runtime import OUTPUT_CONTRACT
from .schemas import (
    AgentDefinition,
    Chunk,
    Clarification,
    DocumentInventory,
    Evidence,
    GroundabilityJudgements,
    GroundabilityReport,
    IntakeQuestions,
    PromptDraft,
    PromptSpec,
    Requirements,
    RequirementsDraft,
    RetrievalConfig,
    ToolBinding,
    Topic,
    TopicGroundability,
)
from .settings import Settings
from .tools import REGISTRY

PROMPT_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str, **vars) -> tuple[str, str]:
    """Return (system, user) from forgeai/prompts/<name>.md with {{var}} substitution."""
    raw = (PROMPT_DIR / f"{name}.md").read_text()
    for k, v in vars.items():
        raw = raw.replace("{{" + k + "}}", str(v))
    system, _, user = raw.partition("USER:")
    return system.replace("SYSTEM:", "", 1).strip(), user.strip()


def inventory_summary(inv: DocumentInventory, max_preview: int = 220) -> str:
    lines = []
    for d in inv.documents:
        if d.status != "ok":
            lines.append(f"- {d.rel_path} [{d.type}] NOT USABLE: {d.note}")
            continue
        extra = f", columns={d.columns}, rows={d.row_count}" if d.columns else f", {d.char_count} chars"
        prev = " ".join(d.preview.split())[:max_preview]
        lines.append(f"- {d.rel_path} (id={d.doc_id}) [{d.type}{extra}]: {prev}")
    return "\n".join(lines) or "(no documents)"


# ============================================================================ 1. intake

AnswerFn = Callable[[str, str], Optional[str]]  # (question, default) -> answer or None


def cli_answer_fn(question: str, default: str) -> Optional[str]:
    print(f"\n? {question}\n  (press Enter to accept default: {default})")
    try:
        ans = input("> ").strip()
    except EOFError:
        return None
    return ans or None


def run_intake(
    llm: LLM,
    settings: Settings,
    brief: str,
    inv: DocumentInventory,
    mode: str = "unattended",
    answers: Optional[dict[str, str]] = None,
    answer_fn: AnswerFn = cli_answer_fn,
) -> Requirements:
    """mode: interactive | answers_file | unattended. Never blocks in unattended mode."""
    max_q = settings.intake.max_clarifying_questions
    inv_text = inventory_summary(inv)
    sys_p, user_p = load_prompt("intake_questions", brief=brief, inventory=inv_text, max_questions=max_q)
    qs = llm.json(IntakeQuestions, sys_p, user_p, role="intake_questions").questions
    # HARD LIMIT enforced in code, not only in the prompt; also drop duplicates/empties.
    seen, uniq = set(), []
    for q in qs:
        key = q.question.strip().lower()
        if key and key not in seen:
            seen.add(key)
            uniq.append(q)
    qs = uniq[:max_q]

    clarifications: list[Clarification] = []
    answers = {k.strip().lower(): v for k, v in (answers or {}).items()}
    answer_list = list((answers or {}).values())
    for i, q in enumerate(qs):
        ans, by = None, "assumption"
        if mode == "interactive":
            ans = answer_fn(q.question, q.default_assumption)
            by = "human" if ans else "assumption"
        elif mode == "answers_file":
            ans = answers.get(q.question.strip().lower()) or (answer_list[i] if i < len(answer_list) else None)
            by = "answers_file" if ans else "assumption"
        clarifications.append(Clarification(question=q.question, why=q.why, answer=ans or q.default_assumption, answered_by=by))

    clar_text = "\n".join(f"- {c.question} -> {c.answer} ({c.answered_by})" for c in clarifications) or "(none)"
    sys_p, user_p = load_prompt("intake_requirements", brief=brief, inventory=inv_text, clarifications=clar_text)
    draft = llm.json(RequirementsDraft, sys_p, user_p, role="intake_requirements")

    # Repair a common small-model slip: an id ("T3") or empty string used as the topic name.
    import re as _re
    for t in draft.must_answer + draft.must_refuse:
        if not t.topic.strip() or _re.fullmatch(r"[A-Za-z]{0,2}\d+", t.topic.strip()):
            t.topic, t.description = (t.description or t.topic), (t.description or "")
        t.topic = t.topic.strip()[:120]
    # Assign stable ids in Python and remap capability topic references.
    old_to_new: dict[str, str] = {}
    for i, t in enumerate(draft.must_answer, 1):
        if t.id:
            old_to_new[t.id] = f"T{i}"
        old_to_new[f"T{i}"] = f"T{i}"
        t.id = f"T{i}"
    for i, t in enumerate(draft.must_refuse, 1):
        t.id = f"R{i}"
    for c in draft.capabilities:
        c.topic_ids = [old_to_new.get(x, x) for x in c.topic_ids]
    assumptions = [f"{c.question} -> assumed: {c.answer}" for c in clarifications if c.answered_by == "assumption"]
    return Requirements(**draft.model_dump(), brief=brief, clarifications=clarifications, assumptions=assumptions)


# ============================================================================ 2. groundability


def run_groundability(
    llm: LLM, settings: Settings, req: Requirements, chunks: list[Chunk], tool_capabilities: dict[str, str]
) -> tuple[GroundabilityReport, Requirements]:
    """Retrieve evidence per must-answer topic (Python), one batched LLM decision, deterministic verdict.

    tool_capabilities: {topic_id: tool_name} for topics a selected tool can serve.
    Returns the report and requirements with unsupported topics moved to must_refuse (scope narrowed).
    """
    index = BM25Index(chunks)
    k = settings.groundability.evidence_top_k
    evidence: dict[str, list[Evidence]] = {}
    blocks = []
    for t in req.must_answer:
        ev = index.search(f"{t.topic} {t.description}", k)
        evidence[t.id] = ev
        shown = "\n".join(f"  [{e.chunk_id}] {' '.join(e.snippet.split())[:1600]}" for e in ev) or "  (no passage matched)"
        blocks.append(f"TOPIC {t.id}: {t.topic} - {t.description}\n{shown}")
    sys_p, user_p = load_prompt("groundability", topics_with_evidence="\n\n".join(blocks))
    judged = {j.topic_id: j for j in llm.json(GroundabilityJudgements, sys_p, user_p, role="groundability").topics}

    topics: list[TopicGroundability] = []
    for t in req.must_answer:
        ev = evidence[t.id]
        j = judged.get(t.id)
        shown_ids = {e.chunk_id for e in ev}
        if not ev:
            status, why, method = "unsupported", "no passage shares vocabulary with the topic", "deterministic: zero retrieval"
        elif j is None:
            status, why, method = "partial", "judge omitted this topic; treated conservatively as partial", "fallback"
        else:
            status, why, method = j.status, j.rationale, "retrieval + llm"
            cited = [c for c in j.evidence_chunk_ids if c in shown_ids]
            if status in ("supported", "partial") and not cited:
                status, why = "partial", why + " (judge cited no valid evidence id; downgraded to partial)"
            if cited:
                ev = [e for e in ev if e.chunk_id in cited] + [e for e in ev if e.chunk_id not in cited]
        if status == "unsupported" and t.id in tool_capabilities:
            status, why = "tool_supported", f"not in documents, but served by tool '{tool_capabilities[t.id]}'"
        topics.append(TopicGroundability(
            topic_id=t.id, topic=t.topic, status=status, rationale=why, method=method,
            evidence=[Evidence(**{**e.model_dump(), "snippet": e.snippet[:300]}) for e in ev[:3]],
        ))

    ok = [x for x in topics if x.status in ("supported", "partial", "tool_supported")]
    ratio = round(len(ok) / max(1, len(topics)), 3)
    unsupported = [x for x in topics if x.status == "unsupported"]
    adjustments = []
    narrowed = req.model_copy(deep=True)
    if unsupported:
        keep = {x.topic_id for x in topics if x.status != "unsupported"}
        narrowed.must_answer = [t for t in req.must_answer if t.id in keep]
        for x in unsupported:
            rid = f"R{len(narrowed.must_refuse) + 1}"
            narrowed.must_refuse.append(Topic(id=rid, topic=x.topic, description="Requested in the brief but NOT covered by the provided documents"))
            adjustments.append(f"{x.topic_id} '{x.topic}' moved to must_refuse ({rid}): documents do not support it")
    if ratio < settings.groundability.halt_if_supported_ratio_below or not narrowed.must_answer:
        verdict = "halt"
    elif unsupported:
        verdict = "proceed_narrowed"
    else:
        verdict = "proceed"
    report = GroundabilityReport(topics=topics, supported_ratio=ratio, verdict=verdict, scope_adjustments=adjustments,
                                 unsupported_requests=list(req.unsupported_requests))
    return report, narrowed


# ============================================================================ 3. agent generation


def tool_guidance(bindings: list[ToolBinding]) -> str:
    if not bindings:
        return ""
    return "\n".join(f"- Use {b.name} when: {b.justification}" for b in bindings)


def generate_agent(
    llm: LLM, settings: Settings, req: Requirements, ground: GroundabilityReport, bindings: list[ToolBinding],
    inv: DocumentInventory, agent_id: str,
) -> AgentDefinition:
    uncovered = [x.topic for x in ground.topics if x.status == "unsupported"] + list(req.unsupported_requests)
    req_view = req.model_dump(include={"purpose", "scope", "audience", "tone", "must_answer", "must_refuse"})
    tools_txt = "\n".join(f"- {b.name}: {REGISTRY[b.name].description}" for b in bindings) or "(none)"
    sys_p, user_p = load_prompt("agent_prompt", requirements=json.dumps(req_view, indent=1),
                                uncovered="\n".join(f"- {u}" for u in uncovered) or "(none)", tools=tools_txt)
    d = llm.json(PromptDraft, sys_p, user_p, role="agent_generator")
    prompt = PromptSpec(**d.model_dump(), tool_guidance=tool_guidance(bindings))

    # Retrieval parameters derived from corpus statistics (deterministic), bounded by config defaults.
    r = settings.retrieval
    sizes = [x.char_count for x in inv.usable()]
    total = sum(sizes)
    chunk_size = r.chunk_size if total > 4 * r.chunk_size else max(300, total // 6 or 300)
    retrieval = RetrievalConfig(chunk_size=chunk_size, chunk_overlap=min(r.chunk_overlap, chunk_size // 4), top_k=r.top_k)
    return AgentDefinition(
        agent_id=agent_id, name=req.purpose[:80], description=req.scope, prompt=prompt, retrieval=retrieval,
        tools=bindings, output_contract=OUTPUT_CONTRACT,
        knowledge={"path": "knowledge", "doc_ids": [x.doc_id for x in inv.usable()]},
        refuse_topics=[t.topic for t in req.must_refuse],
        model={"route": "default", "temperature": settings.llm.temperature},
    )
