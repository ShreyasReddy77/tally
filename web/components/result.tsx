import Link from "next/link";
import { type ReactNode, useEffect, useRef } from "react";
import type { Loaded, SavedReport } from "@/lib/api";
import { outOf, share, targetWord } from "@/lib/report";
import { Curve, DOTS } from "./curve";
import { ReportNotice } from "./notice";
import { keepPlace } from "./stage";

/**
 * The result a visitor came for: the first saved report. The box is as high in every state, so the samples below it stand
 * still while the report loads.
 */
export function Result({ answer }: { answer: Loaded<SavedReport[]> }) {
  const report = answer.state === "ready" ? answer.data[0] : undefined;
  return (
    <section aria-label="Result" className="relative bg-linear-to-b from-deep to-page">
      <div className="result-box mx-auto grid max-w-[1240px] items-center px-5 py-14 sm:px-8">
        {report ? (
          <Report report={report} />
        ) : (
          // On a phone the box is higher than the screen, so the notice comes along.
          <div className="max-lg:sticky max-lg:top-[24svh] max-lg:self-start">
            <ReportNotice answer={answer} />
          </div>
        )}
      </div>
    </section>
  );
}

function Report({ report }: { report: SavedReport }) {
  const { receipts, auto_approved, auto_approved_fully_correct, auto_approved_strictly_correct, accept_all } = report;
  return (
    <div className="appear grid items-center gap-x-14 gap-y-9 lg:grid-cols-12">
      <div className="lg:col-span-5">
        <h2 className="font-display text-title">Straight-through rate</h2>
        <p className="mt-2 font-display text-result">{share(auto_approved, receipts)}</p>
        <p className="mt-4 text-pretty">
          {auto_approved} of {receipts} receipts approved with no human. The other {receipts - auto_approved} go to a
          person.
        </p>
        <dl className="mt-6 divide-y divide-[var(--hairline)] border-[var(--hairline)] border-y">
          {auto_approved === 0 ? (
            <Row figure="None">approved, so there is no share to hold against the target.</Row>
          ) : (
            <>
              <Row figure={share(auto_approved_fully_correct, auto_approved)}>
                {auto_approved_fully_correct} of those {auto_approved} are fully correct. The target is at least{" "}
                {share(report.target, 1)}: <strong>{targetWord(report)}</strong>.
              </Row>
              <Row figure={share(auto_approved_strictly_correct, auto_approved)}>
                By the strict rule: {auto_approved_strictly_correct} of {auto_approved}. The scoring was loosened after
                the dev run, before any test receipt was read.
              </Row>
            </>
          )}
        </dl>
        <p className="mt-5 text-pretty">
          Wrong approvals: {auto_approved - auto_approved_fully_correct} with Tally, {receipts - accept_all} if
          everything is approved.
        </p>
        <p className="mt-3 text-pretty text-ink-soft text-label">
          {report.split === "dev"
            ? "These numbers are from the dev split, the receipts used for tuning. No test result is published yet."
            : "These numbers are from the test split, read once, after the freeze."}
        </p>
        <Link href="/method" onNavigate={keepPlace} className="pill pill-rim mt-6">
          How this was measured
        </Link>
      </div>
      <div className="lg:col-span-7">
        <Curve report={report} />
        <CurveNotes report={report} />
      </div>
      <Comparison report={report} />
    </div>
  );
}

function Row({ figure, children }: { figure: string | null; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[6.75rem_1fr] items-baseline gap-3 py-3.5">
      <dt className="font-display text-title">{figure}</dt>
      <dd className="text-pretty text-ink-soft [&>strong]:font-medium [&>strong]:text-ink">{children}</dd>
    </div>
  );
}

function CurveNotes({ report: { curve, receipts, command } }: { report: SavedReport }) {
  const table = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && table.current) table.current.open = false;
    };
    addEventListener("keydown", close);
    return () => removeEventListener("keydown", close);
  }, []);
  return (
    <div className="mt-4 text-ink-soft sm:mr-9 sm:ml-11 text-label">
      <p className="text-pretty">
        Each dot is one threshold. This run has only {curve.length} different receipt scores, so there are{" "}
        {curve.length} dots; the line just joins them.
      </p>
      {/* The table opens over what follows, so nothing on the page moves. Escape closes it. */}
      <details ref={table} className="relative mt-2">
        <summary className="link w-fit cursor-pointer text-ink">The curve as a table</summary>
        <div className="absolute top-full right-0 left-0 z-20 max-[17rem]:-inset-x-2.5 sm:-right-9 sm:-left-11 mt-2 rounded-[18px] border border-[var(--hairline)] bg-card px-5 py-3 max-[17rem]:px-2.5 shadow-[0_24px_40px_-18px_var(--photo-shadow)]">
          <table className="figures">
            <thead>
              <tr>
                <th scope="col">Threshold</th>
                <th scope="col">Auto-approved</th>
                <th scope="col">Of those fully correct</th>
              </tr>
            </thead>
            <tbody>
              {curve.map(({ threshold, auto_approved, fully_correct }) => (
                <tr key={threshold}>
                  <th scope="row">{threshold.toFixed(2)}</th>
                  <td>
                    {auto_approved} of {receipts}
                  </td>
                  <td>{outOf(fully_correct, auto_approved)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4">The command that gives these numbers</p>
          <code className="wrap-anywhere mt-1.5 block font-mono text-mono">{command}</code>
        </div>
      </details>
    </div>
  );
}

function Comparison({ report }: { report: SavedReport }) {
  const { receipts, auto_approved, auto_approved_fully_correct, accept_all, one_reader_no_checks } = report;
  const rows = [
    { name: "Tally", dot: DOTS.tally, approved: auto_approved, correct: auto_approved_fully_correct },
    { name: "Accept all", dot: DOTS.acceptAll, approved: receipts, correct: accept_all },
    {
      name: "One reader, no checks",
      dot: DOTS.oneReader,
      approved: receipts,
      correct: one_reader_no_checks,
    },
  ];
  return (
    <table className="figures lg:col-span-12">
      <caption className="sr-only">Tally against the two baselines</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">Approved with no human</th>
          <th scope="col">Of those fully correct</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ name, dot, approved, correct }) => (
          <tr key={name} className="first:font-medium">
            <th scope="row">
              <span className="flex items-center gap-3">
                <span className="grid size-4 shrink-0 place-items-center max-[17rem]:hidden">
                  <span className={`rounded-full ${dot}`} />
                </span>
                {name}
              </span>
            </th>
            <td>
              {approved} of {receipts}
            </td>
            <td>{outOf(correct, approved)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
