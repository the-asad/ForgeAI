// Typed client for the existing ForgeAI FastAPI endpoints. Every run-specific value in the UI comes from here.

export const API = process.env.NEXT_PUBLIC_FORGEAI_API ?? "http://localhost:8000";

export type Scorecard = {
  iteration: number;
  agent_version: number;
  total: number;
  passed: number;
  failed: number;
  errors: number;
  pass_rate: number;
  by_category: Record<string, { n: number; pass: number }>;
  failure_categories: Record<string, number>;
  hallucinations: number;
  wrong_refusals: number;
  refusal_recall: number | null;
  retrieval_hit_rate: number | null;
  llm_judged_cases?: number;
  independent_judge_unavailable?: number;
  action?: { field: string; category: string; decision: string };
};

export type Action = {
  iteration: number;
  category: string;
  target_field: string;
  before: unknown;
  after: unknown;
  rationale: string;
  addressed_cases: string[];
  leakage_check: string;
  score_before: number;
  score_after: number;
  fixed: string[];
  regressed: string[];
  decision: "kept" | "reverted" | string;
};

export type Stage = { stage: string; t: number; detail: string };

export type Manifest = {
  run_id?: string;
  status: string;
  stop_reason?: string;
  stages: Stage[];
  started?: string;
  final_pass_rate?: number;
  baseline_pass_rate?: number;
  final_agent_version?: number;
  eval_cases?: number;
  eval_suite_sha256?: string;
  elapsed_s?: number;
  error?: string;
  llm_backend?: Record<string, string>;
  llm_usage?: { calls: number; by_provider?: Record<string, number>; fallbacks?: number };
  settings?: { llm?: { provider?: string; fallback?: string }; judge?: { provider?: string | null; require_independence?: boolean } };
};

export type Evidence = { chunk_id: string; doc_id: string; score: number; snippet: string };

export type Topic = {
  topic_id: string;
  topic: string;
  status: "supported" | "partial" | "unsupported" | "tool_supported" | string;
  rationale: string;
  evidence: Evidence[];
};

export type Groundability = {
  verdict: string;
  supported_ratio?: number;
  topics: Topic[];
  scope_adjustments: string[];
  unsupported_requests: string[];
};

export type ToolDecision = { tool: string; selected: boolean; reason: string };

export type Requirements = {
  purpose: string;
  scope: string;
  audience: string;
  tone: string;
  brief: string;
  clarifications: { question: string; answer: string; answered_by: string }[];
  assumptions: string[];
};

export type Failure = { case_id: string; category: string; verdict: string; failure_category: string | null; diagnosis: string };

export type RunDetail = {
  run_id: string;
  manifest: Manifest;
  scorecards: Scorecard[];
  actions: Action[];
  remaining_failures: Failure[];
  tool_decisions: ToolDecision[] | null;
  groundability: Groundability | null;
  requirements: Requirements | null;
  has_agent: boolean;
};

export type RunSummary = { run_id: string; status: string; final_pass_rate: number | null; baseline_pass_rate: number | null; started?: string };

export type EvalCase = {
  case_id: string;
  category: string;
  question: string;
  expected_behavior: "answer" | "refuse";
  expected_docs: string[];
  key_facts: string[];
  expected_tool: string | null;
};

export type EvalSuite = { suite_id: string; cases: EvalCase[]; rejected: unknown[]; coverage: { by_category?: Record<string, number> } };

export type Check = { name: string; method: string; passed: boolean; detail: string };

export type CaseResult = {
  case_id: string;
  category: string;
  question: string;
  expected_behavior: string;
  verdict: "pass" | "fail" | "error";
  failure_category: string | null;
  diagnosis: string;
  checks: Check[];
  unsupported_claims: string[];
  facts_missing: string[];
  response: {
    answer: string;
    citations: string[];
    refused: boolean;
    refusal_reason: string;
    retrieved: Evidence[];
    tool_calls: { name: string; args: unknown; result: unknown }[];
  };
};

export type AgentDefinition = {
  version: number;
  name: string;
  description: string;
  retrieval: { chunk_size: number; chunk_overlap: number; top_k: number };
  tools: { name: string; justification?: string }[];
  refuse_topics?: string[];
};

export type ReviewNotes = { reviewed?: string; scope?: string; notes: { case_id: string; classification: string; note: string }[] };

export type Inventory = { documents: { rel_path: string; status: string; doc_id?: string }[] };

export type RunBundle = {
  detail: RunDetail;
  manifest: Manifest | null; // full manifest artifact (includes non-secret settings)
  suite: EvalSuite | null;
  agent: AgentDefinition | null;
  results: CaseResult[] | null; // results of the final (selected) version
  notes: ReviewNotes | null;
  inventory: Inventory | null;
};

export type ChatReply = {
  answer: string;
  refused: boolean;
  refusal_reason: string;
  citations: string[];
  tool_calls: { name: string; args: unknown; result: unknown }[];
  error: string | null;
  sources: { chunk_id: string; doc_id: string; score: number }[];
};

async function getJSON<T>(path: string): Promise<T | null> {
  try {
    const r = await fetch(`${API}${path}`, { cache: "no-store" });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

export const artifactUrl = (runId: string, path: string) => `${API}/runs/${encodeURIComponent(runId)}/artifacts/${path}`;

export async function health(): Promise<boolean> {
  const h = await getJSON<{ ok: boolean }>("/health");
  return !!h?.ok;
}

export const listRuns = () => getJSON<RunSummary[]>("/runs");
export const getRun = (id: string) => getJSON<RunDetail>(`/runs/${encodeURIComponent(id)}`);
export const getArtifact = <T,>(id: string, path: string) => getJSON<T>(`/runs/${encodeURIComponent(id)}/artifacts/${path}`);

export async function getReport(id: string): Promise<string | null> {
  try {
    const r = await fetch(`${API}/runs/${encodeURIComponent(id)}/report`, { cache: "no-store" });
    return r.ok ? await r.text() : null;
  } catch {
    return null;
  }
}

export function finalCard(d: RunDetail): Scorecard | null {
  const v = d.manifest.final_agent_version;
  if (!d.scorecards?.length) return null;
  return d.scorecards.find((c) => c && c.agent_version === v) ?? d.scorecards[d.scorecards.length - 1];
}

export async function loadBundle(id: string): Promise<RunBundle | null> {
  const detail = await getRun(id);
  if (!detail) return null;
  const fin = finalCard(detail);
  const [manifest, suite, agent, results, notes, inventory] = await Promise.all([
    getArtifact<Manifest>(id, "manifest.json"),
    getArtifact<EvalSuite>(id, "eval_suite.json"),
    getArtifact<AgentDefinition>(id, "final_agent.json"),
    fin ? getArtifact<CaseResult[]>(id, `iterations/iter_${fin.iteration}/results.json`) : Promise.resolve(null),
    getArtifact<ReviewNotes>(id, "review_notes.json"),
    getArtifact<Inventory>(id, "document_inventory.json"),
  ]);
  return { detail, manifest, suite, agent, results, notes, inventory };
}

export async function createRun(brief: string, files: File[]): Promise<string> {
  const fd = new FormData();
  fd.append("brief", brief);
  files.forEach((f) => fd.append("files", f));
  const r = await fetch(`${API}/runs`, { method: "POST", body: fd });
  if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`);
  return (await r.json()).run_id as string;
}

export async function chat(id: string, question: string, history: [string, string][]): Promise<ChatReply> {
  const r = await fetch(`${API}/agents/${encodeURIComponent(id)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, history }),
  });
  if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`);
  return (await r.json()) as ChatReply;
}
