import { finalCard, type RunBundle } from "../lib/api";
import { fmtSeconds, pct, runDate, runTitle } from "../lib/format";
import { Badge, CountUp, Ring, Tip, scoreTone } from "./ui";

export function Overview({ b }: { b: RunBundle }) {
  const d = b.detail;
  const m = d.manifest;
  const card = finalCard(d);
  const tools = d.tool_decisions?.filter((t) => t.selected) ?? [];
  const usage = m.llm_usage;
  const docs = b.inventory?.documents.filter((x) => x.status === "ok").length;
  return (
    <div id="overview" className="scroll-mt-32">
      <div className="eyebrow mb-5">Inside this agent</div>
      <div className="grid items-end gap-10 lg:grid-cols-[1fr_auto]">
        <div>
          <h2 className="display text-balance text-5xl sm:text-6xl lg:text-7xl">{runTitle(d.run_id)} Agent</h2>
          {d.requirements?.purpose && <p className="mt-6 max-w-2xl text-xl leading-relaxed text-muted">{d.requirements.purpose}</p>}
          <div className="mt-6 flex flex-wrap items-center gap-2">
            <Badge tone={m.status === "completed" ? "ok" : "warn"} icon={m.status === "completed" ? "check" : "warn"}>{m.status[0].toUpperCase() + m.status.slice(1)}</Badge>
            {m.final_agent_version !== undefined && <Badge tone="accent" icon="layers">Selected version <span className="font-mono">v{m.final_agent_version}</span></Badge>}
            {docs !== undefined && <Badge icon="doc">Built from {docs} document{docs === 1 ? "" : "s"}</Badge>}
            <Badge icon="lock">Frozen tests <span className="font-mono">{m.eval_suite_sha256?.slice(0, 8)}</span></Badge>
          </div>
          <p className="mt-4 text-sm text-faint">
            {runDate(d.run_id)} · {fmtSeconds(m.elapsed_s)} end to end{usage ? ` · ${usage.calls} real model calls` : ""}
          </p>
        </div>
        {card && (
          <div className="relative mx-auto h-48 w-48 lg:mx-0">
            <Ring value={card.pass_rate} size={192} stroke={10} tone={scoreTone(card.pass_rate)} />
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className="display text-6xl"><CountUp value={card.pass_rate * 100} suffix="%" /></span>
              <span className="mt-1 text-xs uppercase tracking-[0.18em] text-faint">tested quality</span>
            </div>
          </div>
        )}
      </div>

      {card && (
        <dl className="mt-14 grid grid-cols-2 overflow-hidden rounded-3xl border border-line bg-surface sm:grid-cols-3 lg:grid-cols-5">
          <Metric v={<><CountUp value={card.passed} /> / {card.total}</>} k="Tests passed" tip="Generated tests the selected version passed. Errors count as not passed." />
          <Metric v={pct(card.retrieval_hit_rate)} k="Retrieval hit" tip="How often ForgeAI found the expected supporting source for an answerable test." />
          <Metric v={String(card.hallucinations)} k="Hallucinations" tip="Answers with claims the documents do not support, or answers to questions it had to refuse. Diagnosed under 'What still isn't perfect'." bad={card.hallucinations > 0} />
          <Metric v={pct(card.refusal_recall)} k="Refusal recall" tip={`Share of out-of-scope tests it correctly refused. Wrong refusals of answerable questions: ${card.wrong_refusals}.`} />
          <Metric v={String(tools.length)} k="Tools selected" tip={tools.length ? `Attached: ${tools.map((t) => t.tool).join(", ")}` : "No requirement justified a tool, so none were attached."} />
        </dl>
      )}
      {m.stop_reason && <p className="mt-4 text-sm text-faint">Optimization stopped: {m.stop_reason}.</p>}
    </div>
  );
}

function Metric({ v, k, tip, bad }: { v: React.ReactNode; k: string; tip: string; bad?: boolean }) {
  return (
    <div className="flex flex-col-reverse border-b border-r border-line p-6 sm:p-7">
      <dt className="mt-2 flex items-center gap-1.5 text-sm text-muted">{k} <Tip text={tip} label={`About ${k}`} /></dt>
      <dd className={`display text-4xl ${bad ? "text-bad" : "text-fg"}`}>{v}</dd>
    </div>
  );
}
