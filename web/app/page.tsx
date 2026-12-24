"use client";

import Link from "next/link";
import { Hero } from "@/components/hero";
import { Notice, TryAgain } from "@/components/notice";
import { Result } from "@/components/result";
import { SampleRow } from "@/components/sample-row";
import { useReports, useSamples } from "@/lib/api";

export default function HomePage() {
  const answer = useSamples();
  const reports = useReports();
  const samples = answer.state === "ready" && answer.data.length > 0 ? answer.data : null;
  return (
    <>
      <Hero samples={samples} report={reports.state === "ready" ? reports.data[0] : undefined} />
      <Result answer={reports} />
      <section id="samples" aria-label="Sample receipts" className="relative bg-page">
        <div className="relative z-10 flex min-h-svh flex-col justify-center pt-10 pb-6">
          <div className="px-5 text-center">
            <h2 className="font-display text-title">Sample receipts</h2>
            <p className="mx-auto mt-2 max-w-[44ch] text-balance text-ink-soft">
              Real receipts, read once and saved. Open one to watch its reading print. No model runs here.
            </p>
          </div>
          {samples && <SampleRow samples={samples} />}
          {answer.state === "loading" && (
            // As high as the row and its buttons, so that a place kept for Back is still there when they come.
            <div role="status" className="pb-[72px]">
              <span className="sr-only">Loading the samples</span>
              <div className="glass-row" data-look="painting" aria-hidden="true">
                <ul>
                  {[1, 2, 3].map((card) => (
                    <li key={card} className="sample-card" />
                  ))}
                </ul>
              </div>
            </div>
          )}
          {!samples && answer.state !== "loading" && (
            <Notice title={answer.state === "ready" ? "No samples yet" : "The samples did not load"}>
              <TryAgain onPress={answer.retry}>
                {answer.state === "ready"
                  ? "The database holds no receipts. The README says how to add them."
                  : "The server did not send them. It may only need a moment."}
              </TryAgain>
            </Notice>
          )}
          <Link href="/upload" className="pill pill-rim relative mx-auto mt-5">
            Upload your own receipt
          </Link>
        </div>
      </section>
    </>
  );
}
