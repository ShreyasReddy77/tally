import type { CSSProperties } from "react";
import type { FieldName } from "@/lib/api";
import { FIELD_LABELS, type Line, money } from "@/lib/reading";

type Props = { lines: Line[]; printed: number; mismatched: FieldName[] | null };

/** The reading as a paper receipt, its first `printed` lines out. No lines and no `mismatched` while it loads. */
export function Paper({ lines, printed, mismatched }: Props) {
  const wrong = mismatched?.map((field) => FIELD_LABELS[field].toLowerCase());
  return (
    <div className="paper pt-4 pb-3 font-mono text-[15px] leading-[22px]">
      <h2 className="pb-2 text-center font-semibold uppercase tracking-[0.18em]">Tally's reading</h2>
      <ul>
        {lines.map((line, index) => (
          <li
            key={index} // lines never move, and two items can share a name
            data-printed={index < printed}
            className={`print-line ${line.doubt === null ? "" : "lit"} ${line.field === lines[index - 1]?.field ? "" : "data-[printed=true]:mt-0.5"}`}
            style={{ "--doubt": line.doubt } as CSSProperties}
          >
            <PaperLine line={line} ruled={index > 0 && startsGroup(line, lines[index - 1])} />
          </li>
        ))}
      </ul>
      <div className="print-line" data-printed={wrong !== undefined && printed === lines.length}>
        <p className="text-center text-ink-soft text-sm">
          <span className="mx-4 mt-2 block border-rule border-t border-dashed pt-3 pb-1">
            Against CORD's label:{" "}
            <span className="inline-block">
              {wrong?.length ? `not fully correct: ${wrong.join(", ")}` : "fully correct"}
            </span>
          </span>
        </p>
      </div>
    </div>
  );
}

const startsGroup = (line: Line, before: Line | undefined) =>
  line.field === "total" || (before?.field === "line_items" && line.field !== "line_items");

function PaperLine({ line, ruled }: { line: Line; ruled: boolean }) {
  const isTotal = line.field === "total";
  return (
    <div>
      {ruled && <div className="mx-4 border-rule border-t border-dashed" />}
      <div className={`px-4 py-1 ${isTotal ? "font-semibold text-lg" : ""}`}>
        <div className="flex justify-between gap-4">
          <span>
            {line.quantity !== null && `${line.quantity} `}
            {line.label}
          </span>
          <span className="shrink-0 whitespace-nowrap">{money(line.amount)}</span>
        </div>
        {line.note && line.doubt !== null && (
          <div className="flex justify-between gap-4 font-normal text-sm">
            <span>{line.note}</span>
            <span>{(1 - line.doubt).toFixed(2)}</span>
          </div>
        )}
      </div>
    </div>
  );
}
