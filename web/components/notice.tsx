import type { ReactNode } from "react";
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
