"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { type SampleReceipt, useSample } from "@/lib/api";
import { OUTCOME_LABELS, whyChecked } from "@/lib/reading";
import { Notice, NoticeCard } from "./notice";
import { Orb } from "./orb";
import { Photo } from "./photo";
import { Printer } from "./printer";
import { useStage } from "./stage";

/** One receipt: its photo, its saved reading coming out of the printer, and what became of it. */
export function ReceiptView({ receiptId }: { receiptId: string }) {
  const answer = useSample(receiptId);
  const stage = useStage();
  // Only "coming" holds the printer back: the reading prints with or without its photo.
  const [photo, setPhoto] = useState<"coming" | "half" | "shown" | "failed" | "retrying">("coming");
  const photoPlace = useRef<HTMLDivElement>(null);
  const [printed, setPrinted] = useState(false);
  const onHalf = useCallback(() => setPhoto("half"), []);
  const onShown = useCallback(() => setPhoto("shown"), []);
  const onFailed = useCallback(() => setPhoto("failed"), []);
  const sample = answer.state === "ready" ? answer.data : null;

  const noReading = answer.state === "missing" || answer.state === "error";
  useEffect(() => {
    if (noReading) stage.clear(); // the wave may be waiting for a photo that is not coming
  }, [noReading, stage]);

  if (answer.state === "missing")
    return (
      <Notice title="No such sample">
        <p>There is no sample receipt {receiptId}.</p>
        <Link className="pill pill-ink" href="/#samples">
          See all samples
        </Link>
      </Notice>
    );
  if (answer.state === "error")
    return (
      <Notice title="This receipt did not load">
        <p>The server did not send it. It may only need a moment.</p>
        <button type="button" className="pill pill-ink" onClick={answer.retry}>
          Try again
        </button>
        <Link className="link" href="/#samples">
          All samples
        </Link>
      </Notice>
    );

  function retryPhoto() {
    photoPlace.current?.focus({ preventScroll: true }); // the button pressed goes away
    setPhoto("retrying");
  }

  return (
    <div className="mx-auto grid w-full max-w-[1240px] flex-1 max-[352px]:grid-cols-1 items-center gap-x-10 gap-y-6 px-3 pt-[72px] pb-10 sm:px-8 md:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_380px_minmax(0,1fr)]">
      <div ref={photoPlace} tabIndex={-1} className="outline-none">
        {photo === "failed" && sample ? (
          <div className="grid justify-items-center">
            <NoticeCard title="The photo did not load">
              <p>It may only need a moment. The reading prints without it.</p>
              <button type="button" className="pill pill-ink" onClick={retryPhoto}>
                Try again
              </button>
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
      <div className="relative z-10 grid justify-items-center">
        <Printer receiptId={receiptId} sample={sample} start={photo !== "coming"} onPrinted={setPrinted} />
      </div>
      <div
        id="outcome"
        role="status"
        className="flex min-h-[440px] scroll-mt-4 justify-center md:col-span-2 xl:col-span-1"
      >
        {printed && sample && <OutcomeMoment sample={sample} />}
      </div>
    </div>
  );
}

function OutcomeMoment({ sample }: { sample: SampleReceipt }) {
  return (
    <div className="flex w-full max-w-[380px] flex-col items-center text-center">
      <Orb confidence={sample.score} />
      <h2 className="appear -mt-1 font-display text-title [animation-delay:750ms]">{OUTCOME_LABELS[sample.outcome]}</h2>
      <p className="appear mt-1 text-ink-soft [animation-delay:850ms]">
        Lowest confidence {sample.score.toFixed(2)}, threshold {sample.threshold.toFixed(2)}
      </p>
      {sample.outcome === "review queue" && (
        <div className="appear mt-5 [animation-delay:1000ms]">
          <h3 className="font-medium">Why a person checks it</h3>
          <dl className="mt-2 flex flex-col gap-3">
            {whyChecked(sample).map((doubt) => (
              <div key={doubt.long} className="text-balance">
                <dt className="font-mono text-mono">{doubt.short}</dt>
                <dd className="text-ink-soft">{doubt.long}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}
