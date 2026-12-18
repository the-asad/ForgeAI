import { Icon, Reveal } from "./ui";

const STACK = [
  { area: "Frontend", icon: "layers", items: ["Next.js", "TypeScript", "Tailwind CSS"], note: "One page, no UI framework" },
  { area: "API", icon: "code", items: ["FastAPI"], note: "A thin adapter over the engine" },
  { area: "Engine", icon: "cube", items: ["Python", "Pydantic"], note: "Every stage has a typed contract" },
  { area: "Models", icon: "spark", items: ["Gemini", "Groq"], note: "Gemini builds and runs agents; Groq is the independent judge and the fallback" },
  { area: "Retrieval", icon: "scope", items: ["BM25"], note: "Lexical search, no vector database" },
  { area: "Tools", icon: "wrench", items: ["CSV Lookup", "Calculator", "Current Date", "Open-Meteo weather"], note: "Attached only when justified" },
  { area: "Testing", icon: "beaker", items: ["Pytest", "FakeLLM"], note: "Unit tests run without API calls" },
];

function Box({ children, dark = false, className = "" }: { children: React.ReactNode; dark?: boolean; className?: string }) {
  return <div className={`rounded-2xl border px-4 py-3 text-center text-sm font-medium ${dark ? "border-accent bg-accent text-white" : "border-line-strong bg-surface"} ${className}`}>{children}</div>;
}
const Down = () => <div className="mx-auto h-6 w-px bg-line-strong" aria-hidden="true" />;

export function TechStack() {
  return (
    <section id="stack" className="band band-cool texture" aria-labelledby="stack-title">
      <div className="relative mx-auto max-w-7xl px-5 py-28 sm:px-8 lg:py-32">
        <div className="max-w-3xl">
          <div className="eyebrow mb-4">Under the hood</div>
          <h2 id="stack-title" className="display text-balance text-4xl sm:text-5xl">Built with a deliberately simple stack.</h2>
          <p className="mt-5 text-lg leading-relaxed text-muted">No heavy agent frameworks or vector databases. Each part is small enough to read, test and explain, so the behaviour comes from ForgeAI&apos;s own logic, not hidden defaults.</p>
        </div>

        <div className="mt-14 grid gap-10 lg:grid-cols-[1.4fr_1fr]">
          <ul className="grid gap-3 sm:grid-cols-2">
            {STACK.map((s, i) => (
              <Reveal as="li" key={s.area} delay={i * 70}>
                <div className="card lift h-full rounded-[1.5rem] p-5">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-tint text-accent"><Icon name={s.icon} className="h-[18px] w-[18px]" /></span>
                    <span className="eyebrow">{s.area}</span>
                  </div>
                  <p className="mt-3 text-lg font-semibold tracking-tight">{s.items.join(" · ")}</p>
                  <p className="mt-1 text-sm text-muted">{s.note}</p>
                </div>
              </Reveal>
            ))}
          </ul>

          <Reveal>
            <figure className="glass rounded-[2rem] p-6 sm:p-8" aria-label="Architecture flow">
              <figcaption className="eyebrow mb-5 text-center">How a question flows</figcaption>
              <Box>Next.js interface</Box><Down />
              <Box>FastAPI</Box><Down />
              <Box dark>ForgeAI engine</Box><Down />
              <Box>Agent runtime</Box>
              <div className="relative mx-auto h-6 w-1/2" aria-hidden="true"><div className="absolute inset-x-0 top-0 h-3 border-x border-t border-line-strong" /></div>
              <div className="grid grid-cols-2 gap-3"><Box>Retrieval (BM25)</Box><Box>Tools</Box></div>
              <div className="relative mx-auto h-6 w-1/2" aria-hidden="true"><div className="absolute inset-x-0 bottom-0 h-3 border-x border-b border-line-strong" /></div>
              <Box>LLM client</Box>
              <div className="relative mx-auto h-6 w-1/2" aria-hidden="true"><div className="absolute inset-x-0 bottom-0 h-3 border-x border-t border-line-strong" /></div>
              <div className="grid grid-cols-2 gap-3"><Box>Gemini<span className="block text-xs font-normal text-faint">builds &amp; answers</span></Box><Box>Groq<span className="block text-xs font-normal text-faint">judge · fallback</span></Box></div>
            </figure>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
