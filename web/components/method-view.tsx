"use client";

import type { ReactNode } from "react";
import { type SavedReport, useReports } from "@/lib/api";
import { outOf, share } from "@/lib/report";
import { Horizon } from "./hero";
import { ReportNotice } from "./notice";

const SPLIT_NAMES: Record<SavedReport["split"], string> = { dev: "Dev split", test: "Test split" };

/** The method page. Every measured number stands in its first block, so the words below can be read without the API. */
export function MethodView() {
  const answer = useReports();
  const reports = answer.state === "ready" ? answer.data : [];
  const onlyDev = reports.length > 0 && !reports.some((report) => report.split === "test");
  return (
    <article className="text-pretty">
      <header className="relative h-[73svh] min-h-[500px] px-5 pt-[19svh]">
        {/* The horizon's canvas is 1.3 times as high as this box, so it ends where the header ends. */}
        <div className="absolute inset-x-0 top-0 h-[calc(100%/1.3)]">
          <Horizon />
        </div>
        <h1 className="enter horizon-lit relative text-balance text-center font-display text-display">
          How this was measured
        </h1>
      </header>
      <div className="relative bg-linear-to-b from-deep to-[70svh] to-page">
        <div className="light-path relative mx-auto max-w-[68ch] px-5 pt-2">
          <Chapter title="The numbers">
            <div className="numbers-box">
              {reports.length > 0 ? <Numbers reports={reports} /> : <ReportNotice answer={answer} />}
            </div>
          </Chapter>
          <Chapter title="Two splits">
            <p>
              The dev split is for tuning. The threshold was picked on it. The test split is for the final number: it is
              read once, after the freeze.
              {onlyDev &&
                " No test result is published yet, so every number here is from the dev split and may flatter Tally."}
            </p>
          </Chapter>
          <Chapter title="How a receipt is read">
            <p>
              Two readers, models from different companies, read every receipt. Where they disagree, a third model
              votes. Then the receipt's own sums are checked. That gives each field a confidence. A receipt is approved
              only if its least sure field reaches the threshold.
            </p>
          </Chapter>
          <Chapter title="What fully correct means">
            <p>A receipt is fully correct when every field matches CORD v2's label:</p>
            <ul className="mt-5 divide-y divide-[var(--hairline)] border-[var(--hairline)] border-y">
              <Rule name="Amounts">
                Subtotal, tax, service charge, discount and total match by value, in whole Rupiah. Cents in a label
                round to the nearest Rupiah, and a discount counts as positive however it is printed.
              </Rule>
              <Rule name="A printed 0 and a blank">
                The same on tax, service charge and discount. Not on subtotal and total.
              </Rule>
              <Rule name="Line items">
                Match on name, quantity and price together. Their order does not matter, how often each appears does.
              </Rule>
              <Rule name="Names">
                Match on letters and digits only: <span className="whitespace-nowrap">"S-Ovaltine 50%"</span> and "s
                ovaltine 50" are the same.
              </Rule>
              <Rule name="A name one letter off" late>
                The same item if the price and the quantity match. One letter may be added, dropped or changed, never a
                digit.
              </Rule>
              <Rule name="A blank quantity" late>
                Counts as 1.
              </Rule>
              <Rule name="Shop name and date">Not read: CORD v2 blurs them.</Rule>
            </ul>
            <p className="mt-5">
              The two marked rules were added after the dev run and before any test receipt was read. Some labels copy a
              damaged print: BRE/D where the readers say BREAD. The strict rule is the scoring without them, and its
              count is always shown beside the result.
            </p>
          </Chapter>
          <Chapter title="The threshold">
            <p>The lowest score at which the approved dev receipts reach the target.</p>
          </Chapter>
          <Chapter title="The freeze">
            <p>
              The prompt, the models and the checks were fixed before the full dev run. Every record of this run carries
              their setup hash, a kind of fingerprint, and the test split opens only for that same hash.
            </p>
          </Chapter>
          <Chapter title="Two baselines">
            <p>
              <strong>Accept all:</strong> approve every receipt with the fields Tally read, so with both readers and
              the vote. <strong>One reader, no checks:</strong> approve every receipt with the first reader's fields.
            </p>
            <p className="mt-4">
              The numbers above also count the second reader alone. Where it is level with accept all, the first reader
              and the vote got no more receipts fully correct than it did by itself. Tally uses the same fields as
              accept all, and sends the doubtful receipts to a person.
            </p>
          </Chapter>
          <Chapter title="The weak spot">
            <p>
              The shop name and the date are blurred in CORD v2, so Tally does not read them. It cannot say how well it
              would.
            </p>
          </Chapter>
          <Chapter title="The receipts">
            <p>
              <a className="link" href="https://huggingface.co/datasets/naver-clova-ix/cord-v2">
                CORD v2
              </a>{" "}
              by NAVER Clova: real Indonesian receipts,{" "}
              <a className="link" href="https://creativecommons.org/licenses/by/4.0/">
                CC BY 4.0
              </a>
              . Photos are converted to JPEG.
            </p>
          </Chapter>
        </div>
      </div>
    </article>
  );
}

function Chapter({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="chapter relative mt-14 [&_strong]:font-medium">
      <h2 className="mb-4 font-display text-title">{title}</h2>
      {children}
    </section>
  );
}

function Rule({ name, late = false, children }: { name: string; late?: boolean; children: ReactNode }) {
  return (
    <li className="py-3.5">
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-medium">
        {name}
        {late && (
          <span className="rounded-full bg-chip px-2.5 py-0.5 font-normal text-label">added after the dev run</span>
        )}
      </p>
      <p className="text-ink-soft">{children}</p>
    </li>
  );
}

function Numbers({ reports }: { reports: SavedReport[] }) {
  const rows: [string, (report: SavedReport) => ReactNode][] = [
    ["Receipts", (report) => report.receipts],
    ["Target, fully correct", (report) => `at least ${share(report.target, 1)}`],
    ["Threshold", (report) => report.threshold.toFixed(2)],
    ["Auto-approved", (report) => outOf(report.auto_approved, report.receipts)],
    ["Different receipts among them", (report) => report.auto_approved_different],
    ["Fully correct", (report) => outOf(report.auto_approved_fully_correct, report.auto_approved)],
    ["By the strict rule", (report) => outOf(report.auto_approved_strictly_correct, report.auto_approved)],
    ["Accept all, fully correct", (report) => outOf(report.accept_all, report.receipts)],
    ["One reader, no checks, fully correct", (report) => outOf(report.one_reader_no_checks, report.receipts)],
    ["The second reader alone, fully correct", (report) => outOf(report.second_reader_no_checks, report.receipts)],
    ["Sent to a person", (report) => report.receipts - report.auto_approved],
  ];
  return (
    <div>
      <table className="figures">
        <thead>
          <tr>
            <td />
            {reports.map(({ split }) => (
              <th key={split} scope="col">
                {SPLIT_NAMES[split]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, value]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              {reports.map((report) => (
                <td key={report.split}>{value(report)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {reports.map(({ split, command, auto_approved, auto_approved_different }) => (
        <div key={split} className="mt-6">
          {auto_approved_different < auto_approved && (
            <p className="mb-4">
              Some receipts are in the {split} split more than once, so these {auto_approved} approved are{" "}
              {auto_approved_different} different ones.
            </p>
          )}
          <p className="text-ink-soft text-label">The command that gives the {split} numbers</p>
          <code className="wrap-anywhere mt-2 block rounded-[14px] bg-shell px-4 py-3 font-mono text-mono">
            {command}
          </code>
        </div>
      ))}
    </div>
  );
}
