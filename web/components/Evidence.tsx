"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { artifactUrl, getArtifact, getReport } from "../lib/api";
import { Markdown } from "./Markdown";
import { Icon, Spinner } from "./ui";

// Call logs (logs/llm_calls.jsonl) are deliberately NOT offered here.
export const ARTIFACTS = [
  { key: "requirements", label: "Requirements", path: "requirements_final.json", desc: "Structured requirements after intake and scope narrowing." },
  { key: "groundability", label: "Groundability report", path: "groundability.json", desc: "Per-topic support status, evidence and rationale." },
  { key: "agent", label: "AgentDefinition", path: "final_agent.json", desc: "The selected agent: prompt sections, retrieval settings, tools, output contract." },
  { key: "tools", label: "Tool selection", path: "tool_selection.json", desc: "Selected and rejected tools with reasons." },
  { key: "suite", label: "Eval suite", path: "eval_suite.json", desc: "Frozen generated tests, provenance, rejected candidates." },
  { key: "scorecards", label: "Scorecards", path: "__scorecards__", desc: "Per-iteration scorecards." },
  { key: "manifest", label: "Manifest", path: "manifest.json", desc: "Run status, stage log, models, suite hash, usage. Settings include no secrets." },
  { key: "report", label: "Final report", path: "final_report.md", desc: "The report generated from the stored artifacts." },
] as const;

export type ArtifactKey = (typeof ARTIFACTS)[number]["key"];

function highlight(json: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /("(?:\\.|[^"\\])*")(\s*:)?|\b(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\b|\b(true|false|null)\b/gi;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(json))) {
    if (m.index > last) out.push(json.slice(last, m.index));
    if (m[1]) out.push(<span key={i++} className={m[2] ? "json-key" : "json-str"}>{m[1]}</span>, m[2] ?? "");
    else if (m[3]) out.push(<span key={i++} className="json-num">{m[3]}</span>);
    else out.push(<span key={i++} className="json-bool">{m[4]}</span>);
    last = re.lastIndex;
  }
  out.push(json.slice(last));
  return out;
}

export function EvidenceDrawer({ runId, open, initial, onClose, iterations }: { runId: string | null; open: boolean; initial?: ArtifactKey; onClose: () => void; iterations: number[] }) {
  const [tab, setTab] = useState<ArtifactKey>(initial ?? "requirements");
  const [text, setText] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const closeBtn = useRef<HTMLButtonElement>(null);
  const a = ARTIFACTS.find((x) => x.key === tab)!;

  useEffect(() => { if (open && initial) setTab(initial); }, [open, initial]);
  useEffect(() => {
    if (!open) return;
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", onKey); document.body.style.overflow = ""; };
  }, [open, onClose]);

  useEffect(() => {
    if (!open || !runId) return;
    let stop = false;
    setLoading(true);
    setText(null);
    (async () => {
      let t: string | null;
      if (a.path === "final_report.md") t = await getReport(runId);
      else if (a.path === "__scorecards__") {
        const cards = await Promise.all(iterations.map((k) => getArtifact(runId, `iterations/iter_${k}/scorecard.json`)));
        t = JSON.stringify(cards, null, 2);
      } else {
        const j = await getArtifact(runId, a.path);
        t = j ? JSON.stringify(j, null, 2) : null;
      }
      if (!stop) { setText(t); setLoading(false); }
    })();
    return () => { stop = true; };
  }, [open, runId, a.path, iterations]);

  if (!open) return null;
  const isJson = a.path.endsWith(".json") || a.path === "__scorecards__";
  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-labelledby="evidence-title">
      <button type="button" aria-label="Close technical details" onClick={onClose} className="absolute inset-0 bg-fg/25 backdrop-blur-sm" />
      <div className="glass-strong relative flex h-full w-full max-w-5xl animate-slide-in flex-col">
        <div className="flex items-center gap-3 border-b border-line px-5 py-4">
          <Icon name="code" className="h-5 w-5 text-accent" />
          <div className="min-w-0 flex-1">
            <h2 id="evidence-title" className="font-semibold text-fg">Technical details</h2>
            <p className="truncate font-mono text-xs text-faint">{runId}</p>
          </div>
          <button ref={closeBtn} type="button" onClick={onClose} className="rounded-lg p-2 text-muted hover:bg-tint hover:text-fg" aria-label="Close">
            <Icon name="x" className="h-5 w-5" />
          </button>
        </div>
        <div className="flex min-h-0 flex-1 flex-col md:flex-row">
          <nav aria-label="Artifacts" className="flex shrink-0 gap-1 overflow-x-auto border-b border-line p-2 md:w-56 md:flex-col md:border-b-0 md:border-r">
            {ARTIFACTS.map((x) => (
              <button key={x.key} type="button" aria-current={tab === x.key} onClick={() => setTab(x.key)}
                className={`whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm ${tab === x.key ? "bg-accent-soft text-fg" : "text-muted hover:bg-tint hover:text-fg"}`}>
                {x.label}
              </button>
            ))}
          </nav>
          <div className="flex min-h-0 min-w-0 flex-1 flex-col">
            <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
              <p className="min-w-0 flex-1 text-xs text-muted">{a.desc} <span className="font-mono text-faint">{a.path !== "__scorecards__" ? a.path : "iterations/iter_*/scorecard.json"}</span></p>
              <button type="button" disabled={!text} onClick={async () => { if (text) { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 1500); } }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1 text-xs text-muted hover:text-fg disabled:opacity-40">
                <Icon name={copied ? "check" : "copy"} className="h-3.5 w-3.5" /> {copied ? "Copied" : "Copy"}
              </button>
              {runId && a.path !== "__scorecards__" && (
                <a href={a.path === "final_report.md" ? artifactUrl(runId, "final_report.md") : artifactUrl(runId, a.path)} target="_blank" rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1 text-xs text-muted hover:text-fg">
                  <Icon name="external" className="h-3.5 w-3.5" /> Open raw
                </a>
              )}
            </div>
            <div className="min-h-0 flex-1 overflow-auto p-4">
              {loading ? (
                <div className="flex items-center gap-2 text-sm text-faint"><Spinner /> Loading…</div>
              ) : text === null ? (
                <p className="text-sm text-faint">This artifact is not available for this run.</p>
              ) : (
                isJson ? (
                  <pre className="whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-muted">{highlight(text)}</pre>
                ) : (
                  <Markdown text={text} />
                )
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
