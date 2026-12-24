"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { wayBack } from "@/lib/api";
import { Icon } from "./icon";
import { isReceipt, keepPlace, type Landing, useStage } from "./stage";

/** The mark in the middle, the way back, and on the right the other pages. From a receipt, home comes under the falling wave. */
export function SiteHeader() {
  const stage = useStage();
  const pathname = usePathname();
  // Only the address of a receipt or of the audit log: our 404 is built once for every address, so it can hold only one way back.
  const isReview = /^\/review\/[^/%]+$/.test(pathname);
  const back = wayBack(isReceipt(pathname) ? pathname.slice("/receipt/".length) : "");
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
          <Link
            href={back.href}
            onNavigate={back.href === "/#samples" ? goHome("samples") : undefined}
            className="inline-flex items-center gap-1.5 whitespace-nowrap text-label max-[22rem]:gap-1"
          >
            <Icon name="back" />
            {back.words}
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
          href="/upload"
          onNavigate={keepPlace}
          aria-current={pathname === "/upload" ? "page" : undefined}
          className="link max-md:hidden"
        >
          Upload
        </Link>
        <Link
          href="/review"
          onNavigate={keepPlace}
          aria-current={pathname === "/review" ? "page" : undefined}
          className="link"
        >
          Review
        </Link>
        {/* A narrow screen has no room for Upload and this one: there the ways in are the buttons under the samples and on the review queue. */}
        <Link
          href="/review/audit"
          onNavigate={keepPlace}
          aria-current={pathname === "/review/audit" ? "page" : undefined}
          className="link whitespace-nowrap max-lg:hidden"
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
