"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { type ReviewSummary, undo, useReviewQueue } from "@/lib/api";
import { money } from "@/lib/reading";
import { ACTION_ICONS, DECISION_LABELS } from "@/lib/review";
import { buttonsMoved } from "@/lib/second-tap";
import { Icon } from "./icon";
import { NoticeCard, TryAgain } from "./notice";
import { TallyMarks } from "./numbers";
import { LoadingRows, ReviewPage, RowsTitle } from "./review-list";

/** A total of twelve digits is wider than a phone's row: it may break after a comma, at a space of no width. */
const breakable = (total: number | null) => money(total).replaceAll(",", ",\u200b");

/** The visitor's review queue: what waits for them, and what they decided, which they can still undo. */
export function ReviewQueue() {
  const answer = useReviewQueue();
  return (
    <ReviewPage
      title="Review queue"
      intro="Tally was not sure of these receipts, so a person decides. This copy of the queue is yours: nobody else sees what you change."
    >
      <p className="mt-2 text-ink-soft">
        What you decide is kept in your{" "}
        <Link href="/review/audit" className="link text-ink">
          audit log
        </Link>
        .
      </p>
      <div className="mt-10">
        {answer.state === "ready" && answer.data.length > 0 ? (
          <Rows queue={answer.data} />
        ) : answer.state === "loading" ? (
          <LoadingRows title="Loading the queue" />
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
    </ReviewPage>
  );
}

function Rows({ queue }: { queue: ReviewSummary[] }) {
  const [undone, setUndone] = useState<string[]>([]);
  const [problem, setProblem] = useState<{ receiptId: string; reason: string } | null>(null);
  const waitingList = useRef<HTMLDivElement>(null);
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
    <>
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
                  {decision && <Icon name={ACTION_ICONS[decision]} />}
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
    </>
  );
}
