"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { type SampleReceipt, useApi } from "@/lib/api";
import { linesOf, OUTCOME_LABELS, whyChecked } from "@/lib/reading";
import { Icon } from "./icon";
import { Notice } from "./notice";
import { Paper } from "./paper";
import { Photo } from "./photo";

const LINE_MS = 140;
const SLIT_MS = 450; // the closed paper is seen before its first line

export function ReceiptView({ receiptId }: { receiptId: string }) {
  const answer = useApi<SampleReceipt>(`/api/samples/${encodeURIComponent(receiptId)}`);
  const sample = answer.state === "ready" ? answer.data : null;
  const lines = useMemo(() => (sample ? linesOf(sample) : []), [sample]);
  const [printed, setPrinted] = useState(0);
  const done = sample !== null && printed === lines.length;

  useEffect(() => {
    if (printed === lines.length) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPrinted(lines.length);
      return;
    }
    const timer = setTimeout(() => setPrinted(printed + 1), printed ? LINE_MS : SLIT_MS);
    return () => clearTimeout(timer);
  }, [printed, lines]);

  if (answer.state === "missing")
    return (
      <Notice title="No such sample">
        <p>There is no sample receipt {receiptId}.</p>
        <Link className="button" href="/">
          See all samples
        </Link>
      </Notice>
    );
  if (answer.state === "error")
    return (
      <Notice title="This receipt did not load">
        <p>The server did not send it. It may only need a moment.</p>
        <button type="button" className="button" onClick={answer.retry}>
          Try again
        </button>
        <Link className="link" href="/">
          All samples
        </Link>
      </Notice>
    );

  const outcome = sample && OUTCOME_LABELS[sample.outcome];
  return (
    <>
      <div className="flex h-12 items-center justify-between">
        <Link href="/" className="link inline-flex items-center gap-1 text-[15px]">
          <Icon name="back" />
          All samples
        </Link>
        <span
          aria-hidden="true"
          className={`chip transition-opacity duration-500 md:hidden ${done ? "" : "opacity-0"}`}
        >
          {outcome}
        </span>
      </div>
      <div className="grid items-start gap-4 md:grid-cols-[minmax(0,1fr)_400px] md:gap-10">
        <div className="md:sticky md:top-6">
          <Photo receiptId={receiptId} />
        </div>
        <div>
          <section className="rounded-[28px] bg-shell px-2.5 pt-3 pb-4 shadow-lg">
            <header className="flex h-10 items-center gap-2 px-3">
              <h1 className="font-semibold text-lg">Receipt</h1>
              <span className="rounded-full bg-rule/50 px-2.5 py-0.5 font-mono text-sm">{receiptId}</span>
              <div className="ml-auto grid items-center justify-items-end *:col-start-1 *:row-start-1">
                <span aria-hidden={sample !== null} className="font-mono text-ink-soft text-sm">
                  {!sample && "loading"}
                  {sample && !done && `reading ${printed}/${lines.length}`}
                </span>
                {/* Kept in the page while it prints, so a keyboard user who pressed it keeps the focus. */}
                <button
                  type="button"
                  className={`pill motion-reduce:hidden ${done ? "" : "opacity-0"}`}
                  onClick={() => setPrinted(0)}
                >
                  <Icon name="again" />
                  Read again
                </button>
              </div>
            </header>
            <Paper lines={lines} printed={printed} mismatched={sample?.mismatched_fields ?? null} />
            <p className="text-balance px-3 pt-3 text-center text-ink-soft text-sm">
              A saved reading, played back. No model runs here.
            </p>
          </section>
          {sample && (
            <section className={`px-4 pt-7 transition-opacity duration-500 ${done ? "" : "opacity-0"}`}>
              <div role="status">
                {done && (
                  <>
                    <h2 className="font-semibold text-2xl tracking-tight">{outcome}</h2>
                    <p className="mt-1 text-ink-soft">
                      Lowest confidence {sample.score.toFixed(2)}, threshold {sample.threshold.toFixed(2)}
                    </p>
                  </>
                )}
              </div>
              {done && sample.outcome === "review queue" && (
                <>
                  <h3 className="mt-6 font-semibold">Why a person checks it</h3>
                  <dl className="mt-2 flex flex-col gap-3">
                    {whyChecked(sample).map((doubt) => (
                      <div key={doubt.long}>
                        <dt className="font-mono text-sm">{doubt.short}</dt>
                        <dd className="text-ink-soft">{doubt.long}</dd>
                      </div>
                    ))}
                  </dl>
                </>
              )}
            </section>
          )}
        </div>
      </div>
    </>
  );
}
