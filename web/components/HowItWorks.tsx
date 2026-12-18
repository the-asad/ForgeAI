"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./ui";

const STEPS = [
  { n: "01", title: "Understand", icon: "brain", tech: "Intake · Requirements", text: "Reads your brief and works out who the agent serves, what it should answer and what it must refuse." },
  { n: "02", title: "Verify knowledge", icon: "shield", tech: "Groundability", text: "Checks whether your documents actually contain the information the agent is expected to answer, before anything is built." },
  { n: "03", title: "Build", icon: "cube", tech: "AgentDefinition · Tool selection", text: "Creates the instructions, the search settings and only the tools this agent actually needs." },
  { n: "04", title: "Test", icon: "beaker", tech: "Eval generator", text: "Writes 20+ test questions from your documents, checks each expected answer against its source, then locks the test." },
  { n: "05", title: "Diagnose", icon: "scope", tech: "Hybrid judge · Critic", text: "Grades every answer and sorts each failure: missing evidence, a weak instruction, an invented claim, or a wrong refusal." },
  { n: "06", title: "Improve", icon: "wrench", tech: "Optimizer", text: "Tries one targeted fix at a time and throws away any change that makes the agent worse." },
  { n: "07", title: "Report", icon: "report", tech: "Final report", text: "Shows what passed, what still fails and why, computed from stored evidence rather than written by a model." },
];

export function HowItWorks() {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLLIElement | null)[]>([]);

  useEffect(() => {
    const io = new IntersectionObserver(
      (es) => es.forEach((e) => { if (e.isIntersecting) setActive(Number((e.target as HTMLElement).dataset.i)); }),
      { rootMargin: "-45% 0px -45% 0px" },
    );
    refs.current.forEach((el) => el && io.observe(el));
    return () => io.disconnect();
  }, []);

  return (
    <section id="how" className="band band-cool texture" aria-labelledby="how-title">
      <div className="relative mx-auto grid max-w-7xl gap-12 px-5 py-28 sm:px-8 lg:grid-cols-[0.9fr_1.1fr] lg:gap-20 lg:py-36">
        <div className="lg:sticky lg:top-32 lg:self-start">
          <div className="eyebrow mb-4">03 · How it builds an agent</div>
          <h2 id="how-title" className="display text-balance text-4xl sm:text-5xl lg:text-6xl">One brief in. A tested agent out.</h2>
          <p className="mt-6 max-w-md text-lg leading-relaxed text-muted">
            Seven steps run automatically, and every one leaves evidence behind. You can see exactly why the finished agent behaves the way it does.
          </p>
          {/* miniature pipeline that follows the scroll */}
          <ol className="mt-10 hidden gap-1.5 lg:flex" aria-hidden="true">
            {STEPS.map((s, i) => (
              <li key={s.n} className="flex-1">
                <div className={`h-1.5 rounded-full transition-colors duration-500 ${i <= active ? "bg-accent" : "bg-fg/10"}`} />
                <div className={`mt-2 text-[11px] transition-colors duration-300 ${i === active ? "font-medium text-fg" : "text-faint"}`}>{s.title.split(" ")[0]}</div>
              </li>
            ))}
          </ol>
          <div className="mt-8 hidden items-center gap-3 rounded-2xl border border-line bg-surface/60 p-4 text-sm text-muted lg:flex">
            <Icon name="check" className="h-5 w-5 shrink-0 text-ok" />
            You get a working, document-grounded agent plus the evidence of how good it is.
          </div>
        </div>

        <ol className="space-y-5">
          {STEPS.map((s, i) => (
            <li key={s.n} data-i={i} ref={(el) => { refs.current[i] = el; }}
              className={`step-card card rounded-3xl p-7 sm:p-9 ${i === active ? "is-active" : ""}`}>
              <div className="flex items-start gap-6">
                <span className="display text-5xl text-fg/15 sm:text-6xl" aria-hidden="true">{s.n}</span>
                <div className="min-w-0 pt-1">
                  <div className="flex items-center gap-2.5">
                    <span className={`flex h-9 w-9 items-center justify-center rounded-xl transition-colors duration-300 ${i === active ? "bg-accent text-white" : "bg-tint text-muted"}`}>
                      <Icon name={s.icon} className="h-[18px] w-[18px]" />
                    </span>
                    <h3 className="text-xl font-semibold tracking-tight sm:text-2xl"><span className="sr-only">Step {s.n}: </span>{s.title}</h3>
                  </div>
                  <p className="mt-3 text-[15.5px] leading-relaxed text-muted sm:text-base">{s.text}</p>
                  <p className="mt-4 font-mono text-[11px] uppercase tracking-wider text-faint">{s.tech}</p>
                </div>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
