"use client";

import Link from "next/link";
import { type AuditAction, type AuditEvent, type Change, useAuditLog } from "@/lib/api";
import { ACTION_ICONS, ACTION_LABELS, changeWords, showTime } from "@/lib/review";
import { Icon } from "./icon";
import { NoticeCard, TryAgain } from "./notice";
import { LoadingRows, ReviewPage, RowsTitle } from "./review-list";

/** What an event without changes says. An undo never lists any. */
const NO_CHANGES: Record<AuditAction, string> = {
  approve: "Nothing changed",
  reject: "Nothing changed",
  undo: "Back in the queue, as you left it",
};

/** The light of a doubtful field's stroke in the queue. */
const LIT = "text-accent drop-shadow-[0_0_7px_var(--periwinkle)]";
/** Under the word of the decision, on a phone under the whole row. */
const CHANGES_PLACE = "grid gap-2 pt-1.5 pb-2.5 max-sm:col-span-full sm:col-start-2 sm:-col-end-1 sm:pl-[2.375rem]";

/** The visitor's audit log: every decision and undo, newest first. */
export function AuditLog() {
  const answer = useAuditLog();
  return (
    <ReviewPage
      title="Audit log"
      intro="Every decision you made on a receipt, newest first. The old value is always what Tally read. Only you see this log."
    >
      {/* Keeps the footer below a laptop's or phone's screen in every state, so it does not jump when the log comes. */}
      <div className="mt-10 min-h-[70svh]">
        {answer.state === "loading" ? (
          <LoadingRows title="Loading the log" />
        ) : answer.state !== "ready" ? (
          <div className="grid justify-items-center">
            <NoticeCard title="The log did not load">
              <TryAgain onPress={answer.retry}>The server did not send it. It may only need a moment.</TryAgain>
            </NoticeCard>
          </div>
        ) : answer.data.length > 0 ? (
          <Events events={answer.data} />
        ) : (
          <div className="grid justify-items-center">
            <NoticeCard title="Nothing decided yet">
              <p>Approve or reject a receipt, and it is written down here.</p>
              <Link href="/review" className="pill pill-ink">
                Open the queue
              </Link>
            </NoticeCard>
          </div>
        )}
      </div>
    </ReviewPage>
  );
}

function Events({ events }: { events: AuditEvent[] }) {
  return (
    <div className="appear">
      <RowsTitle count={events.length}>Events</RowsTitle>
      <ol className="border-[var(--hairline)] border-b">
        {events.map(({ receipt_id, action, changes, at }, place) => (
          <li key={place} className="queue-row">
            <Link
              href={`/review/${receipt_id}`}
              className="link scroll-my-3 justify-self-start whitespace-nowrap font-mono text-body"
            >
              {receipt_id}
            </Link>
            <span className="flex items-center gap-3 [&_svg]:size-[1.625rem]">
              <span className={action === "approve" ? LIT : "text-ink-soft"}>
                <Icon name={ACTION_ICONS[action]} />
              </span>
              <span className="font-display text-title">{ACTION_LABELS[action]}</span>
            </span>
            <time dateTime={at} className="text-ink-soft text-label max-sm:col-span-full sm:col-span-2">
              {showTime(at)}
            </time>
            {changes.length > 0 ? (
              <ul className={CHANGES_PLACE}>
                {changes.map((change, line) => (
                  <ChangeLine key={line} change={change} />
                ))}
              </ul>
            ) : (
              <p className={`${CHANGES_PLACE} text-ink-soft`}>{NO_CHANGES[action]}</p>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

function ChangeLine({ change }: { change: Change }) {
  const words = changeWords(change);
  return (
    <li className="grid items-baseline sm:grid-cols-[7.5rem_minmax(0,1fr)]">
      <span className="text-label">{words.label}</span>
      <span className="wrap-anywhere font-mono text-mono">
        {change.old !== null && <span className="sr-only">Tally read </span>}
        <span className="mr-2 text-ink-soft">{words.old}</span>{" "}
        {/* One block: where the line is too short for both, the new value goes under the old one with its arrow. */}
        <span className="inline-block text-accent">
          <span className="mr-3 inline-block align-[-0.15em] text-ink-soft">
            <Icon name="forward" />
          </span>
          <span className="sr-only">changed to </span>
          {words.new}
        </span>
      </span>
    </li>
  );
}
