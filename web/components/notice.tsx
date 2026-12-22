import type { ReactNode } from "react";

/** A page state with no receipt to show, on its own slip of paper. */
export function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto my-16 max-w-[400px] rounded-[28px] bg-shell p-2.5" role="status">
      <div className="paper flex flex-col items-center gap-3 text-balance px-6 py-10 text-center">
        <h1 className="font-semibold text-xl">{title}</h1>
        {children}
      </div>
    </div>
  );
}
