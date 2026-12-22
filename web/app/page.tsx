"use client";

import { Hero } from "@/components/hero";
import { Notice } from "@/components/notice";
import { SampleRow } from "@/components/sample-row";
import { useSamples } from "@/lib/api";

export default function HomePage() {
  const answer = useSamples();
  const samples = answer.state === "ready" && answer.data.length > 0 ? answer.data : null;
  return (
    <>
      <Hero samples={samples} />
      <section id="samples" className="relative bg-deep">
        <div className="relative z-10 flex min-h-svh flex-col justify-center pt-24 pb-10">
          <div className="px-5 text-center">
            <h2 className="text-[clamp(1.5rem,2vw,2.1rem)] tracking-[-0.012em]">Sample receipts</h2>
            <p className="mx-auto mt-2 max-w-[44ch] text-balance text-ink-soft">
              Real receipts, read once and saved. Open one to watch its reading print. No model runs here.
            </p>
          </div>
          {samples && <SampleRow samples={samples} />}
          {answer.state === "loading" && (
            <div role="status" className="glass-row" data-look="painting">
              <span className="sr-only">Loading the samples</span>
              <ul aria-hidden="true">
                {[1, 2, 3].map((card) => (
                  <li key={card} className="sample-card" />
                ))}
              </ul>
            </div>
          )}
          {!samples && answer.state !== "loading" && (
            <Notice title={answer.state === "ready" ? "No samples yet" : "The samples did not load"}>
              <p>
                {answer.state === "ready"
                  ? "The database holds no receipts. The README says how to add them."
                  : "The server did not send them. It may only need a moment."}
              </p>
              <button type="button" className="pill mt-2 bg-paper-ink text-paper" onClick={answer.retry}>
                Try again
              </button>
            </Notice>
          )}
        </div>
      </section>
    </>
  );
}
