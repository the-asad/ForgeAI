"use client";

import { useMemo, useState } from "react";
import type { CaseResult, EvalSuite as Suite } from "../lib/api";
import { CATEGORY_HELP, CATEGORY_LABEL, FAILURE_LABEL, TOOL_LABEL, humanize } from "../lib/format";
import { Badge, CountUp, Empty, Icon, Reveal, SectionHeader, Tip, useInView } from "./ui";

const CAT_COLOR: Record<string, string> = {
  answerable: "#4a55e0",
  ambiguous: "#8a7cf0",
  multi_doc: "#2c8fb8",
  out_of_scope: "#c98a2b",
  tool_required: "#2f9a68",
};

export function EvalSuite({ suite, results, sha, onRaw }: { suite: Suite | null; results: CaseResult[] | null; sha?: string; onRaw: () => void }) {
  const [cat, setCat] = useState<string>("all");
  const [status, setStatus] = useState<"all" | "pass" | "fail">("all");
  const [open, setOpen] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [barRef, barSeen] = useInView<HTMLDivElement>(0.4);
  const byId = useMemo(() => Object.fromEntries((results ?? []).map((r) => [r.case_id, r])), [results]);
  if (!suite) return <Empty>No evaluation suite for this run yet.</Empty>;

  const total = suite.cases.length;
  const counts = suite.cases.reduce<Record<string, { n: number; pass: number }>>((a, c) => {
    const x = (a[c.category] ??= { n: 0, pass: 0 });
    x.n += 1;
    if (byId[c.case_id]?.verdict === "pass") x.pass += 1;
    return a;
  }, {});
  const passed = Object.values(counts).reduce((a, x) => a + x.pass, 0);
  const attention = total - passed;
  const isPass = (id: string) => byId[id]?.verdict === "pass";
  // failures first, so the interesting rows are what you see by default
  const rows = suite.cases
    .filter((c) => (cat === "all" || c.category === cat) && (status === "all" || (status === "pass" ? isPass(c.case_id) : byId[c.case_id] && !isPass(c.case_id))))
    .sort((a, b) => Number(isPass(a.case_id)) - Number(isPass(b.case_id)));
  const visible = showAll ? rows : rows.slice(0, 8);

  return (
    <section id="evaluation" className="scroll-mt-32" aria-labelledby="eval-title">
      <SectionHeader id="eval-title" eyebrow="06 · How it was tested" size="xl"
        title={<>ForgeAI tested this agent <span className="text-accent">{total}</span> different ways.</>}
        subtitle="The tests were written automatically from the documents, then locked before any improvement was tried, so ForgeAI can't raise its score by changing the test."
        tech="Eval generator · frozen suite" />

      {/* visual summary first */}
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {Object.entries(counts).map(([k, v], i) => (
          <Reveal key={k} delay={i * 80}>
            <button type="button" aria-pressed={cat === k} onClick={() => setCat(cat === k ? "all" : k)}
              className={`card lift w-full rounded-[1.75rem] p-6 text-left ${cat === k ? "ring-2 ring-accent/40" : ""}`}>
              <span className="mb-3 block h-1.5 w-8 rounded-full" style={{ background: CAT_COLOR[k] ?? "#888" }} />
              <span className="display block text-5xl"><CountUp value={v.n} /></span>
              <span className="mt-2 flex items-center gap-1.5 font-medium">{CATEGORY_LABEL[k] ?? humanize(k)}</span>
              <span className="mt-0.5 block text-sm text-muted">{CATEGORY_HELP[k]}</span>
              <span className={`mt-3 block text-sm font-medium ${v.pass === v.n ? "text-ok" : "text-warn"}`}>{v.pass} of {v.n} passed</span>
            </button>
          </Reveal>
        ))}
      </div>

      <div ref={barRef} className="accent-panel mt-8 rounded-[1.75rem] p-6 sm:p-8">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <p className="display text-3xl sm:text-4xl">{passed} passed <span className="text-faint">·</span> <span className="text-warn">{attention} need{attention === 1 ? "s" : ""} attention</span></p>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-white/80 px-3 py-1 font-mono text-muted">sha256 {sha?.slice(0, 12)}…</span>
            <button type="button" onClick={onRaw} className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-fg transition hover:bg-white"><Icon name="code" className="h-3.5 w-3.5" />View raw artifact</button>
          </div>
        </div>
        <div className="mt-5 flex h-3 overflow-hidden rounded-full bg-accent/10" role="img" aria-label={`${passed} of ${total} tests passed`}>
          <div className="h-full rounded-l-full bg-[#2f9a68] transition-[width] duration-[1200ms] ease-out" style={{ width: barSeen ? `${(passed / total) * 100}%` : "0%" }} />
          <div className="h-full bg-[#d99a2b] transition-[width] delay-700 duration-500" style={{ width: barSeen ? `${(attention / total) * 100}%` : "0%" }} />
        </div>
        <p className="mt-4 text-sm text-muted">{suite.rejected.length} more generated test{suite.rejected.length === 1 ? " was" : "s were"} thrown out during validation, for example because an expected fact could not be found word-for-word in the source.</p>
      </div>

      <div className="mt-10">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <h3 className="mr-3 text-xl font-semibold tracking-tight">Explore the tests</h3>
          {([["all", "All"], ["pass", "Passed"], ["fail", "Needs attention"]] as const).map(([s, label]) => (
            <button key={s} type="button" aria-pressed={status === s} onClick={() => setStatus(s)}
              className={`rounded-full border px-4 py-1.5 text-sm transition-colors duration-200 ${status === s ? "border-fg bg-fg text-bg" : "border-line-strong text-muted hover:text-fg"}`}>{label}</button>
          ))}
          {cat !== "all" && <button type="button" onClick={() => setCat("all")} className="ml-1 inline-flex items-center gap-1 rounded-full bg-accent-soft px-3 py-1.5 text-sm text-accent">{CATEGORY_LABEL[cat]} <Icon name="x" className="h-3.5 w-3.5" /></button>}
          <span className="ml-auto text-sm text-faint">{rows.length} shown</span>
        </div>
        <ul className="space-y-2">
          {visible.map((c) => {
            const r = byId[c.case_id];
            const ok = r?.verdict === "pass";
            const isOpen = open === c.case_id;
            return (
              <li key={c.case_id} className={`overflow-hidden rounded-2xl border transition-colors ${ok ? "border-line bg-surface/60" : "border-warn/35 bg-surface shadow-[0_14px_30px_-24px_rgb(153_97_0/0.6)]"}`}>
                <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : c.case_id)} className="flex w-full items-start gap-4 px-5 py-4 text-left transition-colors hover:bg-tint">
                  <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${ok ? "bg-ok/10 text-ok" : r?.verdict === "error" ? "bg-warn/15 text-warn" : "bg-bad/10 text-bad"}`}>
                    <Icon name={ok ? "check" : r?.verdict === "error" ? "warn" : "x"} className="h-3.5 w-3.5" />
                    <span className="sr-only">{ok ? "Passed" : r?.verdict === "error" ? "Error" : "Failed"}</span>
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className={`block ${ok ? "text-muted" : "font-medium text-fg"}`}>{c.question}</span>
                    <span className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-faint">
                      <span className="font-mono">{c.case_id}</span>·<span>{CATEGORY_LABEL[c.category] ?? c.category}</span>·
                      <span>should {c.expected_behavior === "refuse" ? "refuse" : "answer"}</span>
                      {c.expected_tool && <>·<span>needs {TOOL_LABEL[c.expected_tool] ?? c.expected_tool}</span></>}
                      {c.expected_docs[0] && <>·<span className="font-mono">{c.expected_docs[0]}</span></>}
                    </span>
                  </span>
                  <Icon name="down" className={`mt-1 h-4 w-4 shrink-0 text-faint transition-transform duration-200 ${isOpen ? "rotate-180" : ""}`} />
                </button>
                {isOpen && r && (
                  <div className="animate-rise space-y-4 border-t border-line bg-paper px-5 py-5 text-sm sm:pl-16">
                    {c.key_facts.length > 0 && (
                      <div><div className="eyebrow mb-1.5">Expected facts (found in the source)</div>
                        <ul className="flex flex-wrap gap-1.5">{c.key_facts.map((f) => <li key={f} className="rounded-lg border border-line bg-surface px-2.5 py-1 text-xs text-muted">{f}</li>)}</ul></div>
                    )}
                    <div><div className="eyebrow mb-1.5">The agent {r.response.refused ? "refused" : "answered"}</div>
                      <p className="leading-relaxed text-fg">{r.response.refused ? r.response.refusal_reason || "(refused)" : r.response.answer}</p>
                      {r.response.citations.length > 0 && <p className="mt-1 font-mono text-[11px] text-faint">cites {r.response.citations.join(", ")}</p>}
                    </div>
                    <div><div className="eyebrow mb-1.5">Checks</div>
                      <ul className="flex flex-wrap gap-1.5">
                        {r.checks.map((k) => (
                          <li key={k.name}><Tip text={k.detail}><span tabIndex={0}><Badge tone={k.passed ? "ok" : "bad"} icon={k.passed ? "check" : "x"}>{humanize(k.name)} · {k.method === "llm" ? "judge" : "rule"}</Badge></span></Tip></li>
                        ))}
                      </ul>
                    </div>
                    {r.failure_category && <p className="text-warn">Diagnosed as {FAILURE_LABEL[r.failure_category] ?? r.failure_category}: {r.diagnosis}</p>}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        {rows.length > 8 && (
          <button type="button" onClick={() => setShowAll((s) => !s)} className="mx-auto mt-5 flex items-center gap-2 rounded-full border border-line-strong bg-surface px-5 py-2.5 text-sm font-medium transition hover:-translate-y-0.5">
            {showAll ? "Show fewer" : `Show all ${rows.length} tests`} <Icon name="down" className={`h-4 w-4 transition-transform ${showAll ? "rotate-180" : ""}`} />
          </button>
        )}
      </div>
    </section>
  );
}
