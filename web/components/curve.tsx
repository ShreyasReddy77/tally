import type { ReactNode } from "react";
import type { SavedReport } from "@/lib/api";
import { chartOf, outOf, share } from "@/lib/report";

/** Each kind of dot. The comparison table is the chart's legend, so it draws them too. */
export const DOTS = {
  tally: "curve-chosen",
  acceptAll: "size-2.5 bg-accent",
  oneReader: "size-2.5 border-2 border-accent",
};

/**
 * How many receipts are approved against how many of those are fully correct, one dot per threshold. The stretched SVGs
 * hold only lines: dots and words are HTML placed in percent, so they keep their size at every width.
 */
export function Curve({ report }: { report: SavedReport }) {
  const { receipts, auto_approved, auto_approved_fully_correct, accept_all, one_reader_no_checks } = report;
  const { across, up, curve, acceptAll, oneReader, areClose, targetTop } = chartOf(report);
  const chosen = curve.find((dot) => dot.chosen);
  const points = curve.map(({ left, top }) => `${left},${top}`).join(" ");
  return (
    <figure>
      <p className="text-ink-soft text-label">Fully correct, of those approved</p>
      <div
        role="img"
        aria-label="The curve, one dot per threshold. Across: receipts approved with no human. Up: how many of those are fully correct. The table below has its numbers."
        className="relative mt-[84px] mr-9 ml-11 h-[250px] text-label lg:h-[300px]"
      >
        {up.ticks.map((tick) => (
          <div
            key={tick}
            className="absolute inset-x-0 border-[var(--hairline)] border-t"
            style={{ top: `${100 - up.at(tick / 100)}%` }}
          >
            <span className="absolute right-full -translate-y-1/2 pr-2.5 text-ink-soft">{tick}%</span>
          </div>
        ))}
        {across.ticks.map((tick) => (
          <span
            key={tick}
            className="absolute top-full -translate-x-1/2 pt-2 text-ink-soft"
            style={{ left: `${across.at(tick / 100)}%` }}
          >
            {tick}%
          </span>
        ))}
        <Lines className="text-ink-soft">
          <line x1="0" x2="100" y1={targetTop} y2={targetTop} strokeWidth="1.5" strokeDasharray="6 4" />
        </Lines>
        <span className="absolute right-0 -translate-y-full pb-0.5 text-ink-soft" style={{ top: `${targetTop}%` }}>
          target {share(report.target, 1)}
        </span>

        <Lines className="curve-halo">
          <polyline points={points} stroke="url(#curve-light)" />
        </Lines>
        <Lines className="curve-glow">
          <polyline points={points} stroke="url(#curve-light)" />
          <defs>
            <linearGradient id="curve-light" gradientUnits="userSpaceOnUse" x1="0" x2="100" y1="0" y2="0">
              <stop stopColor="var(--lilac)" />
              <stop offset="0.4" stopColor="var(--periwinkle)" />
              <stop offset="1" stopColor="var(--halo-0)" />
            </linearGradient>
          </defs>
        </Lines>
        <Lines className="curve-line">
          <polyline points={points} />
        </Lines>
        {chosen && (
          <>
            <div
              className="absolute -top-6 border-ink-soft border-l"
              style={{ left: `${chosen.left}%`, height: `calc(${chosen.top}% + 24px)` }}
            />
            <p
              className="absolute bottom-full -translate-x-1 whitespace-nowrap pb-[26px]"
              style={{ left: `min(${chosen.left}%, 100% - 13.5rem)` }}
            >
              <span className="font-medium">
                {share(auto_approved, receipts)} approved, {share(auto_approved_fully_correct, auto_approved)} fully
                correct
              </span>
              <br />
              <span className="text-ink-soft">threshold {chosen.threshold.toFixed(2)}</span>
            </p>
          </>
        )}
        {curve.map((dot) => (
          <Dot
            key={dot.threshold}
            {...dot}
            className={dot.chosen ? DOTS.tally : DOTS.acceptAll}
            title={`Threshold ${dot.threshold.toFixed(2)}: ${outOf(dot.auto_approved, receipts)} approved, ${outOf(dot.fully_correct, dot.auto_approved)} of those fully correct`}
          >
            {!dot.chosen && (
              <span
                className={`absolute text-ink-soft ${dot.nameBelow ? "top-1/2 right-1/2 pt-1 pr-1" : `bottom-1/2 left-1/2 pb-1 ${areClose ? "pl-2.5" : "pl-1"}`}`}
              >
                {dot.threshold.toFixed(2)}
              </span>
            )}
          </Dot>
        ))}
        {/* Baselines close together: the words around their dots keep clear of both, and each name shows its own dot. */}
        <span
          className={`absolute right-0 whitespace-nowrap pt-1 ${areClose ? "pr-3" : "pr-1.5"}`}
          style={{ top: `${acceptAll.top}%` }}
        >
          {areClose && <KeyDot className={DOTS.acceptAll} />}
          Accept all, {share(accept_all, receipts)}
        </span>
        <Dot
          {...oneReader}
          className={DOTS.oneReader}
          title={`One reader, no checks: ${outOf(one_reader_no_checks, receipts)} fully correct`}
        />
        {/* Beside its dot, or below the other name: there is no room between them, and above runs the curve. */}
        <span
          className="absolute right-3 -translate-y-1/2 whitespace-nowrap"
          style={{ top: `max(${oneReader.top}%, ${acceptAll.top}% + 36px)` }}
        >
          {areClose && <KeyDot className={DOTS.oneReader} />}
          One reader, no checks, {share(one_reader_no_checks, receipts)}
        </span>
      </div>
      <p className="mt-9 text-center sm:mr-9 sm:ml-11 text-ink-soft text-label">Approved with no human</p>
    </figure>
  );
}

function Lines({ className, children }: { className: string; children: ReactNode }) {
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true" className={`curve-lines ${className}`}>
      {children}
    </svg>
  );
}

/** The dot that a name belongs to, as in the table below. */
function KeyDot({ className }: { className: string }) {
  return <span className={`mr-2 inline-block rounded-full ${className}`} />;
}

type DotProps = { left: number; top: number; className: string; title: string; children?: ReactNode };

/** A dot with room around it for the pointer. */
function Dot({ left, top, className, title, children }: DotProps) {
  return (
    <div
      title={title}
      className="absolute grid size-6 -translate-1/2 place-items-center"
      style={{ left: `${left}%`, top: `${top}%` }}
    >
      <span className={`rounded-full ring-2 ring-page ${className}`} />
      {children}
    </div>
  );
}
