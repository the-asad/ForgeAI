"use client";

import { useEffect, useState } from "react";
import { finalCard, type RunBundle } from "../lib/api";
import { runTitle } from "../lib/format";
import { Chat } from "./Chat";
import { EvalSuite } from "./EvalSuite";
import type { ArtifactKey } from "./Evidence";
import { Groundability } from "./Groundability";
import { Issues } from "./Issues";
import { Optimization } from "./Optimization";
import { Overview } from "./Overview";
import { Pipeline } from "./Pipeline";
import { ToolDecisions } from "./ToolDecisions";
import { Reveal, SectionHeader } from "./ui";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "pipeline", label: "Pipeline" },
  { id: "knowledge", label: "Knowledge" },
  { id: "tools", label: "Tools" },
  { id: "evaluation", label: "Tests" },
  { id: "optimization", label: "Improvements" },
  { id: "issues", label: "Issues" },
  { id: "agent", label: "Chat" },
];

const W = "mx-auto max-w-7xl px-5 sm:px-8";

/** The selected run, told as a case study in chapters with their own backgrounds. */
export function RunWorkspace({ b, onEvidence }: { b: RunBundle; onEvidence: (k?: ArtifactKey) => void }) {
  const d = b.detail;
  const card = finalCard(d);
  const [active, setActive] = useState("overview");

  useEffect(() => {
    const els = TABS.map((t) => document.getElementById(t.id)).filter(Boolean) as HTMLElement[];
    const io = new IntersectionObserver((entries) => {
      const vis = entries.filter((e) => e.isIntersecting).sort((a, b2) => a.boundingClientRect.top - b2.boundingClientRect.top);
      if (vis[0]) setActive(vis[0].target.id);
    }, { rootMargin: "-140px 0px -60% 0px" });
    els.forEach((e) => io.observe(e));
    return () => io.disconnect();
  }, [b]);

  return (
    <div id="workspace" aria-label={`${runTitle(d.run_id)} case study`}>
      {/* chapter sub-navigation: a small floating pill under the main nav */}
      <div className="pointer-events-none sticky top-[4.6rem] z-30 flex justify-center px-3">
        <nav aria-label="Run chapters" className="glass pointer-events-auto flex max-w-full items-center gap-0.5 overflow-x-auto rounded-full p-1">
          <span className="hidden shrink-0 px-3 text-xs font-medium text-faint lg:inline">{runTitle(d.run_id)}</span>
          {TABS.map((t) => (
            <a key={t.id} href={`#${t.id}`} aria-current={active === t.id ? "location" : undefined}
              className={`shrink-0 rounded-full px-3 py-1.5 text-[13px] transition-colors duration-200 ${active === t.id ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}>{t.label}</a>
          ))}
        </nav>
      </div>

      <section className="band band-neutral -mt-12 pb-24 pt-24 lg:pb-28" aria-label="Overview, pipeline, knowledge and tools">
        <div className={`${W} space-y-28`}>
          <Overview b={b} />
          <section id="pipeline" className="scroll-mt-32" aria-labelledby="pipe-title">
            <SectionHeader id="pipe-title" title="How this agent was built." subtitle="The recorded steps of this run. Select any step for a plain-language explanation." tech="Run manifest · stage log" />
            <Reveal><div className="card rounded-[2rem] p-6 sm:p-8"><Pipeline manifest={d.manifest} /></div></Reveal>
          </section>
          <Groundability g={d.groundability} />
          <ToolDecisions decisions={d.tool_decisions} />
        </div>
      </section>

      <section className="band band-paper py-28 lg:py-32" aria-label="Tests">
        <div className={W}><EvalSuite suite={b.suite} results={b.results} sha={d.manifest.eval_suite_sha256} onRaw={() => onEvidence("suite")} /></div>
      </section>

      <section className="band band-lilac texture py-28 lg:py-32" aria-label="Improvements">
        <div className={`${W} relative`}>
          <Optimization cards={d.scorecards.filter(Boolean)} actions={d.actions} finalVersion={d.manifest.final_agent_version} stopReason={d.manifest.stop_reason} />
        </div>
      </section>

      <section className="band band-ivory py-28 lg:py-32" aria-label="Remaining issues">
        <div className={W}><Issues failures={d.remaining_failures} results={b.results} actions={d.actions} notes={b.notes} /></div>
      </section>

      <Chat runId={d.run_id} title={`${runTitle(d.run_id)} Agent`} quality={card?.pass_rate} hasAgent={d.has_agent} suite={b.suite} />
    </div>
  );
}
