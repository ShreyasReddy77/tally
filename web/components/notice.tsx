import type { ReactNode } from "react";
import { ShellPanel } from "./printer";

/** A page state with no receipt to show, said by the same printer. */
export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="grid flex-1 place-items-center px-3 py-24">
      <div className="printer w-full max-w-[380px] p-2.5" role="status">
        <ShellPanel title={title}>{children}</ShellPanel>
      </div>
    </div>
  );
}
