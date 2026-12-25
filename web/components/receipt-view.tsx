"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { isUpload, type ReadReceipt, useReceipt, wayBack } from "@/lib/api";
import { OUTCOME_LABELS, whyChecked } from "@/lib/reading";
import { NearDuplicate } from "./near-duplicate";
import { Notice, NoticeCard, TryAgain } from "./notice";
import { Orb } from "./orb";
import { Photo } from "./photo";
import { Printer } from "./printer";
import { useStage } from "./stage";

/** One receipt: its photo, its reading coming out of the printer, and what became of it. */
export function ReceiptView({ receiptId }: { receiptId: string }) {
  const answer = useReceipt(receiptId);
  const stage = useStage();
  // Only "coming" holds the printer back: the reading prints with or without its photo.
  const [photo, setPhoto] = useState<"coming" | "half" | "shown" | "failed" | "retrying">("coming");
  const [printed, setPrinted] = useState(false);
  const onHalf = useCallback(() => setPhoto("half"), []);
  const onShown = useCallback(() => setPhoto("shown"), []);
  const onFailed = useCallback(() => setPhoto("failed"), []);
  const receipt = answer.state === "ready" ? answer.data : null;

  const noReading = answer.state === "missing" || answer.state === "error";
  useEffect(() => {
    if (noReading) stage.clear(); // the wave may be waiting for a photo that is not coming
  }, [noReading, stage]);

  const back = wayBack(receiptId);
  if (answer.state === "missing")
    return (
      <Notice title={isUpload(receiptId) ? "No such upload" : "No such sample"}>
        <p>
          {isUpload(receiptId)
            ? "Uploads are kept for 7 days, and only the browser that sent one can open it."
            : `There is no sample receipt ${receiptId}.`}
        </p>
        <Link className="pill pill-ink" href={back.href}>
          {isUpload(receiptId) ? "See your uploads" : "See all samples"}
        </Link>
      </Notice>
    );
  if (answer.state === "error")
    return (
      <Notice title="This receipt did not load">
        <TryAgain onPress={answer.retry}>The server did not send it. It may only need a moment.</TryAgain>
        <Link className="link" href={back.href}>
          {back.words}
        </Link>
      </Notice>
    );

  return (
    <div
      className={`mx-auto grid w-full max-w-[1240px] flex-1 grid-cols-1 items-center gap-x-10 gap-y-6 px-3 pt-[72px] pb-10 sm:px-8 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_380px_minmax(0,1fr)] ${
        // The pair makes the outcome the tallest part: centred, the photo would move down when it comes.
        receipt?.near_duplicate_of ? "xl:items-start" : ""
      }`}
    >
      <div>
        {photo === "failed" && receipt ? (
          <div className="grid justify-items-center">
            <NoticeCard title="The photo did not load">
              <TryAgain onPress={() => setPhoto("retrying")}>
                It may only need a moment. The reading prints without it.
              </TryAgain>
            </NoticeCard>
          </div>
        ) : (
          <Photo
            receiptId={receiptId}
            shown={photo === "shown"}
            onHalf={onHalf}
            onShown={onShown}
            onFailed={onFailed}
          />
        )}
      </div>
      <div className="relative z-10 grid grid-cols-1 content-center justify-items-center xl:min-h-[min(calc(100svh-190px),640px)]">
        <Printer receiptId={receiptId} receipt={receipt} start={photo !== "coming"} onPrinted={setPrinted} />
      </div>
      <div
        id="outcome"
        role="status"
        className="flex min-h-[440px] scroll-mt-4 justify-center md:col-span-2 xl:col-span-1"
      >
        {printed && receipt && <OutcomeMoment receipt={receipt} />}
      </div>
    </div>
  );
}

function OutcomeMoment({ receipt }: { receipt: ReadReceipt }) {
  return (
    <div className="flex w-full max-w-[380px] flex-col items-center text-center">
      <Orb confidence={receipt.score} />
      <h2 className="appear -mt-1 font-display text-title [animation-delay:750ms]">
        {OUTCOME_LABELS[receipt.outcome]}
      </h2>
      <p className="appear mt-1 text-ink-soft [animation-delay:850ms]">
        Lowest confidence {receipt.score.toFixed(2)}, threshold {receipt.threshold.toFixed(2)}
      </p>
      {receipt.outcome === "review queue" && (
        <div className="appear mt-5 [animation-delay:1000ms]">
          <h3 className="font-medium">Why a person checks it</h3>
          <dl className="mt-2 flex flex-col gap-4">
            {receipt.near_duplicate_of && (
              <div className="text-balance">
                <dt className="font-mono text-mono">near-duplicate</dt>
                <dd className="text-ink-soft">
                  <NearDuplicate
                    receiptId={receipt.receipt_id}
                    of={receipt.near_duplicate_of}
                    className="[--late:1100ms]" // the words around it come first
                  />
                </dd>
              </div>
            )}
            {whyChecked(receipt).map((doubt) => (
              <div key={doubt.long} className="text-balance">
                <dt className="font-mono text-mono">{doubt.short}</dt>
                <dd className="text-ink-soft">{doubt.long}</dd>
              </div>
            ))}
          </dl>
          <Link href={`/review/${receipt.receipt_id}`} className="pill pill-solid mt-6">
            Review this receipt
          </Link>
        </div>
      )}
    </div>
  );
}
