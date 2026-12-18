"use client";

import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from "react";

// ------------------------------------------------------------------ icons (inline, 1.6 stroke, currentColor)
const P: Record<string, ReactNode> = {
  spark: <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6" />,
  doc: <><path d="M7 3h7l5 5v13H7z" /><path d="M14 3v5h5M10 13h6M10 17h6" /></>,
  brain: <><path d="M9 4a3 3 0 0 0-3 3v.5A3 3 0 0 0 4 10.5 3 3 0 0 0 5 13a3 3 0 0 0 1 4.5A3 3 0 0 0 9 20h0V4z" /><path d="M15 4a3 3 0 0 1 3 3v.5a3 3 0 0 1 2 3 3 3 0 0 1-1 2.5 3 3 0 0 1-1 4.5A3 3 0 0 1 15 20V4z" /></>,
  shield: <><path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z" /><path d="M9 12l2 2 4-4" /></>,
  cube: <><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z" /><path d="M4 7.5l8 4.5 8-4.5M12 12v9" /></>,
  beaker: <><path d="M9 3h6M10 3v6L5 19a1.5 1.5 0 0 0 1.3 2h11.4A1.5 1.5 0 0 0 19 19l-5-10V3" /><path d="M7.5 14h9" /></>,
  scope: <><circle cx="11" cy="11" r="6" /><path d="M20 20l-4.5-4.5M11 8v6M8 11h6" /></>,
  wrench: <path d="M14.5 6.5a4 4 0 0 0-5.3 5L4 16.8V20h3.2l5.3-5.2a4 4 0 0 0 5-5.3l-2.4 2.4-2.6-.6-.6-2.6z" />,
  report: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 8h6M9 12h6M9 16h3" /></>,
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  down: <path d="M6 9l6 6 6-6" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  x: <path d="M6 6l12 12M18 6L6 18" />,
  warn: <><path d="M12 4l9 16H3z" /><path d="M12 10v4M12 17.5v.01" /></>,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8v.01" /></>,
  upload: <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" /></>,
  send: <path d="M4 12l16-8-6 16-2.5-6.5z" />,
  chat: <path d="M4 5h16v11H9l-5 4z" />,
  code: <path d="M9 7l-5 5 5 5M15 7l5 5-5 5" />,
  copy: <><rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" /></>,
  external: <><path d="M14 4h6v6M20 4l-9 9" /><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5" /></>,
  layers: <><path d="M12 3l9 5-9 5-9-5z" /><path d="M3 13l9 5 9-5" /></>,
  bolt: <path d="M13 3L5 14h6l-1 7 8-11h-6z" />,
  lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
  revert: <><path d="M9 14L4 9l5-5" /><path d="M4 9h11a5 5 0 0 1 0 10h-3" /></>,
  eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  table: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 10h18M9 10v9" /></>,
  calc: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M8 7h8M8 11h.01M12 11h.01M16 11h.01M8 15h.01M12 15h.01M16 15h.01M8 18h.01M12 18h4" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  cloud: <path d="M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 8.5 4.5 4.5 0 0 1 17 18z" />,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
};

export function Icon({ name, className = "h-4 w-4" }: { name: keyof typeof P | string; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      {P[name] ?? P.info}
    </svg>
  );
}

export function Logo({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="fg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7d86f0" />
          <stop offset="1" stopColor="#3b45cf" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="9" fill="var(--color-surface)" stroke="var(--color-line-strong)" />
      <path d="M10 22V10h12M10 16h8" stroke="url(#fg)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" fill="none" />
      <circle cx="22" cy="22" r="2.2" fill="#1d9a5e" />
    </svg>
  );
}

// ------------------------------------------------------------------ status semantics (always text + icon, never color alone)
export type Tone = "ok" | "warn" | "bad" | "info" | "accent" | "neutral";

const TONE: Record<Tone, string> = {
  ok: "text-ok bg-ok/10 border-ok/25",
  warn: "text-warn bg-warn/10 border-warn/25",
  bad: "text-bad bg-bad/10 border-bad/25",
  info: "text-info bg-info/10 border-info/25",
  accent: "text-accent bg-accent-soft border-accent/25",
  neutral: "text-muted bg-tint border-line",
};

export function Badge({ tone = "neutral", icon, children, className = "" }: { tone?: Tone; icon?: string; children: ReactNode; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4 ${TONE[tone]} ${className}`}>
      {icon && <Icon name={icon} className="h-3 w-3" />}
      {children}
    </span>
  );
}

export function Dot({ tone = "ok", pulse = false }: { tone?: Tone; pulse?: boolean }) {
  const c = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", info: "bg-info", accent: "bg-accent", neutral: "bg-faint" }[tone];
  return <span className={`inline-block h-1.5 w-1.5 shrink-0 rounded-full ${c} ${pulse ? "animate-pulse" : ""}`} aria-hidden="true" />;
}

export function Tip({ text, children, label = "More information", place }: { text: string; children?: ReactNode; label?: string; place?: "below-end" }) {
  const id = useId();
  return (
    <span className="tip" data-place={place}>
      {children ?? (
        <button type="button" aria-label={label} aria-describedby={id} className="inline-flex h-4 w-4 items-center justify-center rounded-full text-faint transition-colors hover:text-fg">
          <Icon name="info" className="h-3.5 w-3.5" />
        </button>
      )}
      <span id={id} role="tooltip" className="rounded-lg bg-[#111713] px-3 py-2 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-[#eef0ea] shadow-xl">
        {text}
      </span>
    </span>
  );
}

export function SectionHeader({ eyebrow, title, subtitle, right, id, tech, size = "lg" }: { eyebrow?: string; title: ReactNode; subtitle?: ReactNode; right?: ReactNode; id?: string; tech?: string; size?: "lg" | "xl" }) {
  return (
    <div className="mb-10 flex flex-wrap items-end justify-between gap-5">
      <div className="max-w-3xl">
        {eyebrow && <div className="eyebrow mb-3">{eyebrow}</div>}
        <h2 id={id} className={`display text-balance text-fg ${size === "xl" ? "text-4xl sm:text-5xl lg:text-6xl" : "text-3xl sm:text-4xl lg:text-[2.75rem]"}`}>{title}</h2>
        {subtitle && <p className="mt-4 max-w-2xl text-pretty text-base leading-relaxed text-muted sm:text-lg">{subtitle}</p>}
        {tech && <p className="mt-3 font-mono text-[11px] uppercase tracking-wider text-faint">{tech}</p>}
      </div>
      {right}
    </div>
  );
}

export function Panel({ children, className = "", as: As = "div", glass = false, ...rest }: { children: ReactNode; className?: string; as?: "div" | "section" | "article"; glass?: boolean; id?: string; "aria-labelledby"?: string }) {
  return (
    <As className={`${glass ? "glass" : "card"} rounded-3xl ${className}`} {...rest}>
      {children}
    </As>
  );
}

export function Disclosure({ summary, children, defaultOpen = false, className = "" }: { summary: ReactNode; children: ReactNode; defaultOpen?: boolean; className?: string }) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  return (
    <div className={className}>
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-3 text-left">
        <span className="min-w-0 flex-1">{summary}</span>
        <Icon name="down" className={`h-4 w-4 shrink-0 text-faint transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <div id={id} className="animate-rise">
          {children}
        </div>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-2xl border border-dashed border-line-strong px-4 py-8 text-center text-sm text-muted">{children}</p>;
}

export function Spinner({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`spinner ${className}`} aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.2" strokeWidth="2.5" fill="none" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="2.5" fill="none" strokeLinecap="round" />
    </svg>
  );
}

/** Progress ring for scores. Animates once from 0 to the stored value when it scrolls into view. */
export function Ring({ value, size = 56, stroke = 5, tone = "accent" }: { value: number; size?: number; stroke?: number; tone?: Tone }) {
  const [ref, seen] = useInView<SVGSVGElement>();
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const color = { ok: "var(--color-ok)", warn: "var(--color-warn)", bad: "var(--color-bad)", info: "var(--color-info)", accent: "var(--color-accent)", neutral: "var(--color-faint)" }[tone];
  const v = seen ? Math.max(0, Math.min(1, value)) : 0;
  return (
    <svg ref={ref} width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true" className="-rotate-90">
      <circle cx={size / 2} cy={size / 2} r={r} style={{ stroke: "var(--ring-track)" }} strokeWidth={stroke} fill="none" />
      <circle cx={size / 2} cy={size / 2} r={r} style={{ stroke: color, transition: "stroke-dashoffset 1.1s cubic-bezier(.2,.7,.2,1)" }} strokeWidth={stroke} fill="none" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={c * (1 - v)} />
    </svg>
  );
}

// ------------------------------------------------------------------ scroll helpers (IntersectionObserver, once)
const reduced = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export function useInView<T extends Element>(threshold = 0.2): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    if (reduced() || typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } }, { threshold, rootMargin: "0px 0px -8% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, [seen, threshold]);
  return [ref, seen];
}

/** Fades and rises its content once when it first enters the viewport. */
export function Reveal({ children, delay = 0, className = "", as: As = "div" }: { children: ReactNode; delay?: number; className?: string; as?: "div" | "li" | "section" }) {
  const [ref, seen] = useInView<HTMLElement>(0.12);
  const style: CSSProperties = { transitionDelay: `${delay}ms` };
  return (
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    <As ref={ref as any} style={style} className={`reveal ${seen ? "is-in" : ""} ${className}`}>
      {children}
    </As>
  );
}

/** Counts up once to a stored number when visible. Non-numeric values render as-is. */
export function CountUp({ value, decimals = 0, suffix = "" }: { value: number | null | undefined; decimals?: number; suffix?: string }) {
  const [ref, seen] = useInView<HTMLSpanElement>();
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!seen || value == null) return;
    if (reduced()) { setN(value); return; }
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / 900);
      setN(value * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [seen, value]);
  if (value == null) return <span>n/a</span>;
  return <span ref={ref} className="tabular-nums">{(seen ? n : 0).toFixed(decimals)}{suffix}</span>;
}

/** Full-width chapter with its own background. */
export function Band({ tone = "ivory", children, className = "", id, texture = false, label }: { tone?: "ivory" | "paper" | "cool" | "lilac" | "neutral" | "ink"; children: ReactNode; className?: string; id?: string; texture?: boolean; label?: string }) {
  const bg = tone === "ink" ? "ink" : `band-${tone}`;
  return (
    <section id={id} aria-label={label} className={`band ${bg} ${texture ? "texture" : ""} ${className}`}>
      {children}
    </section>
  );
}

export const scoreTone = (x: number | null | undefined): Tone => (x == null ? "neutral" : x >= 0.9 ? "ok" : x >= 0.75 ? "warn" : "bad");
