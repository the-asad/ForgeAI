import type { ToolDecision } from "../lib/api";
import { TOOL_LABEL, humanize } from "../lib/format";
import { Empty, Icon, Reveal, SectionHeader } from "./ui";

const ICON: Record<string, string> = { csv_lookup: "table", calculator: "calc", current_date: "clock", weather: "cloud" };
// what each tool does, in plain words (generic: describes the tool, not any domain)
const DOES: Record<string, string> = {
  csv_lookup: "Look up exact rows in the supplied spreadsheets",
  calculator: "Calculate quantities, discounts and totals exactly",
  current_date: "Know today's date",
  weather: "Fetch live weather (Open-Meteo)",
};

export function ToolDecisions({ decisions }: { decisions: ToolDecision[] | null }) {
  return (
    <section id="tools" className="scroll-mt-32" aria-labelledby="tools-title">
      <SectionHeader id="tools-title" title="ForgeAI gives each agent only the tools it needs." subtitle="Every tool starts switched off. One is attached only when a requirement justifies it, and every decision is recorded with its reason." tech="Deny-by-default tool selection" />
      {!decisions ? <Empty>No tool-selection record for this run.</Empty> : (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {decisions.map((t, i) => (
            <Reveal as="li" key={t.tool} delay={i * 90}>
              <div className={`h-full rounded-[1.75rem] border p-6 transition-all duration-200 hover:-translate-y-1 ${t.selected ? "border-ok/30 bg-surface shadow-[0_18px_40px_-28px_rgb(29_122_75/0.6)]" : "border-dashed border-line-strong bg-transparent"}`}>
                <div className="flex items-center justify-between">
                  <span className={`flex h-11 w-11 items-center justify-center rounded-2xl ${t.selected ? "bg-ok/10 text-ok" : "bg-tint text-faint"}`}><Icon name={ICON[t.tool] ?? "wrench"} className="h-5 w-5" /></span>
                  <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${t.selected ? "bg-ok text-white" : "bg-tint text-muted"}`}>
                    <Icon name={t.selected ? "check" : "x"} className="h-3 w-3" />{t.selected ? "Attached" : "Not needed"}
                  </span>
                </div>
                <h3 className={`mt-5 text-lg font-semibold tracking-tight ${t.selected ? "" : "text-muted"}`}>{TOOL_LABEL[t.tool] ?? humanize(t.tool)}</h3>
                <p className={`mt-1 ${t.selected ? "text-fg" : "text-faint"}`}>{DOES[t.tool] ?? ""}</p>
                <p className="mt-4 border-t border-line pt-3 text-xs leading-relaxed text-faint">{t.reason}</p>
                <p className="mt-2 font-mono text-[10.5px] text-faint">{t.tool}</p>
              </div>
            </Reveal>
          ))}
        </ul>
      )}
    </section>
  );
}
