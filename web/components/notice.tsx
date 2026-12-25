import type { ReactNode } from "react";
import type { Loaded } from "@/lib/api";
import { focusPart } from "@/lib/focus";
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

/**
 * In a notice: what went wrong, and a button that asks again. The button goes away when it is pressed, so the focus moves to
 * the part of the page around it.
 */
export function TryAgain({ onPress, children }: { onPress: () => void; children: ReactNode }) {
  return (
    <>
      <p>{children}</p>
      <button
        type="button"
        className="pill pill-ink"
        onClick={(event) => {
          const part = event.currentTarget.closest<HTMLElement>("section, main");
          if (part) focusPart(part);
          onPress();
        }}
      >
        Try again
      </button>
    </>
  );
}

/** What stands where a saved result would, while there is none. */
export function ReportNotice({ answer }: { answer: Pick<Loaded<unknown>, "state" | "retry"> }) {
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
        <TryAgain onPress={answer.retry}>
          {answer.state === "ready"
            ? "The database holds no report. The README says how to save one."
            : "The server did not send it. It may only need a moment."}
        </TryAgain>
      </NoticeCard>
    </div>
  );
}
