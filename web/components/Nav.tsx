"use client";

import { useEffect, useRef, useState } from "react";
import { Dot, Icon, Logo } from "./ui";

export type SystemInfo = { healthy: boolean | null; primary?: string; primaryModel?: string; judge?: string; judgeModel?: string; source?: string };

const LINKS = [
  { href: "#build", label: "Build" },
  { href: "#how", label: "How it works" },
  { href: "#runs", label: "Results" },
  { href: "#agent", label: "Chat" },
  { href: "#evidence", label: "Evidence" },
];

const cap = (s?: string) => (s ? s[0].toUpperCase() + s.slice(1) : "");

export function Nav({ sys, onEvidence }: { sys: SystemInfo; onEvidence: () => void }) {
  const [compact, setCompact] = useState(false);
  const [open, setOpen] = useState(false);
  const [sysOpen, setSysOpen] = useState(false);
  const [current, setCurrent] = useState<string>("");
  const pop = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onScroll = () => setCompact(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // highlight the chapter currently in view
  useEffect(() => {
    const ids = LINKS.map((l) => l.href.slice(1));
    const io = new IntersectionObserver((es) => {
      const v = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
      if (v) setCurrent(v.target.id);
    }, { rootMargin: "-40% 0px -55% 0px" });
    const t = setTimeout(() => ids.forEach((id) => { const el = document.getElementById(id); if (el) io.observe(el); }), 800);
    return () => { clearTimeout(t); io.disconnect(); };
  }, []);

  useEffect(() => {
    if (!sysOpen) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !pop.current?.contains(e.target as Node)) setSysOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [sysOpen]);

  const apiTone = sys.healthy === null ? "neutral" : sys.healthy ? "ok" : "bad";

  return (
    <header className={`fixed inset-x-0 z-40 flex justify-center px-3 transition-all duration-300 ${compact ? "top-2" : "top-4"}`}>
      <div className={`glass flex w-full max-w-5xl items-center gap-2 rounded-full transition-all duration-300 ${compact ? "py-1.5 pl-3 pr-1.5" : "py-2 pl-4 pr-2"}`}>
        <a href="#top" className="flex items-center gap-2" aria-label="ForgeAI, back to top">
          <Logo className={`transition-all ${compact ? "h-6 w-6" : "h-7 w-7"}`} />
          <span className="text-[15px] font-semibold tracking-tight">ForgeAI</span>
        </a>

        <nav aria-label="Sections" className="mx-auto hidden md:block">
          <ul className="flex items-center gap-0.5">
            {LINKS.map((l) => {
              const id = l.href.slice(1);
              return (
                <li key={l.href}>
                  <a href={l.href} aria-current={current === id ? "location" : undefined}
                    className={`rounded-full px-3 py-1.5 text-[13.5px] transition-colors duration-200 ${current === id ? "bg-fg/[0.07] text-fg" : "text-muted hover:text-fg"}`}>
                    {l.label}
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>

        <div ref={pop} className="relative ml-auto md:ml-0">
          <button type="button" onClick={() => setSysOpen((o) => !o)} aria-expanded={sysOpen} aria-haspopup="dialog"
            className="flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-[12.5px] text-muted transition-colors hover:bg-fg/[0.05] hover:text-fg">
            <Dot tone={apiTone} /> System
          </button>
          {sysOpen && (
            <div role="dialog" aria-label="System status" className="glass-strong absolute right-0 top-[calc(100%+10px)] w-[22rem] max-w-[calc(100vw-1.5rem)] animate-rise rounded-2xl p-4 text-sm">
              <div className="eyebrow mb-3">System</div>
              <ul className="space-y-2.5">
                <li className="flex items-center justify-between gap-3"><span className="text-muted">ForgeAI API</span>
                  <span className="flex items-center gap-1.5 font-medium"><Dot tone={apiTone} />{sys.healthy === null ? "Checking" : sys.healthy ? "Healthy" : "Offline"}</span></li>
                {sys.primary && <li className="flex items-start justify-between gap-3"><span className="text-muted">Builds &amp; runs agents</span>
                  <span className="text-right"><span className="block font-medium">{cap(sys.primary)} · Primary</span><span className="font-mono text-[11px] text-faint">{sys.primaryModel}</span></span></li>}
                {sys.judge && <li className="flex items-start justify-between gap-3"><span className="text-muted">Grades answers</span>
                  <span className="text-right"><span className="block font-medium">{cap(sys.judge)} · Independent judge</span><span className="font-mono text-[11px] text-faint">{sys.judgeModel}</span></span></li>}
              </ul>
              <p className="mt-3 border-t border-line pt-3 text-xs leading-relaxed text-faint">
                The judge never falls back to the model family that wrote the answer. {sys.source} No keys or secrets are shown here.
              </p>
              <button type="button" onClick={() => { setSysOpen(false); onEvidence(); }} className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent">
                Technical details <Icon name="arrow" className="h-3.5 w-3.5" />
              </button>
            </div>
          )}
        </div>
        <a href="#build" className="group hidden items-center gap-1.5 rounded-full bg-fg px-4 py-2 text-[13px] font-medium text-bg transition hover:-translate-y-px hover:shadow-lg sm:inline-flex">
          Build Agent <Icon name="arrow" className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
        </a>
        <button type="button" className="rounded-full p-2 text-muted md:hidden" aria-label="Open navigation" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          <Icon name={open ? "x" : "menu"} className="h-5 w-5" />
        </button>
      </div>
      {open && (
        <nav aria-label="Sections" className="glass-strong absolute inset-x-3 top-[calc(100%+8px)] rounded-2xl p-2 md:hidden">
          {LINKS.map((l) => (
            <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="block rounded-xl px-3 py-2.5 text-sm text-muted hover:bg-fg/[0.05] hover:text-fg">{l.label}</a>
          ))}
        </nav>
      )}
    </header>
  );
}
