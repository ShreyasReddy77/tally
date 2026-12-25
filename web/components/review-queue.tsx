"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { type ReviewSummary, undo, useReviewQueue } from "@/lib/api";
import { breakableMoney, whyQueued } from "@/lib/reading";
import { ACTION_ICONS, DECISION_LABELS } from "@/lib/review";
import { buttonsMoved } from "@/lib/second-tap";
import { Icon } from "./icon";
import { NoticeCard, TryAgain } from "./notice";
import { TallyMarks } from "./numbers";
import { LoadingRows, ReviewPage, RowsTitle } from "./review-list";

/** The visitor's review queue: what waits for them, and what they decided, which they can still undo. */
export function ReviewQueue() {
  const answer = useReviewQueue();
  return (
    <ReviewPage
      title="Review queue"
      intro="Tally did not approve these receipts by itself, so a person decides. This copy of the queue is yours: nobody else sees what you change."
    >
      <Link href="/review/audit" className="pill pill-line mt-5">
        Open your audit log
      </Link>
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
                  <span className="row-id">{row.receipt_id}</span>
                  <span className="flex items-center gap-3 text-ink-soft max-sm:order-last max-sm:col-span-3">
                    {row.doubtful_fields > 0 && (
                      <TallyMarks right={0} wrong={0} person={row.doubtful_fields} className="tally-lit" />
                    )}
                    {whyQueued(row)}
                  </span>
                  <span className="row-total text-right font-display text-title">{breakableMoney(row.total)}</span>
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
                <Link href={`/review/${receipt_id}`} className="link row-id justify-self-start">
                  {receipt_id}
                </Link>
                <span className="flex items-center gap-2 max-sm:order-last">
                  {decision && <Icon name={ACTION_ICONS[decision]} />}
                  {decision && DECISION_LABELS[decision]}
                </span>
                <span className="row-total text-right font-display text-ink-soft text-title max-sm:col-span-2">
                  {breakableMoney(total)}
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
