import { Icon, Reveal } from "./ui";

const CARDS = [
  { icon: "doc", title: "Document-grounded tests", text: "Every expected answer is tied back to the source document. A generated test is kept only if its facts appear in the source." },
  { icon: "lock", title: "Frozen evaluation suite", text: "Optimization cannot rewrite its own test. The suite is fingerprinted and checked after every change." },
  { icon: "shield", title: "Independent judge", text: "Answers are graded by a different model family, and grading never falls back to the model that wrote the answer. Runs from before this rule disclose any exceptions." },
  { icon: "revert", title: "Regression protection", text: "A change that lowers quality is reverted. The final agent is the best version, not the latest." },
  { icon: "eye", title: "Honest reporting", text: "Remaining failures stay visible, with their diagnosis and every attempt to fix them." },
];

export function Trust({ onEvidence }: { onEvidence: () => void }) {
  return (
    <section id="evidence" className="band band-ivory texture scroll-mt-20" aria-labelledby="trust-title">
      <div className="relative mx-auto grid max-w-7xl gap-14 px-5 py-28 sm:px-8 lg:grid-cols-[1fr_1.1fr] lg:py-36">
        <div className="lg:sticky lg:top-32 lg:self-start">
          <div className="eyebrow mb-4">10 · Why trust the score</div>
          <h2 id="trust-title" className="display text-balance text-5xl sm:text-6xl">A score you can inspect, not just trust.</h2>
          <p className="mt-6 max-w-md text-lg leading-relaxed text-muted">Every number on this page is computed in code from files the run saved. None of them is written by a model. You can open every one.</p>
          <button type="button" onClick={onEvidence} className="group mt-8 inline-flex items-center gap-2 rounded-full bg-fg px-6 py-3.5 text-[15px] font-medium text-bg transition hover:-translate-y-0.5">
            Inspect raw evidence <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
          </button>
        </div>
        <ul className="grid gap-4 sm:grid-cols-2">
          {CARDS.map((c, i) => (
            <Reveal as="li" key={c.title} delay={i * 90} className={i === 0 ? "sm:col-span-2" : ""}>
              <div className={`card lift h-full rounded-[1.75rem] p-7 ${i === 0 ? "sm:flex sm:items-start sm:gap-6" : ""}`}>
                <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-accent-soft text-accent"><Icon name={c.icon} className="h-6 w-6" /></span>
                <div>
                  <h3 className={`text-lg font-semibold tracking-tight ${i === 0 ? "mt-4 sm:mt-0" : "mt-5"}`}>{c.title}</h3>
                  <p className="mt-2 leading-relaxed text-muted">{c.text}</p>
                </div>
              </div>
            </Reveal>
          ))}
        </ul>
      </div>
    </section>
  );
}
