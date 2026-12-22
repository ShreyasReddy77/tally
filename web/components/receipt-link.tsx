"use client";

import Link from "next/link";
import type { ComponentProps } from "react";
import { useStage } from "./stage";

type Props = Omit<ComponentProps<typeof Link>, "href"> & { receiptId: string };

/** A real link to a receipt that opens it behind the wave. New tabs and browsers without WebGL just navigate. */
export function ReceiptLink({ receiptId, ...link }: Props) {
  const stage = useStage();
  return (
    <Link
      {...link}
      href={`/receipt/${receiptId}`}
      onNavigate={(event) => {
        if (stage.open(receiptId)) event.preventDefault();
      }}
    />
  );
}
