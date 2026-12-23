import type { ReactNode } from "react";
import type { Loaded, SavedReport } from "@/lib/api";
import { ShellPanel } from "./printer";

type Props = { title: string; children: ReactNode };

/** A page state with no receipt to show, said by the same printer. */
export function Notice(props: Props) {
  return (
    <div className="grid flex-1 grid-cols-1 place-items-center px-3 py-24">
      <NoticeCard {...props} />
    </div>
  );
}

/** The same, in the place of one part of a page. */
export function NoticeCard({ title, children }: Props) {
  return (
    <div className="printer w-full max-w-[380px] p-2.5" role="status">
      <ShellPanel title={title}>{children}</ShellPanel>
    </div>
  );
}

/** What stands where a saved report would, while there is none. */
export function ReportNotice({ answer }: { answer: Loaded<SavedReport[]> }) {
  if (answer.state === "loading")
    return (
      // Comes in late: an answer that is already in the browser's cache arrives before it shows.
      <div className="appear grid justify-items-center [animation-delay:300ms]">
        <NoticeCard title="Loading the result">
          <div className="slit mt-3 w-full max-w-[200px]" />
        </NoticeCard>
      </div>
    );
  return (
    <div className="grid justify-items-center">
      <NoticeCard title={answer.state === "ready" ? "No result yet" : "The result did not load"}>
        <p>
          {answer.state === "ready"
            ? "The database holds no report. The README says how to save one."
            : "The server did not send it. It may only need a moment."}
        </p>
        <button type="button" className="pill pill-ink" onClick={answer.retry}>
          Try again
        </button>
      </NoticeCard>
    </div>
  );
}
