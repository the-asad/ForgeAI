import type { ReactNode } from "react";

/** Minimal, dependency-free markdown renderer for ForgeAI's own generated report (headings, lists, tables, bold, code, quotes). */
function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    out.push(t.startsWith("**") ? <strong key={`${key}-${i++}`} className="font-semibold text-fg">{t.slice(2, -2)}</strong>
      : <code key={`${key}-${i++}`} className="rounded bg-tint px-1 py-0.5 font-mono text-[0.85em] text-accent">{t.slice(1, -1)}</code>);
    last = re.lastIndex;
  }
  out.push(text.slice(last));
  return out;
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/<\/?details>|<summary>.*?<\/summary>/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    const k = `b${i}`;
    if (/^#{1,3} /.test(l)) {
      const level = l.match(/^#+/)![0].length;
      const cls = level === 1 ? "text-xl font-semibold" : level === 2 ? "mt-6 border-b border-line pb-1 text-base font-semibold" : "mt-4 text-sm font-semibold";
      blocks.push(<div key={k} role="heading" aria-level={level + 2} className={`${cls} text-fg`}>{inline(l.replace(/^#+ /, ""), k)}</div>);
      i++;
    } else if (l.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].startsWith("|")) {
        if (!/^\|[-| :]+\|?$/.test(lines[i])) rows.push(lines[i].replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
        i++;
      }
      blocks.push(
        <div key={k} className="my-3 overflow-x-auto rounded-lg border border-line">
          <table className="w-full text-left text-xs">
            <thead className="bg-tint text-faint"><tr>{rows[0].map((c, j) => <th key={j} className="px-2.5 py-1.5 font-medium">{inline(c, `${k}h${j}`)}</th>)}</tr></thead>
            <tbody>{rows.slice(1).map((r, ri) => <tr key={ri} className="border-t border-line">{r.map((c, j) => <td key={j} className="px-2.5 py-1.5 align-top text-muted">{inline(c, `${k}${ri}${j}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
    } else if (/^\s*- /.test(l)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*- /.test(lines[i])) items.push(lines[i++].replace(/^\s*- /, ""));
      blocks.push(<ul key={k} className="my-2 list-disc space-y-1 pl-5 text-sm text-muted marker:text-faint">{items.map((t, j) => <li key={j}>{inline(t, `${k}${j}`)}</li>)}</ul>);
    } else if (l.startsWith("> ")) {
      blocks.push(<blockquote key={k} className="my-2 border-l-2 border-line-strong pl-3 text-xs leading-relaxed text-muted">{inline(l.slice(2), k)}</blockquote>);
      i++;
    } else if (l.trim()) {
      blocks.push(<p key={k} className="my-2 text-sm leading-relaxed text-muted">{inline(l, k)}</p>);
      i++;
    } else i++;
  }
  return <div className="max-w-none">{blocks}</div>;
}
