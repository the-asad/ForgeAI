"use client";

import { useState } from "react";
import type { Groundability as G, Topic } from "../lib/api";
import { pct } from "../lib/format";
import { Badge, Empty, Icon, Reveal, SectionHeader, type Tone } from "./ui";

const META: Record<string, { label: string; tone: Tone; icon: string; chip: string; ink: string }> = {
  supported: { label: "Supported", tone: "ok", icon: "check", chip: "border-ok/25 bg-ok/[0.07] hover:bg-ok/[0.12]", ink: "text-ok" },
  partial: { label: "Partly covered", tone: "warn", icon: "warn", chip: "border-warn/30 bg-warn/[0.08] hover:bg-warn/[0.14]", ink: "text-warn" },
  unsupported: { label: "Not covered", tone: "bad", icon: "x", chip: "border-bad/25 bg-bad/[0.07] hover:bg-bad/[0.12]", ink: "text-bad" },
  tool_supported: { label: "Covered by a tool", tone: "info", icon: "wrench", chip: "border-info/25 bg-info/[0.07] hover:bg-info/[0.12]", ink: "text-info" },
};

export function Groundability({ g }: { g: G | null }) {
  const [sel, setSel] = useState<Topic | null>(null);
  if (!g) return <Empty>No knowledge check for this run.</Empty>;
  const counts = g.topics.reduce<Record<string, number>>((a, t) => ({ ...a, [t.status]: (a[t.status] ?? 0) + 1 }), {});
  const refused = g.topics.filter((t) => t.status === "unsupported");
  return (
    <section id="knowledge" className="scroll-mt-32" aria-labelledby="knowledge-title">
      <SectionHeader id="knowledge-title" title="What this agent actually knows." subtitle="ForgeAI checks this before it lets the agent answer. Topics your documents don't cover are turned into polite refusals instead of guesses." tech="Groundability check" />
      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <div className="card self-start rounded-[2rem] p-6 sm:p-8">
          <ul className="flex flex-wrap gap-2.5">
            {g.topics.map((t, i) => {
              const m = META[t.status] ?? META.partial;
              const active = sel?.topic_id === t.topic_id;
              return (
                <Reveal as="li" key={t.topic_id} delay={i * 50}>
                  <button type="button" aria-pressed={active} onClick={() => setSel(active ? null : t)}
                    className={`inline-flex items-center gap-2 rounded-2xl border px-4 py-3 text-[15px] font-medium text-fg transition-all duration-200 hover:-translate-y-0.5 ${m.chip} ${active ? "ring-2 ring-accent/40" : ""}`}>
                    <Icon name={m.icon} className={`h-4 w-4 ${m.ink}`} />
                    <span className="first-letter:uppercase">{t.topic}</span>
                    <span className="sr-only">: {m.label}</span>
                  </button>
                </Reveal>
              );
            })}
          </ul>
          <div className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted" aria-label="Legend">
            {Object.entries(META).filter(([k]) => counts[k]).map(([k, v]) => (
              <span key={k} className="inline-flex items-center gap-1.5"><Icon name={v.icon} className={`h-3.5 w-3.5 ${v.ink}`} />{v.label} · {counts[k]}</span>
            ))}
          </div>
          {sel ? (
            <div className="glass mt-6 animate-rise rounded-2xl p-5" aria-live="polite">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-lg font-semibold first-letter:uppercase">{sel.topic}</span>
                <Badge tone={(META[sel.status] ?? META.partial).tone}>{(META[sel.status] ?? META.partial).label}</Badge>
                <span className="font-mono text-[11px] text-faint">{sel.topic_id}</span>
              </div>
              <p className="mt-2 leading-relaxed text-muted">{sel.rationale}</p>
              {sel.evidence.length > 0 ? (
                <div className="mt-4 space-y-2">
                  <div className="eyebrow">Where ForgeAI found it</div>
                  {sel.evidence.slice(0, 3).map((e) => (
                    <blockquote key={e.chunk_id} className="rounded-xl border-l-2 border-accent/50 bg-paper px-4 py-2.5 text-sm leading-relaxed text-muted">
                      <span className="mb-1 block font-mono text-[11px] text-faint">{e.chunk_id} · score {e.score.toFixed(2)}</span>
                      {e.snippet.length > 320 ? e.snippet.slice(0, 320) + "…" : e.snippet}
                    </blockquote>
                  ))}
                </div>
              ) : <p className="mt-3 text-sm text-faint">No supporting passage was found in the documents.</p>}
            </div>
          ) : <p className="mt-6 text-sm text-faint">Select a topic to see the evidence behind it.</p>}
        </div>

        <aside className="flex flex-col gap-5">
          <div className="accent-panel rounded-[2rem] p-7">
            <div className="display text-6xl text-accent">{pct(g.supported_ratio)}</div>
            <p className="mt-2 text-base text-muted">of requested topics are supported by the documents or a tool.</p>
            <p className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-sm font-medium text-fg">
              <Icon name="shield" className="h-4 w-4" />{g.verdict === "proceed_narrowed" ? "Scope narrowed safely" : g.verdict === "proceed" ? "Everything requested is covered" : "Stopped: too little is covered"}
            </p>
          </div>
          {refused.length > 0 && (
            <div className="card rounded-[2rem] p-7">
              <div className="eyebrow mb-3">The agent will refuse</div>
              <ul className="space-y-2.5">
                {refused.map((t) => (
                  <li key={t.topic_id} className="flex items-center gap-2.5 text-base font-medium"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-bad/10 text-bad"><Icon name="x" className="h-3.5 w-3.5" /></span><span className="first-letter:uppercase">{t.topic}</span></li>
                ))}
              </ul>
              {g.unsupported_requests.length > 0 && (
                <p className="mt-4 border-t border-line pt-4 text-sm text-muted">Also requested, but nothing provides it: {g.unsupported_requests.join("; ")}.</p>
              )}
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
