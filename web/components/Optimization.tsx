import type { Action, Scorecard } from "../lib/api";
import { FAILURE_LABEL, FIELD_LABEL, pct } from "../lib/format";
import { Badge, Disclosure, Empty, Icon, Reveal, SectionHeader } from "./ui";

function story(a: Action) {
  const fixed = a.fixed.length ? `Fixed ${a.fixed.join(", ")}` : "Fixed nothing";
  const broke = a.regressed.length ? `but broke ${a.regressed.join(", ")}` : "";
  return `${fixed}${broke ? ", " + broke : ""}.`;
}
function summary(tried: number, reverted: number) {
  if (!tried) return "No targeted change was needed or possible, so the first version stands.";
  const fixes = `${tried} targeted fix${tried === 1 ? "" : "es"}`;
  const outcome = reverted === 0 ? "kept the ones that helped" : reverted === tried ? (tried === 1 ? "reverted it because it did not make the agent better" : "reverted all of them because none made the agent better") : `reverted ${reverted} that did not help`;
  return `It tried ${fixes}, re-ran every locked test after each one, and ${outcome}.`;
}
function decisionText(a: Action) {
  if (a.decision === "kept") return "Kept: overall quality improved.";
  if (a.score_after < a.score_before) return "Reverted: overall quality went down.";
  return "Reverted: it did not improve overall quality.";
}

export function Optimization({ cards, actions, finalVersion, stopReason }: { cards: Scorecard[]; actions: Action[]; finalVersion?: number; stopReason?: string }) {
  if (!cards.length) return <Empty>No evaluations yet.</Empty>;
  const byIter = Object.fromEntries(actions.map((a) => [a.iteration, a]));
  let best = cards[0].agent_version;
  const nodes = cards.map((c) => {
    const a = byIter[c.iteration] as Action | undefined;
    const parent = a ? best : null;
    if (!a || a.decision === "kept") best = c.agent_version;
    return { c, a, parent };
  });
  const tried = nodes.filter((n) => n.a).length;
  const reverted = nodes.filter((n) => n.a?.decision === "reverted").length;
  return (
    <section id="optimization" className="scroll-mt-32" aria-labelledby="opt-title">
      <SectionHeader id="opt-title" eyebrow="07 · What it tried to improve" size="xl"
        title="ForgeAI tried to improve itself, and rejected worse versions."
        subtitle={summary(tried, reverted)}
        tech="Critic → optimizer · max 3 iterations" />

      <div className="grid gap-10 lg:grid-cols-[1fr_22rem]">
        <ol className="relative space-y-4">
          {nodes.map(({ c, a, parent }, i) => {
            const selected = c.agent_version === finalVersion;
            const delta = a ? a.score_after - a.score_before : 0;
            return (
              <Reveal as="li" key={c.iteration} delay={i * 150} className="relative pl-20 sm:pl-24">
                {i < nodes.length - 1 && <span aria-hidden="true" className="absolute left-[1.9rem] top-16 h-[calc(100%-2rem)] w-0.5 bg-gradient-to-b from-fg/20 to-fg/5 sm:left-[2.4rem]" />}
                <span className={`absolute left-0 top-2 flex h-16 w-16 items-center justify-center rounded-2xl font-mono text-lg font-semibold sm:h-20 sm:w-20 sm:text-xl ${
                  selected ? "bg-accent text-white shadow-[0_14px_30px_-14px_rgb(74_85_224/0.7)]" : a?.decision === "reverted" ? "border-2 border-dashed border-fg/20 text-faint" : "bg-accent text-white"}`}>
                  v{c.agent_version}
                </span>
                <div className={`rounded-[1.75rem] border p-6 sm:p-7 ${selected ? "border-fg/20 bg-surface shadow-[0_24px_50px_-34px_rgb(17_23_19/0.5)]" : "border-line bg-surface/60"}`}>
                  <div className="flex flex-wrap items-center gap-3">
                    <span className={`display text-4xl ${a?.decision === "reverted" ? "text-muted" : ""}`}>{pct(c.pass_rate)}</span>
                    {!a && <Badge tone="accent">Baseline</Badge>}
                    {selected && <span className="inline-flex items-center gap-1 rounded-full bg-accent px-3 py-1 text-xs font-semibold text-white"><Icon name="check" className="h-3 w-3" />Selected</span>}
                    {a && a.decision === "reverted" && <span className="inline-flex items-center gap-1 rounded-full bg-tint px-3 py-1 text-xs font-semibold text-muted"><Icon name="revert" className="h-3 w-3" />Reverted</span>}
                    {a && a.decision === "kept" && <Badge tone="ok" icon="check">Kept</Badge>}
                    <span className="text-sm text-faint">{c.passed}/{c.total} tests</span>
                  </div>
                  {a ? (
                    <>
                      <p className="mt-3 text-lg font-semibold tracking-tight">{FIELD_LABEL(a.target_field)}</p>
                      <p className="mt-1 text-base text-muted">{story(a)} {decisionText(a)}</p>
                      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
                        <span className="rounded-full bg-tint px-3 py-1 tabular-nums">{pct(a.score_before)}</span>
                        <Icon name="arrow" className="h-4 w-4 text-faint" />
                        <span className={`rounded-full px-3 py-1 tabular-nums ${delta < 0 ? "bg-bad/10 text-bad" : delta > 0 ? "bg-ok/10 text-ok" : "bg-tint"}`}>{pct(a.score_after)}</span>
                        <span className="text-faint">targeting {(FAILURE_LABEL[a.category] ?? a.category).toLowerCase()}{parent !== null && <>, branched from <span className="font-mono">v{parent}</span></>}</span>
                      </div>
                      <Disclosure className="mt-4 border-t border-line pt-4" summary={<span className="text-sm font-medium text-accent">View exact optimization change</span>}>
                        <div className="mt-4 space-y-3 text-sm">
                          <p className="text-muted"><span className="font-medium text-fg">Why: </span>{a.rationale}</p>
                          <p className="font-mono text-[11px] text-faint">field {a.target_field} · leakage guard {a.leakage_check} · fixed [{a.fixed.join(", ")}] · regressed [{a.regressed.join(", ")}]</p>
                          <div className="grid gap-3 md:grid-cols-2">
                            <Diff label="Before" tone="bad" value={a.before} />
                            <Diff label="After" tone="ok" value={a.after} />
                          </div>
                        </div>
                      </Disclosure>
                    </>
                  ) : (
                    <p className="mt-2 text-base text-muted">The agent exactly as first generated, tested on the full locked suite.</p>
                  )}
                </div>
              </Reveal>
            );
          })}
        </ol>

        <aside className="lg:sticky lg:top-32 lg:self-start">
          <div className="accent-panel rounded-[2rem] p-8">
            <Icon name="shield" className="h-7 w-7 text-accent" />
            <p className="display mt-5 text-3xl">ForgeAI keeps the best version, not the newest version.</p>
            <p className="mt-4 text-muted">Every change is scored on the whole test suite. A change that fixes one test but breaks two is thrown away.</p>
            {stopReason && <p className="mt-6 border-t border-accent/15 pt-4 text-sm text-faint">Stopped: {stopReason}.</p>}
          </div>
        </aside>
      </div>
    </section>
  );
}

function Diff({ label, value, tone }: { label: string; value: unknown; tone: "ok" | "bad" }) {
  return (
    <div className={`rounded-2xl border p-4 ${tone === "ok" ? "border-ok/20 bg-ok/[0.04]" : "border-bad/20 bg-bad/[0.04]"}`}>
      <div className="eyebrow mb-1.5">{label}</div>
      <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted">{typeof value === "string" ? value : JSON.stringify(value)}</p>
    </div>
  );
}
