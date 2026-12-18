import { Icon, Reveal } from "./ui";

const STEPS = [
  { n: "1", title: "Describe the assistant", text: "Tell ForgeAI who it should help and what it should answer.", icon: "chat" },
  { n: "2", title: "Upload the knowledge", text: "Add the policies, catalogues or documents it should trust.", icon: "upload" },
  { n: "3", title: "Review the evidence", text: "ForgeAI builds the agent, tests it and shows you the quality report before you use it.", icon: "eye" },
];

export function HowToUse() {
  return (
    <section className="band band-paper" aria-labelledby="use-title">
      <div className="mx-auto max-w-7xl px-5 py-24 sm:px-8 lg:py-28">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="eyebrow mb-4">02 · What it does for you</div>
            <h2 id="use-title" className="display text-4xl sm:text-5xl">Using ForgeAI takes three steps.</h2>
          </div>
          <a href="#build" className="group inline-flex items-center gap-2 rounded-full bg-accent px-6 py-3 text-[15px] font-medium text-white transition hover:-translate-y-0.5 hover:bg-accent-strong">
            Build an agent <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
          </a>
        </div>
        <ol className="mt-14 grid gap-5 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <Reveal as="li" key={s.n} delay={i * 120} className="relative">
              <div className="card lift h-full rounded-3xl p-8">
                <div className="flex items-center justify-between">
                  <span className="display text-6xl text-accent/90">{s.n}</span>
                  <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-tint text-fg"><Icon name={s.icon} className="h-5 w-5" /></span>
                </div>
                <h3 className="mt-8 text-xl font-semibold tracking-tight">{s.title}</h3>
                <p className="mt-2 leading-relaxed text-muted">{s.text}</p>
              </div>
            </Reveal>
          ))}
        </ol>
      </div>
    </section>
  );
}
