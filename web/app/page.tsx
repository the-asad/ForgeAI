"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { BuildWorkspace } from "../components/BuildWorkspace";
import { EvidenceDrawer, type ArtifactKey } from "../components/Evidence";
import { Hero } from "../components/Hero";
import { Footer } from "../components/Footer";
import { HowItWorks } from "../components/HowItWorks";
import { HowToUse } from "../components/HowToUse";
import { Nav, type SystemInfo } from "../components/Nav";
import { RunShowcase } from "../components/RunShowcase";
import { RunWorkspace } from "../components/RunWorkspace";
import { TechStack } from "../components/TechStack";
import { Trust } from "../components/Trust";
import { Spinner } from "../components/ui";
import { getArtifact, getRun, health, listRuns, loadBundle, type Manifest, type RunBundle, type RunDetail, type RunSummary } from "../lib/api";

export default function Home() {
  const [healthy, setHealthy] = useState<boolean | null>(null);
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [details, setDetails] = useState<Record<string, RunDetail>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [bundle, setBundle] = useState<RunBundle | null>(null);
  const [loadingRun, setLoadingRun] = useState(false);
  const [sysManifest, setSysManifest] = useState<Manifest | null>(null);
  const [drawer, setDrawer] = useState<{ open: boolean; tab?: ArtifactKey }>({ open: false });
  const [featured, setFeatured] = useState<RunBundle | null>(null); // the hero's real example run (stays fixed)

  const refreshRuns = useCallback(async () => {
    const ok = await health();
    setHealthy(ok);
    if (!ok) return;
    const list = (await listRuns()) ?? [];
    setRuns(list);
    const ds = await Promise.all(list.slice(0, 12).map((r) => getRun(r.run_id)));
    setDetails(Object.fromEntries(ds.filter(Boolean).map((d) => [d!.run_id, d!])));
    // provider badges: read from the newest completed run's manifest (non-secret settings only)
    const ref = list.find((r) => r.status === "completed") ?? list[0];
    if (ref) setSysManifest(await getArtifact<Manifest>(ref.run_id, "manifest.json"));
  }, []);

  useEffect(() => {
    refreshRuns();
  }, [refreshRuns]);

  const openRun = useCallback(async (id: string, scroll = true) => {
    setSelected(id);
    setLoadingRun(true);
    const b = await loadBundle(id);
    setBundle(b);
    setFeatured((f) => f ?? b);
    setLoadingRun(false);
    if (scroll) requestAnimationFrame(() => document.getElementById("workspace")?.scrollIntoView({ behavior: "smooth" }));
  }, []);

  // preselect the newest completed run (without scrolling) so the workspace is ready below the showcase
  useEffect(() => {
    if (!selected && runs?.length) {
      const first = runs.find((r) => r.status === "completed") ?? runs[0];
      openRun(first.run_id, false);
    }
  }, [runs, selected, openRun]);

  const onBuildFinished = useCallback(async () => {
    await refreshRuns();
  }, [refreshRuns]);

  const sys: SystemInfo = useMemo(() => {
    const man = bundle?.manifest ?? sysManifest;
    const s = man?.settings;
    const backend = man?.llm_backend ?? {};
    return {
      healthy,
      primary: s?.llm?.provider,
      primaryModel: s?.llm?.provider ? backend[s.llm.provider] : undefined,
      judge: s?.judge?.provider ?? undefined,
      judgeModel: s?.judge?.provider ? backend[s.judge.provider] : undefined,
      source: "Read from the run manifest.",
    };
  }, [healthy, bundle, sysManifest]);

  const iterations = useMemo(() => bundle?.detail.scorecards.filter(Boolean).map((c) => c.iteration) ?? [], [bundle]);

  return (
    <>
      <a href="#build" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-fg focus:px-4 focus:py-2 focus:text-bg">
        Skip to build
      </a>
      <Nav sys={sys} onEvidence={() => setDrawer({ open: true })} />
      <main>
        <Hero featured={featured} />
        <HowToUse />
        <HowItWorks />
        <BuildWorkspace onFinished={onBuildFinished} onOpenRun={(id) => openRun(id)} />
        <RunShowcase runs={runs} details={details} selected={selected} onSelect={(id) => openRun(id)} apiDown={healthy === false} />
        {loadingRun && !bundle && (
          <div className="band band-neutral flex items-center justify-center gap-2 py-24 text-sm text-faint"><Spinner /> Loading run…</div>
        )}
        {bundle && (
          <div className={loadingRun ? "opacity-60 transition-opacity" : "transition-opacity"}>
            <RunWorkspace key={bundle.detail.run_id} b={bundle} onEvidence={(tab) => setDrawer({ open: true, tab })} />
          </div>
        )}
        <Trust onEvidence={() => setDrawer({ open: true })} />
        <TechStack />
      </main>
      <Footer />
      <EvidenceDrawer runId={selected} open={drawer.open} initial={drawer.tab} onClose={() => setDrawer({ open: false })} iterations={iterations} />
    </>
  );
}
