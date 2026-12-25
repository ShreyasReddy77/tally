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
import { ReviewPage, RowsTitle } from "./review-list";
import { LoadingSlips, Slip } from "./slip";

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
          <LoadingSlips title="Loading the queue" />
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
          <ul className="slips">
            {waiting.map((row) => (
              <Slip
                key={row.receipt_id}
                receiptId={row.receipt_id}
                href={`/review/${row.receipt_id}`}
                earlier={row.near_duplicate_of}
                total={breakableMoney(row.total)}
              >
                <span className="text-paper-soft">
                  {whyQueued(row)} <TallyMarks right={0} wrong={0} person={row.doubtful_fields} className="tally-lit" />
                </span>
              </Slip>
            ))}
          </ul>
        ) : (
          <div className="grid justify-items-center">
            <NoticeCard title="Nothing waits">
              <p>You decided every receipt in the queue.</p>
            </NoticeCard>
          </div>
        )}
      </div>
      {checked.length > 0 && (
        <div className="mt-12">
          <RowsTitle count={checked.length}>Checked by you</RowsTitle>
          <ul className="slips">
            {checked.map(({ receipt_id, near_duplicate_of, decision, total }) => (
              <Slip
                key={receipt_id}
                receiptId={receipt_id}
                href={`/review/${receipt_id}`}
                earlier={near_duplicate_of}
                total={breakableMoney(total)}
                isDecided
                action={
                  <>
                    <button
                      type="button"
                      className="pill pill-line mt-4 self-center"
                      aria-label={`Undo ${receipt_id}`}
                      onClick={() => putBack(receipt_id)}
                    >
                      <Icon name="again" />
                      Undo
                    </button>
                    {problem?.receiptId === receipt_id && (
                      <p role="alert" className="mt-2 text-balance text-center">
                        {problem.reason}
                      </p>
                    )}
                  </>
                }
              >
                <span className="flex items-center gap-1.5">
                  {decision && <Icon name={ACTION_ICONS[decision]} />}
                  {decision && DECISION_LABELS[decision]}
                </span>
              </Slip>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
