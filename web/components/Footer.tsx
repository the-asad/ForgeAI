import { Logo } from "./ui";

const LINKS = [["#build", "Build"], ["#runs", "Results"], ["#evaluation", "Evaluation"], ["#agent", "Chat"], ["#evidence", "Evidence"]];

export function Footer() {
  return (
    <footer className="footer-light">
      <div className="mx-auto grid max-w-7xl gap-10 px-5 py-16 sm:px-8 md:grid-cols-[1.4fr_1fr]">
        <div>
          <div className="flex items-center gap-2.5"><Logo className="h-8 w-8" /><span className="text-lg font-semibold">ForgeAI</span></div>
          <p className="mt-1 text-sm text-faint">Autonomous Agent Factory</p>
          <p className="display mt-8 max-w-md text-3xl">A brief + documents → a tested agent + evidence.</p>
        </div>
        <div className="flex flex-col justify-between gap-8">
          <nav aria-label="Footer">
            <ul className="flex flex-wrap gap-x-6 gap-y-3">
              {LINKS.map(([h, l]) => <li key={h}><a href={h} className="text-muted transition hover:text-fg">{l}</a></li>)}
            </ul>
          </nav>
          <p className="font-mono text-xs text-faint">Next.js · FastAPI · Python · Gemini · Groq</p>
        </div>
      </div>
      <div className="border-t border-line">
        <p className="mx-auto max-w-7xl px-5 py-5 text-xs text-faint sm:px-8">Every run-specific number on this page is read from stored run artifacts through the ForgeAI API.</p>
      </div>
    </footer>
  );
}
