"use client";

import type { ReactNode } from "react";
import { type DuplicateReport, useDuplicates, useReports } from "@/lib/api";
import { duplicateWords } from "@/lib/report";
import { ReportNotice } from "./notice";
import { Count, Numbers, TallyMarks } from "./numbers";

/** The method page. The measured numbers stand in its first block and in the near-duplicates chapter, so the other words can be
 * read without the API. */
export function MethodView() {
  const answer = useReports();
  const reports = answer.state === "ready" ? answer.data : [];
  const hasTest = reports.some((report) => report.split === "test");
  const onlyDev = reports.length > 0 && !hasTest;
  return (
    <article className="relative text-pretty bg-linear-to-b from-deep to-[70svh] to-page">
      <div aria-hidden="true" className="afterglow absolute inset-x-0 top-0 h-72 rotate-180" />
      <div className="light-path relative mx-auto max-w-[1080px] pr-5 pl-9 pt-24 lg:pt-28">
        <div aria-hidden="true" className="light-thread" />
        <h1 className="enter horizon-lit text-balance font-display text-heading">
          How this was <em className="font-lead">measured</em>
        </h1>
        <section aria-label="The numbers" className="chapter mt-8">
          <div className="numbers-box grid content-start gap-20">
            {reports.length > 0 ? (
              reports.map((report) => <Numbers key={report.split} report={report} />)
            ) : (
              <ReportNotice answer={answer} />
            )}
          </div>
        </section>
        <Chapter title="Two splits">
          <Lead>The dev split is for tuning. The threshold was picked on it.</Lead>
          <p>
            The test split is for the final number: it is read once, after the freeze.
            {onlyDev &&
              " No test result is published yet, so every number here is from the dev split and may flatter Tally."}
            {hasTest &&
              " One photo is in both of CORD v2's splits: test-038 is the same as dev-059. It stays in the count."}
          </p>
        </Chapter>
        <Chapter title="How a receipt is read">
          <ReadingPath />
        </Chapter>
        <section className="chapter mt-14 md:mt-18">
          <h2 className="font-display text-title">What fully correct means</h2>
          <p className="mt-4 max-w-[52ch] text-balance font-lead text-lead text-ink">
            A receipt is fully correct when every field matches <em>CORD v2's label.</em>
          </p>
          <p className="mt-3">These pairs are from the dev run. Each one counts as a match.</p>
          <Rules />
          <p className="mt-10 max-w-[68ch]">
            The two marked rules were added after the dev run and before any test receipt was read. Some labels copy a
            damaged print: BRE/D where the readers say BREAD. The strict rule is the scoring without them, and its count
            is always shown beside the result.
          </p>
        </section>
        <Chapter title="The threshold">
          <Lead>The lowest score at which the approved dev receipts reach the target.</Lead>
          <p>It is not picked again on the test split.</p>
        </Chapter>
        <Chapter title="The freeze">
          <Lead>The prompt, the models and the checks were fixed before the full dev run.</Lead>
          <p>
            Every record carries their setup hash, a kind of fingerprint, and the test split opens only for that same
            hash.
          </p>
        </Chapter>
        <Chapter title="Two baselines">
          <Lead>
            <em>Accept all:</em> approve every receipt with the fields Tally read, so with both readers and the vote.
          </Lead>
          <Lead>
            <em>One reader, no checks:</em> approve every receipt with the first reader's fields.
          </Lead>
          <p>
            The numbers above also count the second reader alone. Where it is level with accept all or above it, the
            first reader and the vote got no more receipts fully correct than it did by itself. Tally uses the same
            fields as accept all, and sends the doubtful receipts to a person.
          </p>
        </Chapter>
        <Chapter title="Near-duplicates">
          <NearDuplicates />
        </Chapter>
        <Chapter title="The weak spot">
          <Lead>The shop name and the date are blurred in CORD v2, so Tally does not read them.</Lead>
          <p>It cannot say how well it would.</p>
        </Chapter>
        <Chapter title="The receipts">
          <Lead>
            <a className="link" href="https://huggingface.co/datasets/naver-clova-ix/cord-v2">
              CORD v2
            </a>{" "}
            by NAVER Clova: real Indonesian receipts,{" "}
            <a className="link whitespace-nowrap" href="https://creativecommons.org/licenses/by/4.0/">
              CC BY 4.0
            </a>
            .
          </Lead>
          <p>Photos are converted to JPEG.</p>
        </Chapter>
      </div>
    </article>
  );
}

/** How well a photo that is sent again is found. Without the saved counts its words still say what was tested. */
function NearDuplicates() {
  const answer = useDuplicates();
  return (
    <>
      <Lead>
        An upload is flagged when it has the same total, the same items and a very similar photo as one you sent before.
      </Lead>
      {answer.state === "ready" ? (
        <DuplicateCounts report={answer.data} />
      ) : (
        <>
          <p>
            The check is measured on altered copies of dev receipts, and on pairs of different receipts with the same
            total.
            {answer.state === "missing" && " No result is saved yet."}
          </p>
          {answer.state !== "missing" && (
            <div className="py-5">
              <ReportNotice answer={answer} />
            </div>
          )}
          <p>{SYNTHETIC} The pairs are real receipts that Tally put together.</p>
          <p>
            {NOT_TESTED} {TWO_HALVES}
          </p>
        </>
      )}
    </>
  );
}

const SYNTHETIC =
  "This test is synthetic. Tally made the copies itself: turned, cropped, lighter or darker, smaller and saved again.";
const NOT_TESTED =
  "The same order at the same shop on another day is not among the pairs, and neither is a second photo taken anew of the same paper.";
const TWO_HALVES = "The copies are of one half of the dev receipts, and the limits were picked on the other half.";

/** A lit mark is a flag that is right, a broken one a mistake, a thin one a receipt left alone as it should be. */
function DuplicateCounts({ report }: { report: DuplicateReport }) {
  const { copies, same_total: pairs, command } = report;
  const words = duplicateWords(report);
  const missed = copies.pairs - copies.flagged;
  const leftAlone = pairs.pairs - pairs.flagged;
  return (
    <>
      <div className="pt-7">
        <h3 className="font-medium text-ink">{copies.pairs} altered copies of dev receipts</h3>
        <TallyMarks right={copies.flagged} wrong={missed} person={0} className="tally-large tally-seen my-6" />
        <ul className="mb-4 flex flex-wrap gap-x-10 gap-y-3">
          <Count mark="right" count={copies.flagged}>
            flagged, {words.recall}
          </Count>
          <Count mark="wrong" count={missed}>
            missed
          </Count>
        </ul>
        <p>{SYNTHETIC}</p>
      </div>
      <div className="pt-9">
        <h3 className="font-medium text-ink">{pairs.pairs} pairs of different receipts with the same total</h3>
        <TallyMarks right={0} wrong={pairs.flagged} person={leftAlone} className="tally-large tally-seen my-6" />
        <ul className="mb-4 flex flex-wrap gap-x-10 gap-y-3">
          <Count mark="person" count={leftAlone}>
            not flagged
          </Count>
          <Count mark="wrong" count={pairs.flagged}>
            flagged
          </Count>
        </ul>
        <p>
          Real receipts that Tally put together. {words.pairs} {NOT_TESTED}
        </p>
      </div>
      {words.precision && <p className="pt-9 font-lead text-ink text-lead">{words.precision}</p>}
      <p>
        {words.repeats} {TWO_HALVES}
      </p>
      <p className="pt-3 text-label">The command that gives these numbers</p>
      <code className="wrap-anywhere block font-mono text-mono">{command}</code>
    </>
  );
}

function Chapter({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="chapter mt-14 md:mt-18 grid gap-x-12 gap-y-4 md:grid-cols-[17rem_1fr]">
      <h2 className="text-balance font-display text-title">{title}</h2>
      <div className="max-w-[62ch] space-y-3">{children}</div>
    </section>
  );
}

function Lead({ children }: { children: ReactNode }) {
  return <p className="font-lead text-ink text-lead">{children}</p>;
}

/** Two readings become one, are checked, and part again: approved, or to a person. */
function ReadingPath() {
  return (
    <ol className="font-lead text-ink text-lead">
      <Step
        lane={
          <>
            <line x1="14" y1="17" x2="14" y2="100%" />
            <line x1="42" y1="17" x2="42" y2="100%" className="second" />
            <circle cx="14" cy="17" r="5" />
            <circle cx="42" cy="17" r="5" className="second" />
          </>
        }
      >
        <em>Two readers,</em> models from different companies, read every receipt.
      </Step>
      <Step
        lane={
          <>
            <path d="M42 0C42 12 28 4 28 17" className="second" />
            <path d="M14 0C14 12 28 4 28 17" />
            <line x1="28" y1="17" x2="28" y2="100%" />
            <circle cx="28" cy="17" r="5" />
          </>
        }
      >
        Where they disagree, <em>a third model votes.</em>
      </Step>
      <Step
        lane={
          <>
            <line x1="28" y1="0" x2="28" y2="100%" />
            <circle cx="28" cy="17" r="5" />
          </>
        }
      >
        Then the receipt's own <em>sums are checked.</em> That gives each field a confidence.
      </Step>
      <Step
        lane={
          <>
            <path d="M28 17C28 40 42 34 42 58V74" className="to-person" />
            <path d="M28 0V17C28 40 14 34 14 58V74" />
            <circle cx="28" cy="17" r="5" />
          </>
        }
      >
        A receipt is approved only if its <em>least sure field</em> reaches the threshold.
        <span className="mt-1 block font-sans text-body text-ink-soft">If not, it goes to a person.</span>
      </Step>
    </ol>
  );
}

function Step({ lane, children }: { lane: ReactNode; children: ReactNode }) {
  return (
    <li className="relative min-h-[76px] pb-8 pl-20 last:pb-0">
      <svg className="lane absolute inset-y-0 left-0 h-full w-14" aria-hidden="true">
        {lane}
      </svg>
      {children}
    </li>
  );
}

/** Each rule with a real pair it lets through: the values of CORD's label, and what Tally read. `mark` is where they differ.
 * They are from runs/dev-100.jsonl: NOTES.md (23 Dec, "the method page, crafted") has the command. */
function Rules() {
  return (
    <ul className="mt-10 grid gap-x-12 gap-y-12 md:grid-cols-2">
      <Rule
        name="Amounts"
        receipt="dev-077"
        label={
          <>
            Tax Rp 5272<mark>.73</mark>
          </>
        }
        read={
          <>
            Tax 5,27<mark>3</mark>
          </>
        }
      >
        Subtotal, tax, service charge, discount and total match by value, in whole Rupiah. Cents in a label round to the
        nearest Rupiah, and a discount counts as positive however it is printed.
      </Rule>
      <Rule
        name="A printed 0 and a blank"
        receipt="dev-029"
        label={<mark>Discount(0%)</mark>}
        read={<mark>blank</mark>}
      >
        The same on tax, service charge and discount. Not on subtotal and total.
      </Rule>
      <Rule name="Line items" receipt="dev-000" label="1 EGG TART 13,000" read="1 EGG TART 13,000">
        Match on name, quantity and price together. Their order does not matter, how often each appears does.
      </Rule>
      <Rule
        name="Names"
        receipt="dev-086"
        label="LEMONADE22OZ"
        read={
          <>
            LEMONADE<mark> </mark>22OZ
          </>
        }
      >
        Match on letters and digits only, in any case.
      </Rule>
      <Rule
        name="A name one letter off"
        late
        receipt="dev-030"
        label={
          <>
            REDBEAN BRE<mark>/</mark>D
          </>
        }
        read={
          <>
            REDBEAN BRE<mark>A</mark>D
          </>
        }
      >
        The same item if the price and the quantity match. One letter may be added, dropped or changed, never a digit.
      </Rule>
      <Rule
        name="A blank quantity"
        late
        receipt="dev-056"
        label={
          <>
            <mark>blank</mark> Thai Iced T.<mark> </mark>.x1
          </>
        }
        read={
          <>
            <mark>1</mark> Thai Iced T..x1
          </>
        }
      >
        Counts as 1.
      </Rule>
    </ul>
  );
}

type RuleProps = {
  name: string;
  receipt: string;
  label: ReactNode;
  read: ReactNode;
  late?: boolean;
  children: ReactNode;
};

function Rule({ name, receipt, label, read, late = false, children }: RuleProps) {
  return (
    <li>
      <dl className="match font-mono text-mono">
        <div className="paper" data-cut="true">
          <dt>CORD's label, {receipt}</dt>
          <dd>{label}</dd>
        </div>
        <div className="paper" data-cut="true">
          <dt>Tally's reading</dt>
          <dd>{read}</dd>
        </div>
      </dl>
      <h3 className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 font-medium text-ink">
        {name}
        {late && (
          <span className="rounded-full bg-chip px-2.5 py-0.5 font-normal text-label">added after the dev run</span>
        )}
      </h3>
      <p className="mt-1">{children}</p>
    </li>
  );
}
