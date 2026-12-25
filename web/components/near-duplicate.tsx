"use client";

import Link from "next/link";
import { useState } from "react";
import { imageUrl } from "@/lib/api";
import { Icon } from "./icon";

type Props = { receiptId: string; of: string; className?: string };

/** Why a near-duplicate waits for a person: its photo in front of the earlier one's, which is the way to that receipt. */
export function NearDuplicate({ receiptId, of, className = "" }: Props) {
  const [isGone, setIsGone] = useState(false);
  return (
    <div className={`grid gap-5 ${className}`}>
      <div className="pair-photos">
        <Link href={`/receipt/${of}`} className="pair-earlier">
          {isGone ? (
            <span className="pair-photo pair-blank">
              <Icon name="receipt" />
            </span>
          ) : (
            <img src={imageUrl(of)} alt="The earlier receipt" className="pair-photo" onError={() => setIsGone(true)} />
          )}
          <span className="pair-id">{of}</span>
        </Link>
        <img src={imageUrl(receiptId)} alt={`Receipt ${receiptId}`} className="pair-photo pair-copy" />
        <svg viewBox="0 0 300 226" className="pair-line" data-gone={isGone} aria-hidden="true">
          <path d={LINE} pathLength="1" className="curve-glow" />
          <path d={LINE} pathLength="1" className="curve-line" />
          <circle cx="80" cy="60" r="5" />
          <circle cx="206" cy="62" r="5" />
        </svg>
      </div>
      <p>
        Same total, same items and a very similar photo as the one you sent before.
        {isGone && " Its photo did not load. Uploads are kept for 7 days."}
      </p>
    </div>
  );
}

/** From photo to photo, in the shape of the home page's horizon. */
const LINE = "M80 60C106 56 112 10 143 10S180 58 206 62";
