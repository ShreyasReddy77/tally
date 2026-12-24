"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon } from "./icon";
import { isReceipt, keepPlace, type Landing, useStage } from "./stage";

/** The mark in the middle, the way back, and on the right the review queue, the audit log and the method. From a receipt, home comes under the falling wave. */
export function SiteHeader() {
  const stage = useStage();
  const pathname = usePathname();
  // Only the address of a receipt or of the audit log: our 404 is built once for every address, so it can hold only one way back.
  const isReview = /^\/review\/[^/%]+$/.test(pathname);
  const goHome = (landing: Landing) => (event: { preventDefault: () => void }) => {
    if (isReceipt(pathname) && stage.back(landing)) event.preventDefault();
  };
  return (
    <header className="absolute inset-x-0 top-0 z-20 grid h-16 grid-cols-3 items-center px-4 max-[22rem]:px-2.5 sm:px-8">
      {isReview ? (
        <Link
          href="/review"
          className="inline-flex items-center gap-1.5 whitespace-nowrap text-label max-[22rem]:gap-1"
        >
          <Icon name="back" />
          Review queue
        </Link>
      ) : (
        pathname !== "/" && (
          <Link href="/#samples" onNavigate={goHome("samples")} className="inline-flex items-center gap-1.5 text-label">
            <Icon name="back" />
            All samples
          </Link>
        )
      )}
      <Link
        href="/"
        onNavigate={goHome("top")}
        className="col-start-2 inline-flex items-center gap-2 justify-self-center font-display font-medium text-body"
      >
        <Icon name="tally" />
        Tally
      </Link>
      <nav className="col-start-3 flex gap-3 justify-self-end text-label sm:gap-6">
        <Link
          href="/review"
          onNavigate={keepPlace}
          aria-current={pathname === "/review" ? "page" : undefined}
          className="link"
        >
          Review
        </Link>
        {/* A phone has no room for a third link: there the way in is the button on the review queue. */}
        <Link
          href="/review/audit"
          onNavigate={keepPlace}
          aria-current={pathname === "/review/audit" ? "page" : undefined}
          className="link whitespace-nowrap max-md:hidden"
        >
          Audit log
        </Link>
        <Link
          href="/method"
          onNavigate={keepPlace}
          aria-current={pathname === "/method" ? "page" : undefined}
          className="link"
        >
          Method
        </Link>
      </nav>
    </header>
  );
}
