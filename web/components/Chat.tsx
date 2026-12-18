"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { chat, type ChatReply, type EvalSuite } from "../lib/api";
import { TOOL_LABEL, pct } from "../lib/format";
import { Icon, Spinner } from "./ui";

type Msg = { role: "user"; text: string } | { role: "agent"; text: string; reply?: ChatReply; failed?: boolean };

/** Suggested questions are real questions from the run's own eval suite (never hard-coded domain text). */
function samples(suite: EvalSuite | null): { q: string; kind: string; icon: string }[] {
  if (!suite) return [];
  const pick = (cat: string, n: number) => suite.cases.filter((c) => c.category === cat).slice(0, n);
  const out = [
    ...pick("answerable", 2).map((c) => ({ q: c.question, kind: "Answered from the documents", icon: "doc" })),
    ...pick("tool_required", 1).map((c) => ({ q: c.question, kind: "Needs a tool", icon: "wrench" })),
    ...pick("out_of_scope", 1).map((c) => ({ q: c.question, kind: "Should be refused", icon: "shield" })),
  ];
  if (out.length < 4) out.splice(2, 0, ...pick("ambiguous", 4 - out.length).map((c) => ({ q: c.question, kind: "Vague question", icon: "chat" })));
  return out.slice(0, 4);
}

/** Readable source label: "spares_catalogue_csv#c0" -> "spares_catalogue.csv". */
const sourceLabel = (id: string) => id.split("#")[0].replace(/_(md|txt|csv|tsv|pdf|docx|html|json)$/, ".$1");

export function Chat({ runId, title, quality, hasAgent, suite }: { runId: string; title: string; quality?: number; hasAgent: boolean; suite: EvalSuite | null }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const prompts = useMemo(() => samples(suite), [suite]);

  useEffect(() => setMsgs([]), [runId]);
  useEffect(() => {
    const el = box.current; // scroll the conversation only, never the page
    if (el && (msgs.length || busy)) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [msgs, busy]);

  async function send(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    const history: [string, string][] = [];
    msgs.forEach((m, i) => { if (m.role === "user" && msgs[i + 1]?.role === "agent") history.push([m.text, msgs[i + 1].text]); });
    setMsgs((m) => [...m, { role: "user", text: question }]);
    setQ("");
    setBusy(true);
    try {
      const r = await chat(runId, question, history);
      setMsgs((m) => [...m, { role: "agent", text: r.refused ? r.refusal_reason : r.answer, reply: r }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "agent", text: `The agent could not be reached: ${String(e).slice(0, 200)}`, failed: true }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="agent" className="warm relative scroll-mt-20 overflow-clip" aria-labelledby="chat-title">
      <div className="relative mx-auto max-w-6xl px-5 py-28 sm:px-8 lg:py-32">
        <div className="mb-12 text-center">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white bg-white/70 px-4 py-1.5 text-sm text-muted shadow-sm">09 · Try the result <span className="text-faint">·</span> <span className="font-medium text-accent">Live agent</span></div>
          <h2 id="chat-title" className="mx-auto max-w-3xl text-balance text-4xl font-normal leading-[1.05] tracking-[-0.03em] text-fg sm:text-5xl lg:text-[4rem]">Now talk to the agent ForgeAI built.</h2>
          <p className="mx-auto mt-5 max-w-2xl text-lg text-muted">It loads from its saved definition and runs on the same code the tests used. It answers only from its documents, shows its sources, and refuses what they don&apos;t cover.</p>
        </div>

        <div className="warm-card mx-auto flex h-[40rem] max-w-4xl flex-col overflow-hidden rounded-[1.75rem]">
          <div className="flex flex-wrap items-center gap-2.5 border-b border-line px-5 py-4 sm:px-6">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent-soft text-accent"><Icon name="spark" className="h-4 w-4" /></span>
            <span className="font-semibold">{title}</span>
            {quality !== undefined && <span className="rounded-full bg-ok/15 px-2.5 py-0.5 text-xs font-medium text-ok">{pct(quality)} tested quality</span>}
            <span className="rounded-full bg-info/15 px-2.5 py-0.5 text-xs font-medium text-info">Knowledge-grounded</span>
            {msgs.length > 0 && <button type="button" onClick={() => setMsgs([])} className="ml-auto text-sm text-faint transition hover:text-fg">Start over</button>}
          </div>

          <div ref={box} className="flex-1 space-y-5 overflow-y-auto px-5 py-6 sm:px-8" aria-live="polite">
            {!hasAgent ? (
              <p className="text-muted">This run has no finished agent yet (it is still running, halted or failed).</p>
            ) : msgs.length === 0 ? (
              <div className="flex h-full flex-col justify-center">
                <p className="mb-3 text-xs font-semibold uppercase tracking-[0.14em] text-faint">Quick start · from this agent&apos;s own test suite</p>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {prompts.map((p) => (
                    <li key={p.q}>
                      <button type="button" onClick={() => send(p.q)} className="warm-tile group flex h-full w-full items-start gap-3.5 rounded-2xl p-4 text-left">
                        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent"><Icon name={p.icon} className="h-4 w-4" /></span>
                        <span className="min-w-0"><span className="block font-semibold text-fg">{p.kind}</span><span className="mt-1 block text-sm leading-snug text-muted">{p.q}</span></span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              msgs.map((m, i) => (m.role === "user" ? <UserBubble key={i} text={m.text} /> : <AgentBubble key={i} m={m} />))
            )}
            {busy && <div className="flex items-center gap-2 text-sm text-muted"><Spinner /> Searching the documents and answering…</div>}
          </div>

          <form onSubmit={(e) => { e.preventDefault(); send(q); }} className="flex items-end gap-2 border-t border-line bg-white/60 p-3 sm:p-4">
            <label htmlFor="chat-input" className="sr-only">Ask the generated agent</label>
            <textarea id="chat-input" value={q} rows={1} disabled={!hasAgent}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(q); } }}
              placeholder="Ask the generated agent…"
              className="max-h-32 min-h-[48px] flex-1 resize-none rounded-2xl border border-line bg-white px-4 py-3 text-base text-fg placeholder:text-faint transition focus:border-accent/60 focus:outline-none disabled:opacity-50" />
            <button type="submit" disabled={busy || !q.trim() || !hasAgent} className="inline-flex h-12 items-center gap-2 rounded-2xl bg-accent px-5 text-sm font-semibold text-white shadow-[0_10px_24px_-12px_rgb(194_85_27/0.8)] transition hover:-translate-y-0.5 hover:bg-accent-strong disabled:translate-y-0 disabled:bg-[#e8e2dc] disabled:text-faint disabled:shadow-none">
              <Icon name="send" className="h-4 w-4" /> Send
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex animate-rise justify-end">
      <div className="max-w-[80%] rounded-3xl rounded-br-lg bg-accent px-5 py-3 text-[15px] leading-relaxed text-white">{text}</div>
    </div>
  );
}

function AgentBubble({ m }: { m: Extract<Msg, { role: "agent" }> }) {
  const r = m.reply;
  const refused = r?.refused;
  return (
    <div className="flex animate-rise gap-3">
      <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent"><Icon name="spark" className="h-4 w-4" /></span>
      <div className="max-w-[85%]">
        <div className={`rounded-3xl rounded-tl-lg border px-5 py-3.5 ${m.failed ? "border-bad/40 bg-bad/10" : refused ? "border-warn/40 bg-warn/10" : "border-line bg-white"}`}>
          {refused && <div className="mb-1.5 flex items-center gap-1.5 text-sm font-semibold text-warn"><Icon name="shield" className="h-4 w-4" />Safely refused</div>}
          <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-fg">{m.text || (refused ? "No reason given." : "")}</p>
          {refused && <p className="mt-1.5 text-xs text-muted">The documents don&apos;t cover this, so the agent declined instead of guessing.</p>}
          {r?.error && <p className="mt-1 text-xs text-bad">Runtime error: {r.error}</p>}
        </div>
        {r && !m.failed && (
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 px-2 text-xs text-faint">
            {r.citations.length > 0 && (
              <span className="flex flex-wrap items-center gap-1.5"><Icon name="doc" className="h-3.5 w-3.5" />Sources
                {[...new Set(r.citations)].map((c) => <span key={c} title={c} className="rounded-md bg-tint px-1.5 py-0.5 font-mono text-[11px] text-muted">{sourceLabel(c)}</span>)}
              </span>
            )}
            {r.tool_calls.length > 0 && (
              <span className="flex flex-wrap items-center gap-1.5"><Icon name="wrench" className="h-3.5 w-3.5" />Tools
                {r.tool_calls.map((t, i) => <span key={i} title={JSON.stringify(t.args)} className="rounded-md bg-info/15 px-1.5 py-0.5 text-info">{TOOL_LABEL[t.name] ?? t.name} <code className="font-mono text-[10.5px] opacity-80">{JSON.stringify(t.args).slice(0, 40)}</code></span>)}
              </span>
            )}
            {!refused && <span className="flex items-center gap-1 text-ok"><Icon name="check" className="h-3.5 w-3.5" />Knowledge-grounded</span>}
          </div>
        )}
      </div>
    </div>
  );
}
