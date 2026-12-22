"use client";

import { useEffect, useState } from "react";

/** The shapes of `src/tally/api.py`. Money is whole Rupiah; null means the receipt does not print it. */
export type FieldName = "line_items" | "subtotal" | "tax" | "service_charge" | "discount" | "total";
export type DoubtReason = "disagreement" | "failed sum" | "malformed";
export type Outcome = "auto-approve" | "review queue";

export type SampleSummary = {
  receipt_id: string;
  outcome: Outcome;
  total: number | null;
  doubtful_fields: number;
};

export type SampleReceipt = {
  receipt_id: string;
  fields: Record<Exclude<FieldName, "line_items">, number | null> & {
    line_items: { name: string; quantity: number | null; price: number | null }[];
  };
  confidence: Record<FieldName, number>;
  doubtful: Partial<Record<FieldName, DoubtReason[]>>;
  outcome: Outcome;
  score: number;
  threshold: number;
  mismatched_fields: FieldName[];
};

export const imageUrl = (receiptId: string) => `/api/samples/${encodeURIComponent(receiptId)}/image`;

type Answer<T> = { state: "loading" } | { state: "error" } | { state: "missing" } | { state: "ready"; data: T };

/** Load one API path. `retry` asks again after an error; "missing" is the API's 404. */
export function useApi<T>(path: string): Answer<T> & { retry: () => void } {
  const [answer, setAnswer] = useState<Answer<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);

  // `attempt` is listed so that a retry asks again.
  useEffect(() => {
    const abort = new AbortController();
    setAnswer({ state: "loading" });
    ask<T>(path, abort.signal).then(
      (next) => setAnswer(next),
      () => abort.signal.aborted || setAnswer({ state: "error" }), // no network, or an answer that is not JSON
    );
    return () => abort.abort();
  }, [path, attempt]);

  return { ...answer, retry: () => setAttempt((count) => count + 1) };
}

async function ask<T>(path: string, signal: AbortSignal): Promise<Answer<T>> {
  const response = await fetch(path, { signal });
  if (response.status === 404) return { state: "missing" };
  if (!response.ok) return { state: "error" };
  return { state: "ready", data: await response.json() };
}
