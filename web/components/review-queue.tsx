"use client";

import Link from "next/link";
import { type ReactNode, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { type ReviewSummary, undo, useReviewQueue } from "@/lib/api";
import { money } from "@/lib/reading";
import { DECISION_LABELS } from "@/lib/review";
import { useSecondTapGuard } from "@/lib/second-tap";
import { Icon } from "./icon";
import { NoticeCard, TryAgain } from "./notice";
import { TallyMarks } from "./numbers";

/** A total of twelve digits is wider than a phone's row: it may break after a comma, at a space of no width. */
const breakable = (total: number | null) => money(total).replaceAll(",", ",\u200b");

const USUAL_ROWS = 4; // the room kept while the queue loads

/** The visitor's review queue: what waits for them, and what they decided, which they can still undo. */
export function ReviewQueue() {
  const answer = useReviewQueue();
  return (
    <section
      aria-label="Review queue"
      className="relative flex flex-1 flex-col bg-linear-to-b from-deep to-[70svh] to-page"
    >
      <div aria-hidden="true" className="afterglow absolute inset-x-0 top-0 h-72 rotate-180" />
      <div className="relative mx-auto w-full max-w-[860px] px-5 pt-24 lg:pt-28">
        <h1 className="enter horizon-lit font-display text-heading">Review queue</h1>
        <p className="mt-3 max-w-[56ch] text-pretty text-ink-soft">
          Tally was not sure of these receipts, so a person decides. This copy of the queue is yours: nobody else sees
          what you change.
        </p>
        <div className="mt-10">
          {answer.state === "ready" && answer.data.length > 0 ? (
            <Rows queue={answer.data} />
          ) : answer.state === "loading" ? (
            <LoadingRows />
          ) : (
            <div className="grid justify-items-center">
              <NoticeCard title={answer.state === "ready" ? "No receipts yet" : "The queue did not load"}>
                <TryAgain onPress={answer.retry}>
                  {answer.state === "ready"
                    ? "The database holds no sample receipts. The README says how to save them."
                    : "The server did not send it. It may only need a moment."}
                </TryAgain>
              </NoticeCard>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function Rows({ queue }: { queue: ReviewSummary[] }) {
  const [undone, setUndone] = useState<string[]>([]);
  const [problem, setProblem] = useState<{ receiptId: string; reason: string } | null>(null);
  const waitingList = useRef<HTMLDivElement>(null);
  const { buttonsMoved, dropSecondTap } = useSecondTapGuard();
  const isWaiting = (row: ReviewSummary) => row.decision === null || undone.includes(row.receipt_id);
  const waiting = queue.filter(isWaiting);
  const checked = queue.filter((row) => !isWaiting(row));

  async function putBack(receiptId: string) {
    const refusal = await undo(receiptId);
    // Undone in another tab already: it waits, as the visitor asked.
    if (refusal && !refusal.isStale) return setProblem({ receiptId, reason: refusal.reason });
    buttonsMoved(); // the rows below move up
    // From the state as it is now: another Undo may have come back while this one was on its way.
    flushSync(() => {
      setProblem((last) => (last?.receiptId === receiptId ? null : last));
      setUndone((already) => [...already, receiptId]);
    });
    if (document.activeElement !== document.body) return; // the visitor has gone on to another button
    waitingList.current?.querySelector<HTMLElement>(`[href="/review/${receiptId}"]`)?.focus(); // the button is gone
  }

  return (
    <div onClickCapture={dropSecondTap}>
      <div ref={waitingList}>
        <RowsTitle count={waiting.length}>Waiting</RowsTitle>
        {waiting.length > 0 ? (
          <ul className="border-[var(--hairline)] border-b">
            {waiting.map((row) => (
              <li key={row.receipt_id}>
                <Link href={`/review/${row.receipt_id}`} className="queue-row queue-link">
                  <span className="font-mono text-body">{row.receipt_id}</span>
                  <span className="flex items-center gap-3 text-ink-soft max-sm:order-last max-sm:col-span-3">
                    <TallyMarks right={0} wrong={0} person={row.doubtful_fields} className="tally-lit" />
                    {row.doubtful_fields} doubtful {row.doubtful_fields === 1 ? "field" : "fields"}
                  </span>
                  <span className="text-right font-display text-title">{breakable(row.total)}</span>
                  <Icon name="forward" />
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="queue-row">
            <span className="col-span-full">Nothing waits. You decided every receipt in the queue.</span>
          </p>
        )}
      </div>
      {checked.length > 0 && (
        <div className="mt-12">
          <RowsTitle count={checked.length}>Checked by you</RowsTitle>
          <ul className="border-[var(--hairline)] border-b">
            {checked.map(({ receipt_id, decision, total }) => (
              <li key={receipt_id} className="queue-row">
                <Link
                  href={`/review/${receipt_id}`}
                  className="link justify-self-start whitespace-nowrap font-mono text-body"
                >
                  {receipt_id}
                </Link>
                <span className="flex items-center gap-2 max-sm:order-last">
                  <Icon name={decision === "approve" ? "check" : "close"} />
                  {decision && DECISION_LABELS[decision]}
                </span>
                <span className="text-right font-display text-ink-soft text-title max-sm:col-span-2">
                  {breakable(total)}
                </span>
                <button
                  type="button"
                  className="pill pill-line max-sm:order-last max-sm:col-span-2 max-sm:justify-self-end"
                  aria-label={`Undo ${receipt_id}`}
                  onClick={() => putBack(receipt_id)}
                >
                  <Icon name="again" />
                  Undo
                </button>
                {problem?.receiptId === receipt_id && (
                  <p role="alert" className="order-last col-span-full">
                    {problem.reason}
                  </p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function RowsTitle({ count, children }: { count: number; children: ReactNode }) {
  return (
    <h2 className="flex items-baseline gap-2.5 pb-3 font-medium">
      {children}
      <span className="font-mono text-ink-soft text-mono">{count}</span>
    </h2>
  );
}

function LoadingRows() {
  return (
    <div role="status">
      <h2 className="pb-3 font-medium">Loading the queue</h2>
      {Array.from({ length: USUAL_ROWS }, (_, row) => (
        <div key={row} className="queue-row max-sm:min-h-[5.5rem]" aria-hidden="true">
          <span className="queue-blank w-20" />
          <span className="queue-blank w-36 max-sm:order-last max-sm:col-span-3" />
          <span className="queue-blank w-28 justify-self-end" />
        </div>
      ))}
    </div>
  );
}
