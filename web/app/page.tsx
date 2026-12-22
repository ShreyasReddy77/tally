"use client";

import Link from "next/link";
import type { CSSProperties } from "react";
import { Notice } from "@/components/notice";
import { imageUrl, type SampleSummary, useApi } from "@/lib/api";
import { money, OUTCOME_LABELS } from "@/lib/reading";

const GRID = "grid grid-cols-2 gap-x-3 gap-y-6 sm:gap-x-6 sm:gap-y-9 md:grid-cols-4";
const BLANK_CARDS = [1, 2, 3, 4]; // paper with nothing on it yet, while the samples load

export default function SamplesPage() {
  const answer = useApi<SampleSummary[]>("/api/samples");

  if (answer.state === "ready" && answer.data.length > 0)
    return (
      <>
        <Intro />
        <ul className={GRID}>
          {answer.data.map((sample) => (
            <li key={sample.receipt_id}>
              <SampleCard sample={sample} />
            </li>
          ))}
        </ul>
      </>
    );
  if (answer.state === "loading")
    return (
      <>
        <Intro />
        <p role="status" className="sr-only">
          Loading the samples
        </p>
        <ul aria-hidden="true" className={GRID}>
          {BLANK_CARDS.map((card) => (
            <li key={card} className="paper aspect-[3/5]" />
          ))}
        </ul>
      </>
    );
  return (
    <Notice title={answer.state === "error" ? "The samples did not load" : "No samples yet"}>
      <p>
        {answer.state === "error"
          ? "The server did not send them. It may only need a moment."
          : "The database holds no receipts. The README says how to add them."}
      </p>
      <button type="button" className="button" onClick={answer.retry}>
        Try again
      </button>
    </Notice>
  );
}

function Intro() {
  return (
    <div className="pt-10 pb-8 sm:pt-14 sm:pb-10">
      <h1 className="font-medium text-3xl tracking-tight sm:text-4xl">Sample receipts</h1>
      <p className="mt-3 max-w-[56ch] text-ink-soft">
        Tally reads expense receipts and approves only the ones it is sure of. Open one to watch its saved reading,
        played back. No model runs here.
      </p>
    </div>
  );
}

function SampleCard({ sample }: { sample: SampleSummary }) {
  const doubts = sample.doubtful_fields;
  return (
    <Link href={`/receipt/${sample.receipt_id}`} className="group flow-root rounded-sm">
      <article className="paper pb-2 transition-transform duration-300 ease-out group-hover:-translate-y-1">
        <img
          src={imageUrl(sample.receipt_id)}
          alt={`Receipt ${sample.receipt_id}`}
          className="aspect-[4/5] w-full object-cover p-2 pb-0"
        />
        <div className="px-3 pt-3">
          <h2 className="font-semibold">{OUTCOME_LABELS[sample.outcome]}</h2>
          <p className="flex flex-wrap justify-between gap-x-3 font-mono text-[15px]">
            <span className="text-ink-soft">{sample.receipt_id}</span>
            <span>{money(sample.total)}</span>
          </p>
        </div>
        <p
          className={`mt-2 px-3 py-1 text-sm ${doubts ? "lit" : "text-ink-soft"}`}
          style={{ "--doubt": 0.25 } as CSSProperties}
        >
          {doubts === 0 ? "No field" : doubts === 1 ? "1 field" : `${doubts} fields`} in doubt
        </p>
      </article>
    </Link>
  );
}
