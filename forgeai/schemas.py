"""Data contracts shared by every ForgeAI stage. Everything persisted is one of these models."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

# ----------------------------------------------------------------------------- documents


class DocInfo(BaseModel):
    doc_id: str
    rel_path: str
    type: str
    bytes: int
    sha256: str
    char_count: int = 0
    pages: Optional[int] = None
    status: Literal["ok", "empty", "failed", "suspected_scanned", "unsupported"] = "ok"
    note: str = ""
    columns: Optional[list[str]] = None  # tabular files
    row_count: Optional[int] = None
    preview: str = ""


class DocumentInventory(BaseModel):
    root: str
    documents: list[DocInfo]
    warnings: list[str] = []

    def usable(self) -> list[DocInfo]:
        return [d for d in self.documents if d.status == "ok"]

    def tabular(self) -> list[DocInfo]:
        return [d for d in self.usable() if d.columns]


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    text: str


# ----------------------------------------------------------------------------- intake

Capability = Literal["structured_lookup", "arithmetic", "current_date", "live_weather"]


class ClarifyingQuestion(BaseModel):
    question: str
    why: str = Field(description="Which ambiguity in the brief/documents this resolves")
    default_assumption: str = Field(description="What we assume if nobody answers")


class IntakeQuestions(BaseModel):
    questions: list[ClarifyingQuestion]


class Clarification(BaseModel):
    question: str
    why: str
    answer: str
    answered_by: Literal["human", "answers_file", "assumption"]


class Topic(BaseModel):
    id: str = ""
    topic: str
    description: str = ""


class CapabilityNeed(BaseModel):
    capability: Capability
    justification: str
    topic_ids: list[str] = Field(default_factory=list, description="must_answer topic ids that need this")


class RequirementsDraft(BaseModel):
    """What the LLM returns; Python assigns ids and attaches provenance."""

    purpose: str
    scope: str
    audience: str
    tone: str
    must_answer: list[Topic]
    must_refuse: list[Topic]
    capabilities: list[CapabilityNeed] = []
    unsupported_requests: list[str] = Field(default_factory=list, description="Requested abilities no document or tool can provide")


class Requirements(RequirementsDraft):
    brief: str
    clarifications: list[Clarification] = []
    assumptions: list[str] = []


# ----------------------------------------------------------------------------- groundability

GroundStatus = Literal["supported", "partial", "unsupported", "tool_supported"]


class TopicJudgement(BaseModel):
    topic_id: str
    status: Literal["supported", "partial", "unsupported"]
    evidence_chunk_ids: list[str] = []
    rationale: str = ""


class GroundabilityJudgements(BaseModel):
    topics: list[TopicJudgement]


class Evidence(BaseModel):
    chunk_id: str
    doc_id: str
    score: float
    snippet: str


class TopicGroundability(BaseModel):
    topic_id: str
    topic: str
    status: GroundStatus
    evidence: list[Evidence] = []
    rationale: str = ""
    method: str = ""


class GroundabilityReport(BaseModel):
    topics: list[TopicGroundability]
    supported_ratio: float
    verdict: Literal["proceed", "proceed_narrowed", "halt"]
    scope_adjustments: list[str] = []
    unsupported_requests: list[str] = []


# ----------------------------------------------------------------------------- agent definition


class RetrievalConfig(BaseModel):
    chunk_size: int
    chunk_overlap: int
    top_k: int


class PromptSpec(BaseModel):
    """System prompt as named sections so the optimizer can patch exactly one."""

    role: str
    scope: str
    grounding_rules: str
    refusal_policy: str
    answer_rules: str
    tool_guidance: str = ""

    def render(self, output_contract: str) -> str:
        parts = [
            ("ROLE", self.role),
            ("SCOPE", self.scope),
            ("GROUNDING RULES", self.grounding_rules),
            ("REFUSAL POLICY", self.refusal_policy),
            ("ANSWER RULES", self.answer_rules),
            ("TOOLS", self.tool_guidance),
            ("OUTPUT CONTRACT", output_contract),
        ]
        return "\n\n".join(f"## {h}\n{t.strip()}" for h, t in parts if t and t.strip())


class PromptDraft(BaseModel):
    role: str
    scope: str
    grounding_rules: str
    refusal_policy: str
    answer_rules: str


class ToolBinding(BaseModel):
    name: str
    config: dict[str, Any] = {}
    justification: str
    topic_ids: list[str] = []


class ToolDecision(BaseModel):
    tool: str
    selected: bool
    reason: str


class AgentDefinition(BaseModel):
    """Declarative agent: pure data. Loaded by forgeai.runtime for both evaluation and chat."""

    schema_version: str = "1"
    agent_id: str
    version: int = 0
    parent_version: Optional[int] = None
    created_by: str = "generator"
    name: str
    description: str
    prompt: PromptSpec
    retrieval: RetrievalConfig
    tools: list[ToolBinding] = []
    output_contract: dict[str, Any]
    knowledge: dict[str, Any]  # {"path": "knowledge", "doc_ids": [...]}  (relative to run dir)
    refuse_topics: list[str] = []
    model: dict[str, Any] = {}


# ----------------------------------------------------------------------------- runtime output


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any] = {}


class AgentStep(BaseModel):
    """What the generated agent's LLM must return (the output contract)."""

    tool_call: Optional[ToolCall] = None
    answer: str = ""
    citations: list[str] = []
    refused: bool = False
    refusal_reason: str = ""


class AgentResponse(BaseModel):
    answer: str
    citations: list[str]
    refused: bool
    refusal_reason: str = ""
    retrieved: list[Evidence] = []
    tool_calls: list[dict[str, Any]] = []
    contract_valid: bool = True
    error: Optional[str] = None
    generated_by: list[str] = []  # providers that produced this answer (judge independence); empty in older runs


# ----------------------------------------------------------------------------- evals

EvalCategory = Literal["answerable", "out_of_scope", "ambiguous", "multi_doc", "tool_required"]


class EvalCase(BaseModel):
    case_id: str
    category: EvalCategory
    question: str
    expected_behavior: Literal["answer", "refuse"]
    expected_docs: list[str] = []
    expected_chunks: list[str] = []
    key_facts: list[str] = []
    expected_tool: Optional[str] = None
    provenance: dict[str, Any] = {}


class EvalSuite(BaseModel):
    suite_id: str
    cases: list[EvalCase]
    generation: dict[str, Any] = {}
    rejected: list[dict[str, Any]] = []
    coverage: dict[str, Any] = {}


# LLM-facing generation schemas
class GenAnswerable(BaseModel):
    chunk_id: str
    question: str
    key_facts: list[str]
    ambiguous_rewrite: str = ""


class GenAnswerableBatch(BaseModel):
    items: list[GenAnswerable]


class GenMultiDoc(BaseModel):
    pair_id: str
    question: str
    key_facts: list[str]


class GenOOS(BaseModel):
    question: str
    reason: str


class GenEdgeBatch(BaseModel):
    multi_doc: list[GenMultiDoc] = []
    out_of_scope: list[GenOOS] = []


class OOSCheck(BaseModel):
    idx: int
    answerable: bool
    reason: str = ""


class OOSVerification(BaseModel):
    items: list[OOSCheck]


class GenToolCase(BaseModel):
    tool: str
    question: str
    chunk_id: str = ""
    operands: list[str] = []
    expression: str = ""


class GenToolBatch(BaseModel):
    items: list[GenToolCase]


# ----------------------------------------------------------------------------- judging / optimization

FailureCategory = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class CheckResult(BaseModel):
    name: str
    method: Literal["deterministic", "llm"]
    passed: bool
    detail: str = ""


class CaseResult(BaseModel):
    case_id: str
    category: str
    question: str
    expected_behavior: str
    response: AgentResponse
    checks: list[CheckResult] = []
    verdict: Literal["pass", "fail", "error"] = "fail"
    failure_category: Optional[FailureCategory] = None
    diagnosis: str = ""
    unsupported_claims: list[str] = []
    facts_missing: list[str] = []


class FactVerdict(BaseModel):
    fact: str
    supported_by_answer: bool
    quote: str = ""


class CaseJudgement(BaseModel):
    case_id: str
    facts: list[FactVerdict] = []
    unsupported_claims: list[str] = []


class JudgeBatch(BaseModel):
    cases: list[CaseJudgement]


class PromptPatch(BaseModel):
    new_text: str
    rationale: str


class OptimizationAction(BaseModel):
    iteration: int
    category: FailureCategory
    target_field: str
    before: Any
    after: Any
    rationale: str
    addressed_cases: list[str]
    leakage_check: str = "n/a"
    score_before: Optional[float] = None
    score_after: Optional[float] = None
    fixed: list[str] = []
    regressed: list[str] = []
    decision: Literal["kept", "reverted", "pending"] = "pending"
