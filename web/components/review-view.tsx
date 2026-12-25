"use client";

import Link from "next/link";
import { type ReactNode, type Ref, useRef, useState } from "react";
import { flushSync, preload } from "react-dom";
import {
  type Decision,
  decide,
  type FieldBox,
  imageUrl,
  type Refusal,
  type ReviewReceipt,
  type SumCheck,
  undo,
  useReview,
  useReviewQueue,
  useSumCheck,
} from "@/lib/api";
import { focusPart } from "@/lib/focus";
import { money } from "@/lib/reading";
import { ACTION_ICONS, DECISION_LABELS, draftOf, fieldsOf, knownDoubts, nextWaiting, notesOf } from "@/lib/review";
import { buttonsMoved } from "@/lib/second-tap";
import { HoldToReject } from "./hold-to-reject";
import { Icon } from "./icon";
import { NearDuplicate } from "./near-duplicate";
import { Notice, TryAgain } from "./notice";
import { ReviewForm } from "./review-form";
import { ReviewPhoto } from "./review-photo";

/** One receipt of the review queue: its photo, the visitor's own copy of its fields, and their decision. */
export function ReviewView({ receiptId }: { receiptId: string }) {
  const answer = useReview(receiptId);
  preload(imageUrl(receiptId), { as: "image" }); // it stands on the page only once the fields are there

  if (answer.state === "missing")
    return (
      <Notice title="Not in the queue">
        <p>{receiptId} is not in the review queue. It holds only the receipts that a person has to check.</p>
        <Link className="pill pill-ink" href="/review">
          Open the queue
        </Link>
      </Notice>
    );
  if (answer.state === "error")
    return (
      <Notice title="This receipt did not load">
        <TryAgain onPress={answer.retry}>The server did not send it. It may only need a moment.</TryAgain>
        <Link className="link" href="/review">
          Review queue
        </Link>
      </Notice>
    );
  return (
    <div className="review-desk">
      {answer.state === "ready" ? (
        <Desk review={answer.data} reload={answer.retry} />
      ) : (
        <>
          <div className="photo-pane" />
          <Shell receiptId={receiptId}>
            <div className="mx-2.5 max-md:min-h-[75svh]" role="status">
              <div className="slit" />
              <p className="pt-4 pb-3 text-center text-ink-soft text-label">Loading the fields</p>
            </div>
          </Shell>
        </>
      )}
    </div>
  );
}

function Desk({ review, reload }: { review: ReviewReceipt; reload: () => void }) {
  const { receipt_id: receiptId, boxes, near_duplicate_of: earlier } = review;
  const [draft, setDraft] = useState(() => draftOf(review));
  const [known] = useState(() => knownDoubts(review));
  const [decision, setDecision] = useState(review.decision);
  const [active, setActive] = useState<FieldBox | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const queue = useReviewQueue();
  const desk = useRef<HTMLElement>(null);

  const fields = fieldsOf(draft);
  const sums = useSumCheck(fields, known);
  const notes = notesOf(review, draft, sums.doubts);
  const isLit = ({ field, item }: FieldBox) =>
    field === "line_items"
      ? draft.items.some(({ place }, index) => place === item && (notes.items[index]?.length || notes.list.length))
      : notes.amounts[field].length > 0;

  const focusOn = (selector: string) => {
    const control = desk.current?.querySelector<HTMLElement>(selector);
    control?.focus();
    return control;
  };

  /** Save, then show what came of it. The focus goes on from the button that was pressed, which is gone when it is saved. */
  async function save(request: () => Promise<Refusal | null>, saved: Decision | null) {
    if (isSaving) return;
    setIsSaving(true);
    setRefusal(null);
    const refused = await request();
    buttonsMoved();
    flushSync(() => {
      setIsSaving(false);
      setIsAsking(false);
      setRefusal(refused);
      if (!refused) setDecision(saved);
    });
    if (desk.current?.contains(document.activeElement)) return;
    if (refused ? decision : saved) focusOn("[data-next]");
    // The same button, so that a second Enter tries the same again.
    else if (refused) focusOn(saved === "reject" ? "[data-hold]" : "[data-approve]");
    else if (!focusOn("[data-lit=true]")) focusOn("input");
  }

  function ask(next: boolean) {
    if (isSaving) return; // too late to cancel once it is on its way
    buttonsMoved();
    setRefusal(null);
    setIsAsking(next);
  }

  function decideAs(choice: Decision) {
    if (fields) return save(() => decide(receiptId, choice, fields), choice);
    flushSync(() => ask(false));
    focusOn("[aria-invalid=true]"); // nothing can be saved until it can be read
  }

  const refused = refusal && (
    <p role="alert" className="basis-full text-balance">
      {refusal.reason}{" "}
      {refusal.isStale && (
        <button
          type="button"
          className="link cursor-pointer"
          onClick={() => {
            const page = desk.current?.closest("main");
            if (page) focusPart(page); // the whole desk loads again
            reload();
          }}
        >
          Show it as it is saved
        </button>
      )}
    </p>
  );

  if (decision) {
    const next = queue.state === "ready" ? nextWaiting(queue.data, receiptId) : null;
    return (
      <>
        <ReviewPhoto receiptId={receiptId} boxes={[]} active={null} />
        <Shell ref={desk} receiptId={receiptId}>
          <Decided decision={decision} total={fields?.total ?? null} />
          {/* The key keeps these buttons apart from the form's: a reused Approve would hold on to the focus as Undo. */}
          <div key="decided" className="review-tray justify-center">
            {refused}
            <Link data-next href={next ? `/review/${next}` : "/review"} className="pill pill-solid">
              {next ? "Next receipt" : "Back to the queue"}
            </Link>
            <button type="button" className="pill pill-line" onClick={() => save(() => undo(receiptId), null)}>
              <Icon name="again" />
              Undo
            </button>
          </div>
        </Shell>
      </>
    );
  }

  return (
    <>
      <ReviewPhoto receiptId={receiptId} boxes={boxes.filter(isLit)} active={active} />
      <Shell ref={desk} receiptId={receiptId}>
        {earlier && (
          <NearDuplicate
            receiptId={receiptId}
            of={earlier}
            className="px-3.5 pb-5 text-balance text-ink-soft max-sm:text-center sm:grid-cols-[auto_1fr] sm:items-center"
          />
        )}
        <ReviewForm
          draft={draft}
          task={
            Object.keys(review.doubtful).length > 0
              ? "Check the lit lines against the photo."
              : "Compare it with the earlier receipt." // a near-duplicate that Tally is sure of has no lit line
          }
          notes={notes}
          isLocked={isSaving}
          onChange={(next) => {
            if (next.items.length < draft.items.length) buttonsMoved(); // the next item's x is where this one was
            setDraft(next);
            setRefusal(null);
          }}
          onEnter={(field, item) => setActive(boxes.find((box) => box.field === field && box.item === item) ?? null)}
          onLeave={() => setActive(null)}
          onDone={() => focusOn("[data-approve]")}
        />
        <div className="review-tray" data-busy={isSaving || (sums.state === "checking" && fields !== null)}>
          {(!isAsking || isSaving) && (
            <SumStatus
              isReadable={fields !== null}
              sums={sums}
              isSaving={isSaving}
              onRetry={() => {
                focusOn("[data-approve]");
                sums.retry();
              }}
            />
          )}
          {refused}
          {!isAsking && (
            <button type="button" data-approve className="pill pill-solid" onClick={() => decideAs("approve")}>
              Approve
            </button>
          )}
          <HoldToReject isAsking={isAsking} onAsk={ask} onReject={() => decideAs("reject")} />
        </div>
      </Shell>
    </>
  );
}

type ShellProps = {
  ref?: Ref<HTMLElement>;
  receiptId: string;
  children: ReactNode;
};

/** The printer that holds the visitor's copy. */
function Shell({ ref, receiptId, children }: ShellProps) {
  return (
    <section
      ref={ref}
      aria-label="Review"
      className="printer w-full self-start pb-3 has-[.decision-sign]:self-center"
      // A key held down moves the focus on once: it must not press the button it lands on, and the next one, and the next.
      onKeyDown={(event) => event.key === "Enter" && event.repeat && event.preventDefault()}
    >
      <header className="flex h-[52px] items-center gap-2 px-3.5">
        <h1 className="font-display font-medium text-body">Review</h1>
        <span className="truncate rounded-full bg-chip px-2.5 py-0.5 font-mono text-mono">{receiptId}</span>
      </header>
      {children}
    </section>
  );
}

function Decided({ decision, total }: { decision: Decision; total: number | null }) {
  return (
    <div role="status" className="paper review-paper appear px-5 pt-9 pb-8 text-center" data-cut="true">
      <span className="decision-sign mx-auto mb-4" data-decision={decision}>
        <Icon name={ACTION_ICONS[decision]} />
      </span>
      <h2 className="font-display text-title">{DECISION_LABELS[decision]}</h2>
      <p className="mt-1 font-mono text-mono">Total {money(total)}</p>
      <p className="mt-4 text-balance text-paper-soft">
        Your copy is saved and out of the queue. Undo puts it back as you left it.
      </p>
    </div>
  );
}

type SumStatusProps = { isReadable: boolean; sums: SumCheck; isSaving: boolean; onRetry: () => void };

function SumStatus({ isReadable, sums, isSaving, onRetry }: SumStatusProps) {
  const reasons = Object.values(sums.doubts).flat();
  const words = () => {
    if (isSaving) return "Saving";
    if (!isReadable) return "One line cannot be read as an amount";
    if (sums.state === "checking") return "Checking the sums";
    if (sums.state === "failed") return "The sums were not checked";
    if (reasons.includes("failed sum")) return "The sums still do not add up";
    if (reasons.length > 0) return "An amount is missing or below zero";
    return "Everything adds up";
  };
  const isFine = isReadable && !isSaving && sums.state === "done" && reasons.length === 0;
  return (
    <div className="flex min-h-6 flex-1 items-center gap-2 max-lg:basis-full">
      <p role="status" className="flex items-center gap-2">
        <span className="sum-light" data-fine={isFine} aria-hidden="true">
          {isFine && <Icon name="check" />}
        </span>
        {words()}
      </p>
      {isReadable && !isSaving && sums.state === "failed" && (
        <button type="button" className="link cursor-pointer" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
