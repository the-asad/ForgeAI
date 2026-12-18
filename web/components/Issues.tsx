"use client";

import type { Action, CaseResult, Failure, ReviewNotes } from "../lib/api";
import { CATEGORY_LABEL, FAILURE_LABEL, FIELD_LABEL, TOOL_LABEL } from "../lib/format";
import { Disclosure, Empty, Icon, Reveal, SectionHeader } from "./ui";

const noteFor = (notes: ReviewNotes | null, id: string) =>
  notes?.notes.find((n) => n.case_id === id || n.case_id.split(/[ ,]/)[0] === id) ?? null;

/** Plain-language headline + summary derived from the stored checks (no invented reasons). */
function explain(f: Failure, r?: CaseResult): { label: string; summary: string } {
  const check = (n: string) => r?.checks.find((c) => c.name === n);
  const cat = f.failure_category ?? "";
  if (f.verdict === "error") return { label: "Could not be graded", summary: "The grading step could not run for this test, so it counts as not passed." };
  if (cat === "wrong_refusal") return { label: "Wrong refusal", summary: "The agent had the right evidence in front of it, but refused to answer." };
  if (cat === "retrieval_miss") return { label: "Missed the evidence", summary: "The agent never found the passage that answers this question." };
  if (cat === "hallucination") {
    if (r?.expected_behavior === "refuse") return { label: "Answered instead of refusing", summary: "The test expected a refusal, but the agent gave an answer." };
    return { label: "Unsupported claim", summary: "The answer contains something the documents don't support." };
  }
  if (check("tool_used") && !check("tool_used")!.passed) {
    const tool = r?.checks && f.diagnosis.match(/expected (\w+)/)?.[1];
    return { label: "Tool-use defect", summary: `The ${tool ? TOOL_LABEL[tool] ?? tool : "required"} tool was available, but the agent didn't use it.` };
  }
  if (check("citations_valid") && !check("citations_valid")!.passed) return { label: "Citation problem", summary: "The answer didn't cite its source correctly." };
  return { label: FAILURE_LABEL[cat] ?? "Incomplete answer", summary: "The evidence was found, but the answer missed some expected facts." };
}

export function Issues({ failures, results, actions, notes }: { failures: Failure[]; results: CaseResult[] | null; actions: Action[]; notes: ReviewNotes | null }) {
  const byId = Object.fromEntries((results ?? []).map((r) => [r.case_id, r]));
  const runNotes = (notes?.notes ?? []).filter((n) => !failures.some((f) => noteFor(notes, f.case_id) === n));
  return (
    <section id="issues" className="scroll-mt-32" aria-labelledby="issues-title">
      <SectionHeader id="issues-title" eyebrow="08 · What still fails" size="xl" title="What still isn't perfect."
        subtitle="ForgeAI doesn't hide its remaining failures. Each one is explained from the stored evidence, including what was tried to fix it." tech="Honest reporting" />
      {failures.length === 0 ? (
        <Empty>No remaining failures in the selected version. Read the test suite before trusting a perfect score.</Empty>
      ) : (
        <div className={`grid gap-5 ${failures.length > 1 ? "lg:grid-cols-2" : "max-w-3xl"}`}>
          {failures.map((f, i) => {
            const r = byId[f.case_id];
            const { label, summary } = explain(f, r);
            const retrieved = r?.checks.find((c) => c.name === "source_retrieved");
            const tools = r?.response.tool_calls.map((t) => t.name) ?? [];
            const tried = actions.filter((a) => a.addressed_cases.includes(f.case_id) || a.fixed.includes(f.case_id));
            const note = noteFor(notes, f.case_id);
            return (
              <Reveal key={f.case_id} delay={i * 120}>
                <article className="card h-full rounded-[2rem] p-7 sm:p-8">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-faint">{f.case_id}</span>
                    <span className="rounded-full bg-bad/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-bad">{label}</span>
                    <span className="rounded-full bg-tint px-3 py-1 text-xs text-muted">{CATEGORY_LABEL[f.category] ?? f.category}</span>
                  </div>
                  <p className="mt-5 text-xl font-semibold leading-snug tracking-tight">{summary}</p>
                  {r && <p className="mt-3 text-muted">“{r.question}”</p>}
                  {note && (
                    <p className="mt-4 flex gap-2 rounded-2xl bg-info/[0.07] px-4 py-3 text-sm text-info">
                      <Icon name="eye" className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>A reviewer looked at this case: <strong className="font-semibold">{note.classification}</strong>.</span>
                    </p>
                  )}
                  <Disclosure className="mt-5 border-t border-line pt-4" summary={<span className="text-sm font-medium text-accent">See diagnosis</span>}>
                    <div className="mt-4 space-y-4 text-sm">
                      {r && (
                        <div className="rounded-2xl bg-paper p-4">
                          <div className="eyebrow mb-1.5">The agent {r.response.refused ? "refused" : "answered"}</div>
                          <p className="leading-relaxed text-fg">{r.response.refused ? r.response.refusal_reason || "(no reason given)" : r.response.answer}</p>
                          {r.response.citations.length > 0 && <p className="mt-1 font-mono text-[11px] text-faint">cites {r.response.citations.join(", ")}</p>}
                        </div>
                      )}
                      <dl className="grid grid-cols-2 gap-x-6 gap-y-2">
                        <Row k="Evidence found" v={retrieved ? (retrieved.passed ? "yes" : "no") : "n/a"} ok={retrieved?.passed} />
                        <Row k="Expected" v={r?.expected_behavior ?? "n/a"} />
                        <Row k="Actual" v={r ? (r.response.refused ? "refused" : "answered") : "n/a"} />
                        {r?.checks.some((c) => c.name === "tool_used") && <Row k="Tools used" v={tools.length ? tools.join(", ") : "none"} ok={r.checks.find((c) => c.name === "tool_used")?.passed} />}
                        <Row k="Category" v={f.failure_category ?? f.verdict} mono />
                      </dl>
                      <p className="text-faint"><span className="text-muted">Stored diagnosis:</span> {f.diagnosis}</p>
                      {tried.length > 0 && (
                        <div>
                          <div className="eyebrow mb-1.5">Fixes attempted</div>
                          <ul className="space-y-1">
                            {tried.map((a) => (
                              <li key={a.iteration} className="text-muted">
                                <span className="font-mono text-faint">iter {a.iteration}</span> · {FIELD_LABEL(a.target_field)}: {a.fixed.includes(f.case_id) ? "fixed this case" : "did not fix this case"}
                                {a.regressed.length > 0 && <> but broke {a.regressed.join(", ")}</>} → <span className="font-medium text-fg">{a.decision}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {note && (
                        <div className="rounded-2xl border border-info/20 bg-info/[0.05] p-4">
                          <div className="eyebrow mb-1.5">Post-run reviewer note</div>
                          <p className="leading-relaxed text-muted">{note.note}</p>
                          <p className="mt-2 text-xs text-faint">Notes explain results. They never change a verdict or the score.</p>
                        </div>
                      )}
                    </div>
                  </Disclosure>
                </article>
              </Reveal>
            );
          })}
        </div>
      )}
      {runNotes.length > 0 && (
        <div className="mt-6 rounded-[1.75rem] border border-line bg-surface/60 px-6 py-4">
          <Disclosure summary={<span className="flex items-center gap-2 text-sm font-medium text-muted"><Icon name="info" className="h-4 w-4" />Historical evaluation note{runNotes.length > 1 ? "s" : ""} ({runNotes.length})</span>}>
            <div className="mt-4 space-y-4">
              {runNotes.map((n) => (
                <div key={n.case_id} className="text-sm">
                  <p className="font-medium">{n.classification} <span className="font-mono text-xs font-normal text-faint">· {n.case_id}</span></p>
                  <p className="mt-1 leading-relaxed text-muted">{n.note}</p>
                </div>
              ))}
              <p className="text-xs text-faint">Notes explain results. They never change a verdict or the score.</p>
            </div>
          </Disclosure>
        </div>
      )}
    </section>
  );
}

function Row({ k, v, ok, mono }: { k: string; v: string; ok?: boolean; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-line py-1.5">
      <dt className="text-faint">{k}</dt>
      <dd className={`flex items-center gap-1 ${mono ? "font-mono text-xs" : ""} ${ok === true ? "text-ok" : ok === false ? "text-bad" : "text-fg"}`}>
        {ok !== undefined && <Icon name={ok ? "check" : "x"} className="h-3 w-3" />}{v}
      </dd>
    </div>
  );
}
