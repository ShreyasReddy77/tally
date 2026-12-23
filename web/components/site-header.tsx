"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "./icon";
import { useStage } from "./stage";

/** The mark in the middle and, on a receipt, the way back. Both go home under the falling wave. */
export function SiteHeader() {
  const stage = useStage();
  const away = usePathname() !== "/";
  const goTo = (home: string) => (event: { preventDefault: () => void }) => {
    if (away && stage.back(home)) event.preventDefault();
  };
  return (
    <header className="absolute inset-x-0 top-0 z-20 grid h-16 grid-cols-3 items-center px-4 sm:px-8">
      {away && (
        <Link href="/#samples" onNavigate={goTo("/#samples")} className="inline-flex items-center gap-1.5 text-label">
          <Icon name="back" />
          All samples
        </Link>
      )}
      <Link
        href="/"
        onNavigate={goTo("/")}
        className="col-start-2 inline-flex items-center gap-2 justify-self-center font-display font-medium text-body"
      >
        <Icon name="tally" />
        Tally
      </Link>
    </header>
  );
}
