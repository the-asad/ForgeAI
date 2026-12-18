"use client";

import { useRef, useState } from "react";
import { finalCard, type RunBundle } from "../lib/api";
import { pct, runTitle } from "../lib/format";
import { Icon, Ring, scoreTone } from "./ui";

/** Editorial hero. The product card on the right is built from a real stored run, never placeholder numbers. */
export function Hero({ featured }: { featured: RunBundle | null }) {
  const box = useRef<HTMLDivElement>(null);
  const [tilt, setTilt] = useState({ x: 0, y: 0 });
  const onMove = (e: React.MouseEvent) => {
    const r = box.current?.getBoundingClientRect();
    if (!r) return;
    setTilt({ x: (e.clientX - r.left) / r.width - 0.5, y: (e.clientY - r.top) / r.height - 0.5 });
  };
  const par = (k: number) => ({ transform: `translate3d(${tilt.x * k}px, ${tilt.y * k}px, 0)`, transition: "transform .4s cubic-bezier(.2,.7,.2,1)" });

  const d = featured?.detail;
  const card = d ? finalCard(d) : null;
  const brief = d?.requirements?.brief ?? "";
  const docs = featured?.inventory?.documents.filter((x) => x.status === "ok") ?? [];

  return (
    <section id="top" className="band band-ivory texture relative overflow-clip" aria-labelledby="hero-title">
      <div className="orb -right-40 -top-40 h-[34rem] w-[34rem] bg-[#4a55e0]/12" aria-hidden="true" />
      <div className="orb -left-32 top-80 h-80 w-80 bg-[#d8c9a8]/30" aria-hidden="true" />
      <div className="relative mx-auto grid max-w-7xl items-center gap-14 px-5 pb-24 pt-36 sm:px-8 lg:grid-cols-[1.15fr_1fr] lg:pb-32 lg:pt-44">
        <div>
          <div className="eyebrow mb-6 flex items-center gap-2"><span className="h-1.5 w-1.5 rounded-full bg-accent" />Autonomous agent factory</div>
          <h1 id="hero-title" className="display text-[2.9rem] text-fg sm:text-6xl lg:text-[5.1rem]">
            Turn your documents into a <span className="text-accent">tested</span> AI&nbsp;agent.
          </h1>
          <p className="mt-7 max-w-xl text-lg leading-relaxed text-muted sm:text-xl">
            Describe the assistant you need. Add the documents it should trust. ForgeAI builds it, tests it, improves it and shows you exactly where it still fails.
          </p>
          <div className="mt-10 flex flex-wrap items-center gap-3">
            <a href="#build" className="group inline-flex items-center gap-2 rounded-full bg-fg px-6 py-3.5 text-[15px] font-medium text-bg shadow-[0_14px_30px_-14px_rgb(17_23_19/0.6)] transition hover:-translate-y-0.5">
              Build an agent <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </a>
            <a href="#runs" className="group inline-flex items-center gap-2 rounded-full border border-line-strong bg-surface/70 px-6 py-3.5 text-[15px] font-medium text-fg transition hover:-translate-y-0.5 hover:bg-surface">
              See real results <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
            </a>
          </div>
          <dl className="mt-14 grid max-w-lg grid-cols-3 gap-3 border-t border-line pt-6 text-[13px] sm:gap-6 sm:text-sm">
            <div><dt className="text-faint">You give</dt><dd className="mt-1 font-medium">A brief + documents</dd></div>
            <div><dt className="text-faint">It does</dt><dd className="mt-1 font-medium">Build, test, improve</dd></div>
            <div><dt className="text-faint">You get</dt><dd className="mt-1 font-medium">An agent + evidence</dd></div>
          </dl>
        </div>

        {/* product visualisation from a real run */}
        <div ref={box} onMouseMove={onMove} onMouseLeave={() => setTilt({ x: 0, y: 0 })} className="relative mx-auto flex w-full max-w-md flex-col gap-3 pb-6 sm:block sm:h-[32rem] sm:pb-0" aria-label="Example: how a real ForgeAI run turned a brief and documents into a tested agent" role="img">
          <div style={par(-10)} className="glass rounded-2xl p-4 sm:absolute sm:left-0 sm:top-0 sm:w-[78%]">
            <div className="eyebrow mb-2 flex items-center gap-1.5"><Icon name="chat" className="h-3.5 w-3.5" />Brief</div>
            <p className="line-clamp-3 text-[13.5px] leading-snug text-fg">{brief ? `“${brief}”` : "Loading a real run…"}</p>
          </div>
          <div style={par(-16)} className="glass rounded-2xl p-4 sm:absolute sm:right-0 sm:top-[6.5rem] sm:w-[56%]">
            <div className="eyebrow mb-2 flex items-center gap-1.5"><Icon name="doc" className="h-3.5 w-3.5" />Documents</div>
            <p className="text-2xl font-semibold tracking-tight">{docs.length || "–"} files</p>
            <ul className="mt-1.5 space-y-0.5">
              {docs.slice(0, 3).map((x) => <li key={x.rel_path} className="truncate font-mono text-[11px] text-faint">{x.rel_path}</li>)}
            </ul>
          </div>
          <div style={par(6)} className="flex sm:absolute sm:left-[10%] sm:top-[16.8rem] items-center gap-3 rounded-2xl bg-gradient-to-br from-[#5b66ef] to-[#4a55e0] px-4 py-3 text-white shadow-[0_24px_50px_-20px_rgb(74_85_224/0.7)]">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-white/20"><Icon name="spark" className="h-4 w-4" /></span>
            <span>
              <span className="block text-[13px] font-semibold">ForgeAI</span>
              <span className="block text-[11.5px] opacity-70">understand · ground · build · test · improve</span>
            </span>
          </div>
          <div style={par(14)} className="glass rounded-3xl p-5 sm:absolute sm:bottom-0 sm:right-0 sm:w-[84%]">
            <div className="flex items-center gap-4">
              <div className="relative">
                <Ring value={card?.pass_rate ?? 0} size={78} stroke={6} tone={scoreTone(card?.pass_rate)} />
                <span className="absolute inset-0 flex items-center justify-center text-lg font-semibold tabular-nums">{card ? pct(card.pass_rate) : "–"}</span>
              </div>
              <div className="min-w-0">
                <div className="eyebrow">Tested agent</div>
                <p className="mt-1 text-base font-semibold leading-snug">{d ? `${runTitle(d.run_id)} Agent` : "…"}</p>
                <p className="text-sm text-muted">{card ? `${card.passed}/${card.total} tests passed` : ""}</p>
              </div>
            </div>
          </div>
          {d && <p className="text-right text-[11px] text-faint sm:absolute sm:-bottom-8 sm:right-0">Real run · <span className="font-mono">{d.run_id}</span></p>}
        </div>
      </div>
    </section>
  );
}
