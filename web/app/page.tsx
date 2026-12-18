"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_FORGEAI_API ?? "http://localhost:8000";

type Card = {
  iteration: number;
  agent_version: number;
  total: number;
  passed: number;
  errors: number;
  pass_rate: number;
  hallucinations: number;
  wrong_refusals: number;
  refusal_recall: number | null;
  retrieval_hit_rate: number | null;
  by_category: Record<string, { n: number; pass: number }>;
  action?: { field: string; category: string; decision: string };
};
type Action = {
  iteration: number;
  category: string;
  target_field: string;
  rationale: string;
  score_before: number;
  score_after: number;
  fixed: string[];
  regressed: string[];
  decision: string;
};
type RunDetail = {
  run_id: string;
  manifest: {
    status: string;
    stop_reason?: string;
    stages: { stage: string; t: number; detail: string }[];
    final_pass_rate?: number;
    baseline_pass_rate?: number;
    final_agent_version?: number;
    eval_cases?: number;
    error?: string;
  };
  scorecards: Card[];
  actions: Action[];
  remaining_failures: { case_id: string; category: string; verdict: string; failure_category: string | null; diagnosis: string }[];
  tool_decisions: { tool: string; selected: boolean; reason: string }[] | null;
  groundability: { verdict: string; topics: { topic_id: string; topic: string; status: string; rationale: string }[] } | null;
  has_agent: boolean;
};
type RunSummary = { run_id: string; status: string; final_pass_rate: number | null };
type ChatMsg = { role: "user" | "agent"; text: string; meta?: string };

const STAGES = ["inspecting", "intake", "groundability", "generating", "eval_generation", "evaluating", "optimizing", "reporting", "completed"];
const pct = (x: number | null | undefined) => (x === null || x === undefined ? "–" : `${Math.round(x * 100)}%`);

const statusColor: Record<string, string> = {
  supported: "bg-emerald-100 text-emerald-800",
  partial: "bg-amber-100 text-amber-800",
  unsupported: "bg-rose-100 text-rose-800",
  tool_supported: "bg-sky-100 text-sky-800",
};

function Section({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  );
}

export default function Home() {
  const [brief, setBrief] = useState("");
  const [files, setFiles] = useState<FileList | null>(null);
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [runId, setRunId] = useState<string | null>(null);
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [report, setReport] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [chat, setChat] = useState<ChatMsg[]>([]);
  const [q, setQ] = useState("");
  const [asking, setAsking] = useState(false);
  const chatEnd = useRef<HTMLDivElement>(null);

  const loadRuns = useCallback(() => {
    fetch(`${API}/runs`).then((r) => r.json()).then(setRuns).catch(() => setErr("Cannot reach the ForgeAI API at " + API));
  }, []);
  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    if (!runId) return;
    let stop = false;
    const tick = async () => {
      try {
        const d: RunDetail = await fetch(`${API}/runs/${runId}`).then((r) => r.json());
        if (stop) return;
        setDetail(d);
        const done = ["completed", "halted", "failed"].includes(d.manifest?.status);
        if (done) {
          fetch(`${API}/runs/${runId}/report`).then((r) => (r.ok ? r.text() : "")).then(setReport);
          loadRuns();
        } else setTimeout(tick, 3000);
      } catch {
        if (!stop) setTimeout(tick, 3000);
      }
    };
    setReport("");
    setChat([]);
    tick();
    return () => {
      stop = true;
    };
  }, [runId, loadRuns]);

  useEffect(() => {
    chatEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [chat]);

  async function build() {
    setErr(null);
    if (!brief.trim() || !files?.length) return setErr("Write a brief and choose at least one document.");
    setBusy(true);
    const fd = new FormData();
    fd.append("brief", brief);
    Array.from(files).forEach((f) => fd.append("files", f));
    try {
      const r = await fetch(`${API}/runs`, { method: "POST", body: fd });
      if (!r.ok) throw new Error(await r.text());
      const { run_id } = await r.json();
      setDetail(null);
      setRunId(run_id);
      loadRuns();
    } catch (e) {
      setErr(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function ask() {
    if (!q.trim() || !runId) return;
    const question = q;
    setQ("");
    setChat((c) => [...c, { role: "user", text: question }]);
    setAsking(true);
    try {
      const history = chat.reduce<[string, string][]>((acc, m, i) => {
        if (m.role === "user" && chat[i + 1]) acc.push([m.text, chat[i + 1].text]);
        return acc;
      }, []);
      const r = await fetch(`${API}/agents/${runId}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, history }),
      }).then((x) => x.json());
      const meta = [
        r.refused ? "refused" : null,
        r.citations?.length ? `sources: ${r.citations.join(", ")}` : null,
        r.tool_calls?.length ? `tools: ${r.tool_calls.map((t: { name: string }) => t.name).join(", ")}` : null,
      ].filter(Boolean).join(" · ");
      setChat((c) => [...c, { role: "agent", text: r.error ? `Error: ${r.error}` : r.answer || r.refusal_reason || "(no answer)", meta }]);
    } catch (e) {
      setChat((c) => [...c, { role: "agent", text: String(e) }]);
    } finally {
      setAsking(false);
    }
  }

  const m = detail?.manifest;
  const reached = new Set(m?.stages?.map((s) => s.stage) ?? []);
  const lastStage = m?.stages?.[m.stages.length - 1];
  const cards = detail?.scorecards?.filter(Boolean) ?? [];
  const best = cards.find((c) => c.agent_version === m?.final_agent_version) ?? cards[cards.length - 1];
  const categories = Array.from(new Set(cards.flatMap((c) => Object.keys(c.by_category))));

  return (
    <main className="mx-auto max-w-7xl px-6 py-8">
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">
            <span className="text-indigo-600">Forge</span>AI
          </h1>
          <p className="text-slate-500">The agent that builds, tests and improves document-grounded agents, and reports honestly.</p>
        </div>
        <select
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          value={runId ?? ""}
          onChange={(e) => setRunId(e.target.value || null)}
        >
          <option value="">Open an existing run…</option>
          {runs.map((r) => (
            <option key={r.run_id} value={r.run_id}>
              {r.run_id} · {r.status} {r.final_pass_rate != null ? `· ${pct(r.final_pass_rate)}` : ""}
            </option>
          ))}
        </select>
      </header>

      {err && <div className="mb-4 rounded-lg bg-rose-50 px-4 py-2 text-sm text-rose-700">{err}</div>}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-1">
          <Section title="1 · Brief & documents">
            <textarea
              className="h-40 w-full resize-none rounded-lg border border-slate-300 p-3 text-sm focus:border-indigo-500 focus:outline-none"
              placeholder="One paragraph: who the assistant serves, what it must answer, what it must refuse…"
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
            />
            <label className="mt-3 block cursor-pointer rounded-lg border-2 border-dashed border-slate-300 p-4 text-center text-sm text-slate-500 hover:border-indigo-400">
              <input type="file" multiple className="hidden" onChange={(e) => setFiles(e.target.files)} />
              {files?.length ? `${files.length} document(s): ${Array.from(files).map((f) => f.name).join(", ")}` : "Choose documents (pdf, md, txt, csv, docx, html)"}
            </label>
            <button
              onClick={build}
              disabled={busy}
              className="mt-4 w-full rounded-lg bg-indigo-600 py-2.5 font-semibold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
            >
              {busy ? "Starting…" : "Build Agent"}
            </button>
            <p className="mt-2 text-xs text-slate-400">Runs unattended: clarifying questions are answered with recorded assumptions.</p>
          </Section>

          {detail && (
            <Section title="2 · Pipeline" right={<span className="text-xs text-slate-400">{m?.status}</span>}>
              <ol className="space-y-1.5">
                {STAGES.map((s) => {
                  const done = reached.has(s) && lastStage?.stage !== s;
                  const active = lastStage?.stage === s && m?.status === "running";
                  return (
                    <li key={s} className="flex items-center gap-2 text-sm">
                      <span
                        className={`h-2.5 w-2.5 rounded-full ${done || (reached.has(s) && m?.status !== "running") ? "bg-emerald-500" : active ? "animate-pulse bg-indigo-500" : "bg-slate-200"}`}
                      />
                      <span className={reached.has(s) ? "text-slate-800" : "text-slate-400"}>{s.replace("_", " ")}</span>
                    </li>
                  );
                })}
              </ol>
              {lastStage && <p className="mt-3 text-xs text-slate-500">Latest: {lastStage.stage}: {lastStage.detail}</p>}
              {m?.stop_reason && <p className="mt-2 text-xs text-slate-500">Stop reason: {m.stop_reason}</p>}
              {m?.error && <p className="mt-2 text-xs text-rose-600">{m.error}</p>}
            </Section>
          )}

          {detail?.tool_decisions && (
            <Section title="Tools (deny by default)">
              <ul className="space-y-2 text-sm">
                {detail.tool_decisions.map((t) => (
                  <li key={t.tool}>
                    <span className={`mr-2 rounded px-1.5 py-0.5 text-xs font-semibold ${t.selected ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-500"}`}>
                      {t.selected ? "attached" : "rejected"}
                    </span>
                    <span className="font-medium">{t.tool}</span>
                    <p className="text-xs text-slate-500">{t.reason}</p>
                  </li>
                ))}
              </ul>
            </Section>
          )}
        </div>

        <div className="space-y-6 lg:col-span-2">
          {best && (
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              {[
                ["Final score", pct(best.pass_rate), `${best.passed}/${best.total} cases`],
                ["Baseline", pct(m?.baseline_pass_rate), "agent v0"],
                ["Hallucinations", String(best.hallucinations), `refusal recall ${pct(best.refusal_recall)}`],
                ["Retrieval hit", pct(best.retrieval_hit_rate), `${best.errors} errors`],
              ].map(([k, v, s]) => (
                <div key={k} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="text-xs uppercase tracking-wide text-slate-500">{k}</div>
                  <div className="mt-1 text-3xl font-bold">{v}</div>
                  <div className="text-xs text-slate-400">{s}</div>
                </div>
              ))}
            </div>
          )}

          {cards.length > 0 && (
            <Section title="3 · Iteration scorecards">
              <div className="overflow-x-auto">
                <table className="w-full text-sm [&_td]:pr-3 [&_th]:pr-3">
                  <thead className="text-left text-xs text-slate-500">
                    <tr>
                      <th className="py-1">iter</th><th>change</th><th>decision</th><th>pass</th><th>halluc.</th><th>wrong ref.</th>
                      {categories.map((c) => <th key={c}>{c.replace("_", " ")}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {cards.map((c) => (
                      <tr key={c.iteration} className={`border-t border-slate-100 ${c.agent_version === m?.final_agent_version ? "bg-indigo-50/60" : ""}`}>
                        <td className="py-1.5">{c.iteration}</td>
                        <td className="font-mono text-xs">{c.action ? `${c.action.field}` : "baseline"}</td>
                        <td>{c.action?.decision ?? "–"}</td>
                        <td className="font-semibold">{pct(c.pass_rate)}</td>
                        <td>{c.hallucinations}</td>
                        <td>{c.wrong_refusals}</td>
                        {categories.map((k) => <td key={k}>{c.by_category[k] ? `${c.by_category[k].pass}/${c.by_category[k].n}` : "–"}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {detail?.actions?.map((a) => (
                <p key={a.iteration} className="mt-3 text-xs text-slate-600">
                  <b>Iter {a.iteration}</b> · {a.category} → <code>{a.target_field}</code> · {pct(a.score_before)} → {pct(a.score_after)} ·
                  fixed {a.fixed.length}, regressed {a.regressed.length} · <b>{a.decision}</b>. {a.rationale}
                </p>
              ))}
            </Section>
          )}

          {detail?.groundability && (
            <Section title="Groundability guard" right={<span className="text-xs text-slate-500">verdict: {detail.groundability.verdict}</span>}>
              <div className="flex flex-wrap gap-2">
                {detail.groundability.topics.map((t) => (
                  <span key={t.topic_id} title={t.rationale} className={`rounded-full px-2.5 py-1 text-xs ${statusColor[t.status] ?? ""}`}>
                    {t.topic} · {t.status}
                  </span>
                ))}
              </div>
            </Section>
          )}

          {detail && detail.remaining_failures?.length > 0 && (
            <Section title="What still fails, and why">
              <ul className="space-y-2 text-sm">
                {detail.remaining_failures.map((f) => (
                  <li key={f.case_id} className="rounded-lg bg-slate-50 p-2">
                    <span className="mr-2 font-mono text-xs">{f.case_id}</span>
                    <span className="mr-2 rounded bg-rose-100 px-1.5 text-xs text-rose-800">{f.failure_category ?? f.verdict}</span>
                    <span className="text-xs text-slate-500">{f.category}</span>
                    <p className="mt-1 text-xs text-slate-600">{f.diagnosis}</p>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          {detail?.has_agent && (
            <Section title="4 · Chat with the generated agent">
              <div className="h-72 space-y-3 overflow-y-auto rounded-lg bg-slate-50 p-3">
                {chat.length === 0 && <p className="text-sm text-slate-400">Ask anything. The agent answers only from its documents, cites sources, and refuses out-of-scope questions.</p>}
                {chat.map((c, i) => (
                  <div key={i} className={c.role === "user" ? "text-right" : ""}>
                    <div className={`inline-block max-w-[85%] rounded-2xl px-3 py-2 text-sm ${c.role === "user" ? "bg-indigo-600 text-white" : "bg-white shadow-sm"}`}>
                      {c.text}
                      {c.meta && <div className="mt-1 text-[11px] text-slate-400">{c.meta}</div>}
                    </div>
                  </div>
                ))}
                <div ref={chatEnd} />
              </div>
              <div className="mt-3 flex gap-2">
                <input
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                  placeholder="Ask the generated agent…"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && ask()}
                />
                <button onClick={ask} disabled={asking} className="rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white disabled:opacity-50">
                  {asking ? "…" : "Send"}
                </button>
              </div>
            </Section>
          )}

          {report && (
            <Section title="Final report (markdown)">
              <pre className="max-h-96 overflow-auto whitespace-pre-wrap text-xs text-slate-700">{report}</pre>
            </Section>
          )}
        </div>
      </div>
    </main>
  );
}
