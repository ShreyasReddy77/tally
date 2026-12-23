"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "./icon";
import { isReceipt, keepPlace, type Landing, useStage } from "./stage";

/** The mark in the middle, the way back to the samples, and the method. From a receipt, home comes under the falling wave. */
export function SiteHeader() {
  const stage = useStage();
  const pathname = usePathname();
  const goHome = (landing: Landing) => (event: { preventDefault: () => void }) => {
    if (isReceipt(pathname) && stage.back(landing)) event.preventDefault();
  };
  return (
    <header className="absolute inset-x-0 top-0 z-20 grid h-16 grid-cols-3 items-center px-4 sm:px-8">
      {pathname !== "/" && (
        <Link href="/#samples" onNavigate={goHome("samples")} className="inline-flex items-center gap-1.5 text-label">
          <Icon name="back" />
          All samples
        </Link>
      )}
      <Link
        href="/"
        onNavigate={goHome("top")}
        className="col-start-2 inline-flex items-center gap-2 justify-self-center font-display font-medium text-body"
      >
        <Icon name="tally" />
        Tally
      </Link>
      <Link
        href="/method"
        onNavigate={keepPlace}
        aria-current={pathname === "/method" ? "page" : undefined}
        className="link col-start-3 justify-self-end text-label"
      >
        Method
      </Link>
    </header>
  );
}
