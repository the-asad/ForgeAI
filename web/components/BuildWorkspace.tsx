"use client";

import { useEffect, useRef, useState } from "react";
import { createRun, getRun, type RunDetail } from "../lib/api";
import { fmtBytes, pct } from "../lib/format";
import { Pipeline } from "./Pipeline";
import { Badge, Disclosure, Icon, Spinner } from "./ui";

const ACCEPT = [".pdf", ".docx", ".txt", ".md", ".csv", ".tsv", ".html", ".htm", ".json"];
const PLACEHOLDER =
  "Create an HR policy assistant for shore employees. It should answer questions about leave, travel and workplace policies using only the supplied documents, and refuse unsupported questions.";

export function BuildWorkspace({ onFinished, onOpenRun }: { onFinished: (runId: string) => void; onOpenRun: (runId: string) => void }) {
  const [brief, setBrief] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [drag, setDrag] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [runId, setRunId] = useState<string | null>(null);
  const [live, setLive] = useState<RunDetail | null>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!runId) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      const d = await getRun(runId);
      if (stop) return;
      if (d) setLive(d);
      const done = d && ["completed", "halted", "failed"].includes(d.manifest?.status);
      if (done) onFinished(runId);
      else timer = setTimeout(tick, 3000);
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [runId, onFinished]);

  function add(list: FileList | null) {
    if (!list) return;
    const next = [...files];
    for (const f of Array.from(list)) if (!next.some((x) => x.name === f.name && x.size === f.size)) next.push(f);
    setFiles(next);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!brief.trim()) return setErr("Describe the assistant you need in the brief.");
    if (!files.length) return setErr("Add at least one document for the agent to use.");
    setSubmitting(true);
    try {
      const id = await createRun(brief, files);
      setLive(null);
      setRunId(id);
    } catch (e2) {
      setErr(`Could not start the build: ${String(e2).slice(0, 300)}`);
    } finally {
      setSubmitting(false);
    }
  }

  const status = live?.manifest?.status;
  const running = !!runId && !["completed", "halted", "failed"].includes(status ?? "");

  return (
    <section id="build" className="band band-ivory" aria-labelledby="build-title">
      <div className="mx-auto max-w-7xl px-5 py-28 sm:px-8 lg:py-32">
        <div className="mb-12 max-w-3xl">
          <div className="eyebrow mb-4">04 · Try it</div>
          <h2 id="build-title" className="display text-balance text-4xl sm:text-5xl lg:text-6xl">Build your own agent in two steps.</h2>
          <p className="mt-5 text-lg leading-relaxed text-muted">Describe the assistant you need and provide the knowledge it should trust. ForgeAI takes it from there.</p>
        </div>

        {runId ? (
          <div className="card rounded-[2rem] p-6 sm:p-10">
            <div className="mb-8 flex flex-wrap items-center gap-4">
              <span className={`flex h-12 w-12 items-center justify-center rounded-2xl ${running ? "bg-accent-soft text-accent" : status === "completed" ? "bg-ok/10 text-ok" : "bg-warn/10 text-warn"}`}>
                {running ? <Spinner className="h-5 w-5" /> : <Icon name={status === "completed" ? "check" : "warn"} className="h-6 w-6" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="text-xl font-semibold tracking-tight">{running ? "Building and testing your agent…" : status === "completed" ? "Your agent is ready" : `Run ${status}`}</div>
                <div className="truncate font-mono text-xs text-faint">{runId}</div>
              </div>
              {status === "completed" && <Badge tone="ok" icon="check">Tested quality {pct(live?.manifest.final_pass_rate)}</Badge>}
            </div>
            <Pipeline manifest={live?.manifest} />
            {running && <p className="mt-5 text-sm text-faint">This takes several minutes on free-tier model limits. You can keep exploring; the run continues in the background.</p>}
            {(status === "halted" || status === "failed") && <p className="mt-5 text-sm text-warn">{live?.manifest.stop_reason ?? live?.manifest.error ?? "The run stopped."}</p>}
            <div className="mt-8 flex flex-wrap gap-3">
              {status && !running && (
                <button type="button" onClick={() => onOpenRun(runId)} className="group inline-flex items-center gap-2 rounded-full bg-fg px-5 py-2.5 text-sm font-medium text-bg transition hover:-translate-y-0.5">
                  See the results <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                </button>
              )}
              <button type="button" onClick={() => { setRunId(null); setLive(null); }} className="rounded-full border border-line-strong px-5 py-2.5 text-sm text-muted transition hover:text-fg">
                {running ? "Hide progress" : "Build another agent"}
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} noValidate>
            <div className="grid gap-5 lg:grid-cols-2">
              <div className="card flex flex-col rounded-[2rem] p-6 sm:p-8">
                <StepHead n="1" title="Tell ForgeAI what you need" />
                <label htmlFor="brief" className="mb-2 text-sm font-medium text-fg">Your brief</label>
                <textarea
                  id="brief"
                  value={brief}
                  onChange={(e) => setBrief(e.target.value)}
                  placeholder={PLACEHOLDER}
                  rows={7}
                  className="w-full flex-1 resize-y rounded-2xl border border-line bg-paper p-4 text-base leading-relaxed text-fg placeholder:text-faint/80 transition focus:border-accent/50 focus:bg-surface focus:outline-none"
                  aria-describedby="brief-help"
                />
                <p id="brief-help" className="mt-3 text-sm text-faint">One paragraph is enough. ForgeAI works out the detailed requirements.</p>
              </div>

              <div className="card flex flex-col rounded-[2rem] p-6 sm:p-8">
                <StepHead n="2" title="Give it the knowledge to trust" />
                <div
                  onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
                  onDragLeave={() => setDrag(false)}
                  onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
                  className={`flex flex-1 flex-col items-center justify-center rounded-2xl border-2 border-dashed px-4 py-10 text-center transition-all duration-200 ${
                    drag ? "scale-[1.01] border-accent bg-accent-soft" : "border-line-strong bg-paper"
                  }`}
                >
                  <span className={`mb-4 flex h-14 w-14 items-center justify-center rounded-2xl transition-colors ${drag ? "bg-accent text-white" : "bg-surface text-accent shadow-sm"}`}>
                    <Icon name="upload" className="h-6 w-6" />
                  </span>
                  <p className="text-base font-medium text-fg">{drag ? "Drop to add" : "Drag your documents here"}</p>
                  <button type="button" onClick={() => input.current?.click()} className="mt-3 rounded-full border border-line-strong bg-surface px-4 py-2 text-sm font-medium text-fg transition hover:-translate-y-px hover:shadow-sm">
                    or choose files
                  </button>
                  <input ref={input} id="files" type="file" multiple accept={ACCEPT.join(",")} className="sr-only" aria-label="Choose documents" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
                  <p className="mt-4 text-xs text-faint">PDF · Word · text · Markdown · CSV · HTML</p>
                </div>
                {files.length > 0 && (
                  <ul className="mt-4 flex flex-wrap gap-2" aria-label="Selected documents">
                    {files.map((f) => (
                      <li key={f.name + f.size} className="flex animate-rise items-center gap-2 rounded-xl border border-line bg-paper py-1.5 pl-2.5 pr-1.5 text-sm">
                        <span className="rounded-md bg-accent-soft px-1.5 py-0.5 font-mono text-[10px] uppercase text-accent">{f.name.split(".").pop()}</span>
                        <span className="max-w-[12rem] truncate text-fg">{f.name}</span>
                        <span className="text-xs text-faint">{fmtBytes(f.size)}</span>
                        <button type="button" onClick={() => setFiles(files.filter((x) => x !== f))} className="rounded-lg p-1 text-faint transition hover:bg-bad/10 hover:text-bad" aria-label={`Remove ${f.name}`}>
                          <Icon name="x" className="h-3.5 w-3.5" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <div className="accent-panel mt-5 rounded-[2rem] p-6 sm:flex sm:items-center sm:gap-6 sm:p-8">
              <div className="flex-1">
                <p className="text-lg font-semibold">Ready when you are.</p>
                <p className="mt-1 text-sm text-muted">ForgeAI handles requirements, grounding, evaluation and optimization automatically.</p>
                {err && <p role="alert" className="mt-2 text-sm font-medium text-bad">{err}</p>}
              </div>
              <button type="submit" disabled={submitting}
                className="group mt-5 inline-flex w-full items-center justify-center gap-2 rounded-full bg-[#5b66ef] px-7 py-4 text-base font-semibold text-white shadow-[0_16px_40px_-16px_rgb(91_102_239/0.9)] transition hover:-translate-y-0.5 hover:bg-[#4a55e0] disabled:opacity-60 sm:mt-0 sm:w-auto">
                {submitting && <Spinner />} Build &amp; test my agent <Icon name="arrow" className="h-4 w-4 transition-transform group-hover:translate-x-1" />
              </button>
            </div>
            <Disclosure className="mx-auto mt-6 max-w-3xl" summary={<span className="text-sm font-medium text-muted hover:text-fg">What happens after I click this?</span>}>
              <div className="mt-4 rounded-2xl border border-line bg-surface p-5 text-sm leading-relaxed text-muted">
                ForgeAI runs unattended. It turns your brief into structured requirements (any unresolved question is recorded as an explicit assumption), checks that your documents support each requested topic, builds the agent with only justified tools, generates and freezes a 20+ case test suite, evaluates the agent with fixed checks plus an independent judge, tries up to three targeted improvements, keeps the best version, and writes the report. Every step is saved as a file you can inspect.
                <p className="mt-3 font-mono text-[11px] uppercase tracking-wider text-faint">Intake · Groundability · AgentDefinition · Eval generator · Judge · Optimizer · Report</p>
              </div>
            </Disclosure>
          </form>
        )}
      </div>
    </section>
  );
}

function StepHead({ n, title }: { n: string; title: string }) {
  return (
    <div className="mb-6 flex items-center gap-4">
      <span className="display flex h-12 w-12 items-center justify-center rounded-2xl bg-fg text-2xl text-bg">{n}</span>
      <span className="text-xl font-semibold tracking-tight">{title}</span>
    </div>
  );
}
