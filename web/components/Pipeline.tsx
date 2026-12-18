"use client";

import { useState } from "react";
import type { Manifest } from "../lib/api";
import { PIPELINE, fmtSeconds, stageStates, type StageState } from "../lib/format";
import { Icon, Spinner, useInView } from "./ui";

const STATE_LABEL: Record<StageState, string> = { pending: "Pending", active: "Running", completed: "Completed", warning: "Stopped", failed: "Failed", skipped: "Not needed" };
const SHORT: Record<string, string> = { inspecting: "Inspect", intake: "Intake", groundability: "Ground", generating: "Build", eval_generation: "Write tests", evaluating: "Test", optimizing: "Improve", reporting: "Report" };

function Node({ state, shown, delay }: { state: StageState; shown: boolean; delay: number }) {
  const base = "relative z-10 flex h-10 w-10 items-center justify-center rounded-full border-2 transition-all duration-300";
  const style = { transitionDelay: `${delay}ms`, opacity: shown ? 1 : 0, transform: shown ? "scale(1)" : "scale(.6)" };
  if (state === "completed") return <span style={style} className={`${base} border-accent bg-accent text-white`}><Icon name="check" className="h-4 w-4" /></span>;
  if (state === "active") return <span style={style} className={`${base} border-accent bg-surface text-accent shadow-[0_0_0_6px_rgb(74_85_224/0.12)]`}><Spinner className="h-4 w-4" /></span>;
  if (state === "warning") return <span style={style} className={`${base} border-warn bg-surface text-warn`}><Icon name="warn" className="h-4 w-4" /></span>;
  if (state === "failed") return <span style={style} className={`${base} border-bad bg-surface text-bad`}><Icon name="x" className="h-4 w-4" /></span>;
  return <span style={style} className={`${base} border-line-strong bg-surface text-faint`}><span className="h-1.5 w-1.5 rounded-full bg-current" /></span>;
}

/** Timeline drawn once from the run's recorded stage log. */
export function Pipeline({ manifest }: { manifest: Manifest | null | undefined }) {
  const states = stageStates(manifest);
  const [ref, seen] = useInView<HTMLDivElement>(0.3);
  const lastDone = states.reduce((a, s, i) => (s.state !== "pending" && s.state !== "skipped" ? i : a), -1);
  const progress = lastDone <= 0 ? 0 : lastDone / (PIPELINE.length - 1);
  const firstActive = states.findIndex((s) => s.state === "active" || s.state === "warning" || s.state === "failed");
  const [sel, setSel] = useState<number | null>(null);
  const shown = sel ?? (firstActive >= 0 ? firstActive : null);

  return (
    <div ref={ref}>
      <div className="relative overflow-x-auto pb-2">
        <div className="relative min-w-[40rem]">
          <div className="absolute left-[6.25%] right-[6.25%] top-5 h-0.5 rounded bg-line" aria-hidden="true" />
          <div className="absolute left-[6.25%] top-5 h-0.5 rounded bg-accent transition-[width] duration-[1400ms] ease-out" aria-hidden="true"
            style={{ width: seen ? `${progress * 87.5}%` : "0%" }} />
          <ol className="relative grid grid-cols-8" aria-label="Factory pipeline">
            {PIPELINE.map((p, i) => {
              const s = states[i];
              return (
                <li key={p.key} className="flex flex-col items-center text-center">
                  <button type="button" onClick={() => setSel(shown === i ? null : i)} aria-pressed={shown === i}
                    aria-label={`${p.label}: ${STATE_LABEL[s.state]}. Show explanation`} className="group flex flex-col items-center gap-2.5 rounded-xl px-1 pb-1">
                    <Node state={s.state} shown={seen} delay={i * 160} />
                    <span className={`text-sm font-medium transition-colors ${shown === i ? "text-accent" : s.state === "pending" || s.state === "skipped" ? "text-faint" : "text-fg group-hover:text-accent"}`}>{SHORT[p.key] ?? p.label}</span>
                    <span className="text-[11px] text-faint">{STATE_LABEL[s.state]}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      </div>
      <div className="glass mt-6 min-h-[5rem] rounded-2xl px-5 py-4" aria-live="polite">
        {shown === null ? (
          <p className="text-sm text-muted">Select any step to see, in plain language, what it does and what happened in this run.</p>
        ) : (
          <div key={shown} className="animate-rise">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="text-lg font-semibold">{PIPELINE[shown].label}</span>
              <span className="font-mono text-[11px] uppercase tracking-wider text-faint">{PIPELINE[shown].tech}</span>
              <span className="text-xs text-faint">{STATE_LABEL[states[shown].state]}{states[shown].t !== undefined ? ` · started at +${fmtSeconds(states[shown].t)}` : ""}</span>
            </div>
            <p className="mt-1.5 leading-relaxed text-muted">{PIPELINE[shown].help}</p>
            {states[shown].detail && <p className="mt-2 font-mono text-xs text-faint">Run log: {states[shown].detail}</p>}
          </div>
        )}
      </div>
    </div>
  );
}
