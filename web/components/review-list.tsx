import type { ReactNode } from "react";

type PageProps = { title: string; intro?: string; children: ReactNode };

/** The frame of the review queue, the audit log and the upload page: their light, their heading, and what the page is for. */
export function ReviewPage({ title, intro, children }: PageProps) {
  return (
    <section
      aria-label={title}
      // Every row makes room for an upload's id when one is there.
      className="relative flex flex-1 flex-col bg-linear-to-b from-deep to-[70svh] to-page has-[a[href*='/up-']]:long-ids"
    >
      <div aria-hidden="true" className="afterglow absolute inset-x-0 top-0 h-72 rotate-180" />
      <div className="relative mx-auto w-full max-w-[860px] px-5 pt-24 lg:pt-28">
        <h1 className="enter horizon-lit font-display text-heading">{title}</h1>
        {intro && <p className="mt-3 max-w-[56ch] text-pretty text-ink-soft">{intro}</p>}
        {children}
      </div>
    </section>
  );
}

export function RowsTitle({ count, children }: { count: number; children: ReactNode }) {
  return (
    <h2 className="flex items-baseline gap-2.5 pb-3 font-medium">
      {children}
      <span className="font-mono text-ink-soft text-mono">{count}</span>
    </h2>
  );
}

const USUAL_ROWS = 4; // the room kept while the rows load

export function LoadingRows({ title }: { title: string }) {
  return (
    <div role="status">
      <h2 className="pb-3 font-medium">{title}</h2>
      {Array.from({ length: USUAL_ROWS }, (_, row) => (
        <div key={row} className="queue-row max-sm:min-h-[5.5rem]" aria-hidden="true">
          <span className="queue-blank w-20" />
          <span className="queue-blank w-36 max-sm:order-last max-sm:col-span-3" />
          <span className="queue-blank w-28 justify-self-end" />
        </div>
      ))}
    </div>
  );
}
