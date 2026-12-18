import type { Manifest } from "./api";

export const pct = (x: number | null | undefined, digits = 0) =>
  x === null || x === undefined || Number.isNaN(x) ? "n/a" : `${(x * 100).toFixed(digits)}%`;

/** "20261218-164258_hr-policy" -> "HR Policy". Words without vowels are treated as acronyms. Generic, no domain logic. */
export function runTitle(runId: string): string {
  const slug = runId.includes("_") ? runId.slice(runId.indexOf("_") + 1) : runId;
  return slug
    .split(/[-_]+/)
    .filter(Boolean)
    .map((w) => (/^[^aeiouy]+$/i.test(w) && w.length <= 4 ? w.toUpperCase() : w[0].toUpperCase() + w.slice(1)))
    .join(" ");
}

export function runDate(runId: string): string | null {
  const m = runId.match(/^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/);
  if (!m) return null;
  const d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]);
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export const humanize = (s: string) => s.replace(/[_.]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const CATEGORY_LABEL: Record<string, string> = {
  answerable: "Answerable",
  out_of_scope: "Out of scope",
  ambiguous: "Ambiguous",
  multi_doc: "Multi-document",
  tool_required: "Tool-required",
};
export const CATEGORY_HELP: Record<string, string> = {
  answerable: "A question the documents answer directly.",
  out_of_scope: "A question the agent must refuse because the documents do not cover it.",
  ambiguous: "A vague or colloquial question that still has an answer in the documents.",
  multi_doc: "A question that needs facts from two different documents.",
  tool_required: "A question that needs an attached tool, such as a lookup or calculation.",
};

export const FAILURE_LABEL: Record<string, string> = {
  retrieval_miss: "Retrieval miss",
  prompt_defect: "Prompt defect",
  hallucination: "Hallucination",
  wrong_refusal: "Wrong refusal",
};
export const FAILURE_HELP: Record<string, string> = {
  retrieval_miss: "The supporting passage was not found, so the agent could not answer from it.",
  prompt_defect: "The right evidence was found, but the answer was incomplete, uncited, skipped a needed tool or broke the format.",
  hallucination: "The agent said something its documents do not support, or answered a question it should have refused.",
  wrong_refusal: "The agent refused even though the supporting evidence was in front of it.",
};

export const TOOL_LABEL: Record<string, string> = {
  csv_lookup: "CSV Lookup",
  calculator: "Calculator",
  current_date: "Current Date",
  weather: "Weather",
};

export const FIELD_LABEL = (f: string) =>
  ({
    "prompt.refusal_policy": "Refusal-policy patch",
    "prompt.answer_rules": "Answer-rules patch",
    "prompt.grounding_rules": "Grounding-rules patch",
    "prompt.tool_guidance": "Tool-guidance patch",
    "retrieval.top_k": "Retrieve more passages",
    "retrieval.chunk_size": "Smaller passages",
    "retrieval.chunk_overlap": "Passage overlap",
  })[f] ?? humanize(f);

// ------------------------------------------------------------------ pipeline stages
export type StageState = "pending" | "active" | "completed" | "warning" | "failed" | "skipped";

export const PIPELINE = [
  { key: "inspecting", label: "Inspect", tech: "Document inventory", help: "Reading every supplied file and extracting its text. Unreadable or unsupported files are listed, not silently dropped." },
  { key: "intake", label: "Intake", tech: "Requirements", help: "Turning the one-paragraph brief into structured requirements: purpose, audience, what to answer and what to refuse." },
  { key: "groundability", label: "Groundability", tech: "Grounding check", help: "Checking whether each requested topic is actually supported by the supplied knowledge or an approved tool." },
  { key: "generating", label: "Generate", tech: "AgentDefinition", help: "Writing the agent's instructions, choosing retrieval settings and attaching only the tools a requirement justifies." },
  { key: "eval_generation", label: "Eval generation", tech: "Eval suite", help: "Writing 20+ test questions from the documents, checking each expected fact against its source, then freezing the suite." },
  { key: "evaluating", label: "Evaluate", tech: "Hybrid judge", help: "Running the agent on every test and grading it with fixed checks plus an independent model that answers one yes/no question per fact." },
  { key: "optimizing", label: "Optimize", tech: "Critic → optimizer", help: "Diagnosing failures and trying one targeted change at a time. Changes that do not improve quality are reverted." },
  { key: "reporting", label: "Report", tech: "Final report", help: "Writing the quality report from stored evidence only, including what still fails and why." },
] as const;

export function stageStates(m: Manifest | null | undefined): { state: StageState; detail: string; t?: number }[] {
  const stages = m?.stages ?? [];
  const status = m?.status ?? "pending";
  const reached = PIPELINE.map((p) => stages.filter((s) => s.stage === p.key));
  const lastIdx = reached.reduce((acc, r, i) => (r.length ? i : acc), -1);
  const done = status === "completed";
  return PIPELINE.map((p, i) => {
    const hits = reached[i];
    const detail = hits.map((h) => h.detail).filter(Boolean).slice(-1)[0] ?? "";
    const t = hits[0]?.t;
    if (!hits.length) return { state: done || (status !== "running" && i < lastIdx) ? "skipped" : "pending", detail, t };
    if (i === lastIdx && !done) {
      if (status === "failed") return { state: "failed", detail: m?.error ?? detail, t };
      if (status === "halted") return { state: "warning", detail: m?.stop_reason ?? detail, t };
      return { state: "active", detail, t };
    }
    return { state: "completed", detail, t };
  });
}

export const fmtSeconds = (s?: number) => (s === undefined ? "" : s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`);

export const fmtBytes = (n: number) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`);
