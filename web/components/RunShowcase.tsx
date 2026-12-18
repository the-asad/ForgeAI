"use client";

import { finalCard, type RunDetail, type RunSummary } from "../lib/api";
import { pct, runDate, runTitle } from "../lib/format";
import { Badge, CountUp, Empty, Icon, Reveal, Ring, scoreTone } from "./ui";

export function RunShowcase({
  runs, details, selected, onSelect, apiDown,
}: { runs: RunSummary[] | null; details: Record<string, RunDetail>; selected: string | null; onSelect: (id: string) => void; apiDown: boolean }) {
  return (
    <section id="runs" className="sky texture relative overflow-clip" aria-labelledby="runs-title">
      <div className="orb -left-40 top-10 h-96 w-96 bg-[#4a55e0]/10" aria-hidden="true" />
      <div className="relative mx-auto max-w-7xl px-5 py-28 sm:px-8 lg:py-36">
        <div className="mb-14 max-w-3xl">
          <div className="eyebrow mb-4">05 · Results</div>
          <h2 id="runs-title" className="display text-balance text-4xl sm:text-5xl lg:text-6xl">Agents ForgeAI has already built.</h2>
          <p className="mt-5 text-lg text-muted">Real runs. Real model calls. Real failures preserved. Every number below is read from the run&apos;s stored artifacts.</p>
        </div>
        {apiDown ? (
          <Empty>The ForgeAI API is not reachable. Start it with <code className="font-mono">uvicorn forgeai.api:app --port 8000</code>.</Empty>
        ) : runs === null ? (
          <div className="space-y-5">{[0, 1].map((i) => <div key={i} className="h-56 animate-pulse rounded-[2rem] bg-white/60" />)}</div>
        ) : runs.length === 0 ? (
          <Empty>No runs yet. Build your first agent above.</Empty>
        ) : (
          <div className="space-y-5">
            {runs.map((r, i) => {
              const d = details[r.run_id];
              const card = d ? finalCard(d) : null;
              const tools = d?.tool_decisions?.filter((t) => t.selected).length;
              const isSel = selected === r.run_id;
              const status = r.status ?? "unknown";
              return (
                <Reveal key={r.run_id} delay={i * 120}>
                  <button type="button" onClick={() => onSelect(r.run_id)} aria-pressed={isSel}
                    className={`group relative grid w-full gap-8 overflow-hidden rounded-[2rem] border bg-white/80 p-7 backdrop-blur text-left transition-all duration-300 hover:-translate-y-1 hover:border-accent/50 hover:shadow-[0_30px_80px_-40px_rgb(91_102_239/0.6)] sm:p-10 lg:grid-cols-[auto_1fr_auto] lg:items-center ${isSel ? "border-accent/50 shadow-[0_30px_70px_-40px_rgb(74_85_224/0.55)]" : "border-white shadow-[0_18px_40px_-30px_rgb(17_23_19/0.25)]"}`}>
                    <div className="relative h-32 w-32 shrink-0">
                      <Ring value={r.final_pass_rate ?? 0} size={128} stroke={8} tone={scoreTone(r.final_pass_rate)} />
                      <span className="absolute inset-0 flex flex-col items-center justify-center">
                        <span className="display text-4xl">{r.final_pass_rate != null ? <CountUp value={r.final_pass_rate * 100} suffix="%" /> : "n/a"}</span>
                        <span className="text-[10px] uppercase tracking-[0.18em] text-faint">quality</span>
                      </span>
                    </div>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="display text-3xl sm:text-4xl">{runTitle(r.run_id)} Agent</h3>
                        <Badge tone={status === "completed" ? "ok" : status === "running" ? "accent" : "warn"} icon={status === "completed" ? "check" : "warn"}>{status[0].toUpperCase() + status.slice(1)}</Badge>
                        {isSel && <Badge tone="accent">Open below</Badge>}
                      </div>
                      <p className="mt-2 max-w-2xl text-base leading-relaxed text-muted">{d?.requirements?.purpose ?? ""}</p>
                      <dl className="mt-6 flex flex-wrap gap-x-10 gap-y-4">
                        <Stat k="Tests passed" v={card ? `${card.passed} / ${card.total}` : "n/a"} />
                        <Stat k="Retrieval hit" v={pct(card?.retrieval_hit_rate)} />
                        <Stat k="Tools selected" v={tools === undefined ? "n/a" : String(tools)} />
                        <Stat k="Remaining issues" v={d ? String(d.remaining_failures.length) : "n/a"} />
                      </dl>
                      <p className="mt-5 font-mono text-[11px] text-faint">{runDate(r.run_id)} · {r.run_id}</p>
                    </div>
                    <span className="inline-flex items-center gap-2 self-end rounded-full bg-fg px-5 py-2.5 text-sm font-medium text-bg transition group-hover:gap-3 lg:self-center">
                      Explore this run <Icon name="arrow" className="h-4 w-4" />
                    </span>
                  </button>
                </Reveal>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

function Stat({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wider text-faint">{k}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{v}</dd>
    </div>
  );
}
