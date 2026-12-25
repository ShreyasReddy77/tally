import type { CSSProperties, ReactNode } from "react";
import type { SavedReport } from "@/lib/api";
import { type Mark, outOf, share, tallyGroups, targetWord } from "@/lib/report";

/** One saved report, counted out: a mark for every receipt, then the same receipts without Tally's checks. */
export function Numbers({ report }: { report: SavedReport }) {
  const { split, receipts, auto_approved, auto_approved_fully_correct: correct, auto_approved_different } = report;
  const toPerson = receipts - auto_approved;
  return (
    <div>
      <p className="max-w-[52ch] text-balance font-lead text-ink text-lead">
        On the {split} split{split === "dev" && ", the receipts used for tuning"}, Tally approved{" "}
        <em>
          {auto_approved} of {receipts} receipts
        </em>{" "}
        with no human.
      </p>
      <TallyMarks right={correct} wrong={auto_approved - correct} person={toPerson} className="tally-large mt-8" />
      <ul className="mt-7 flex flex-wrap gap-x-10 gap-y-3">
        <Count mark="right" count={correct}>
          fully correct
        </Count>
        <Count mark="wrong" count={auto_approved - correct}>
          approved, not fully correct
        </Count>
        <Count mark="person" count={toPerson}>
          sent to a person
        </Count>
      </ul>
      <div className="mt-9 grid gap-x-12 gap-y-4 text-ink-soft md:grid-cols-2 [&_strong]:text-ink">
        <p>
          The target is at least {share(report.target, 1)} of the approved receipts fully correct.{" "}
          {auto_approved === 0 ? (
            "None is approved, so there is no share to hold against it."
          ) : (
            <>
              Tally has <strong>{outOf(correct, auto_approved)}</strong>: {targetWord(report)}.
            </>
          )}{" "}
          The threshold is <strong>{report.threshold.toFixed(2)}</strong>
          {split === "test" && ", picked on the dev split"}.
        </p>
        <p>
          {auto_approved > 0 && (
            <>
              By the strict rule it is <strong>{outOf(report.auto_approved_strictly_correct, auto_approved)}</strong>.
            </>
          )}
          {auto_approved_different < auto_approved &&
            ` Some receipts are in the ${split} split more than once, so these ${auto_approved} approved are ${auto_approved_different} different ones.`}
        </p>
      </div>

      <h2 className="mt-12 font-lead text-lead">The same receipts, all approved</h2>
      <ul className="mt-6 grid gap-x-12 gap-y-9 sm:grid-cols-3">
        <Baseline name="Accept all" correct={report.accept_all} receipts={receipts} />
        <Baseline name="One reader, no checks" correct={report.one_reader_no_checks} receipts={receipts} />
        <Baseline name="The second reader alone" correct={report.second_reader_no_checks} receipts={receipts} />
      </ul>

      <p className="mt-10 text-ink-soft text-label">The command that gives the {split} numbers</p>
      <code className="wrap-anywhere mt-1.5 block font-mono text-mono">{report.command}</code>
    </div>
  );
}

export function Count({ mark, count, children }: { mark: Mark; count: number; children: ReactNode }) {
  return (
    <li className="flex items-center gap-2.5">
      <svg viewBox="0 0 12 48" className="tally-group h-8" aria-hidden="true">
        <path d={upright(6, mark)} data-mark={mark} />
      </svg>
      <span className="font-display text-ink text-title">{count}</span>
      <span className="text-ink-soft">{children}</span>
    </li>
  );
}

function Baseline({ name, correct, receipts }: { name: string; correct: number; receipts: number }) {
  return (
    <li>
      <TallyMarks right={correct} wrong={receipts - correct} person={0} />
      <p className="mt-4 font-medium text-ink">{name}</p>
      <p className="text-ink-soft">{outOf(correct, receipts)} fully correct</p>
    </li>
  );
}

/** Tally marks in groups of five. The words beside them say the same counts. */
export function TallyMarks({ className = "", ...counts }: Record<Mark, number> & { className?: string }) {
  return (
    <div className={`tally-marks ${className}`}>
      {tallyGroups(counts).map((marks, group) => (
        <svg key={group} viewBox="0 0 60 48" className="tally-group" aria-hidden="true">
          {marks.map((mark, place) => (
            <path
              key={place}
              d={place === 4 ? across(mark) : upright(12 + place * 12, mark)}
              data-mark={mark}
              style={{ "--nth": group * 5 + place } as CSSProperties}
            />
          ))}
        </svg>
      ))}
    </div>
  );
}

// A wrong mark is broken in the middle, so that it does not differ by its colour alone.
const upright = (x: number, mark: Mark) => (mark === "wrong" ? `M${x} 4V18M${x} 30V44` : `M${x} 4V44`);
const across = (mark: Mark) => (mark === "wrong" ? "M3 37L21 28.3M39 19.7L57 11" : "M3 37L57 11");
