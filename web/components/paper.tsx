import type { CSSProperties, Ref } from "react";
import type { FieldName } from "@/lib/api";
import { FIELD_LABELS, type Line, money } from "@/lib/reading";

type Props = { ref: Ref<HTMLDivElement>; lines: Line[]; printed: number; mismatched: FieldName[] };

/** The reading as a paper receipt, its first `printed` lines out of the slit. */
export function Paper({ ref, lines, printed, mismatched }: Props) {
  const wrong = mismatched.map((field) => FIELD_LABELS[field].toLowerCase());
  const done = printed === lines.length;
  return (
    <div ref={ref} className="paper font-mono text-[14px] leading-[21px]" data-cut={done}>
      <div className="print-line print-head" data-printed="true">
        <div className="text-center">
          <h2 className="pt-5 font-semibold text-[15px] uppercase tracking-[0.17em]">Tally's reading</h2>
          <p className="mt-1.5 pb-3 text-[13px] text-paper-soft">
            A saved reading, played back.
            <br />
            No model runs here.
          </p>
        </div>
      </div>
      <ul>
        {lines.map((line, index) => (
          <li
            key={index} // lines never move, and two items can share a name
            data-printed={index < printed}
            className={`print-line ${line.doubt === null ? "" : "lit"}`}
            style={{ "--doubt": line.doubt, "--phase": index % 4 } as CSSProperties}
          >
            <PaperLine line={line} ruled={index === 0 || startsGroup(line, lines[index - 1])} />
          </li>
        ))}
      </ul>
      <div className="print-line" data-printed={done}>
        <p className="text-center text-[13px] text-paper-soft">
          <span className="mx-5 mt-2 block border-paper-rule border-t border-dashed pt-3.5 pb-5">
            Against CORD's label:{" "}
            <span className="inline-block">
              {wrong.length ? `not fully correct: ${wrong.join(", ")}` : "fully correct"}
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
      {ruled && <div className="mx-5 border-paper-rule border-t border-dashed" />}
      <div className={`relative px-5 py-[5px] ${isTotal ? "font-semibold text-[17px]" : ""}`}>
        <div className="flex justify-between gap-4">
          <span className={isTotal ? "uppercase" : ""}>
            {line.quantity !== null && `${line.quantity} `}
            {line.label}
          </span>
          <span className="shrink-0 whitespace-nowrap">{money(line.amount)}</span>
        </div>
        {line.note && line.doubt !== null && (
          <div className="flex justify-between gap-4 font-normal text-[13px] leading-[17px]">
            <span>{line.note}</span>
            <span>{(1 - line.doubt).toFixed(2)}</span>
          </div>
        )}
      </div>
    </div>
  );
}
