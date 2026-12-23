"use client";

import { useEffect, useState } from "react";

/** The shapes of `src/tally/api.py`. Money is whole Rupiah; null means the reading has no value there. */
export type FieldName = "line_items" | "subtotal" | "tax" | "service_charge" | "discount" | "total";
export type DoubtReason = "disagreement" | "failed sum" | "malformed";
export type Outcome = "auto-approve" | "review queue";

export type SampleSummary = {
  receipt_id: string;
  outcome: Outcome;
  total: number | null;
  doubtful_fields: number;
};

export type LineItem = { name: string; quantity: number | null; price: number | null };
export type AmountField = Exclude<FieldName, "line_items">;
export type ReceiptFields = Record<AmountField, number | null> & { line_items: LineItem[] };
export type Doubts = Partial<Record<FieldName, DoubtReason[]>>;

export type SampleReceipt = {
  receipt_id: string;
  fields: ReceiptFields;
  confidence: Record<FieldName, number>;
  doubtful: Doubts;
  outcome: Outcome;
  score: number;
  threshold: number;
  mismatched_fields: FieldName[];
};

export type Decision = "approve" | "reject";

export type ReviewSummary = {
  receipt_id: string;
  total: number | null; // the visitor's own once they saved one
  doubtful_fields: number;
  decision: Decision | null;
};

/** Where a doubtful field is printed, as shares of the photo. `item` is its place in `read.line_items`, null for an amount. */
export type FieldBox = {
  field: FieldName;
  item: number | null;
  left: number;
  top: number;
  width: number;
  height: number;
};

/** `read` is Tally's reading; `fields` is the visitor's own copy, the same until they save one. */
export type ReviewReceipt = {
  receipt_id: string;
  read: ReceiptFields;
  fields: ReceiptFields;
  doubtful: Doubts;
  doubtful_items: number[];
  boxes: FieldBox[];
  decision: Decision | null;
};

/** At one threshold: how many receipts are auto-approved, and how many of those are fully correct. */
export type CurvePoint = { threshold: number; auto_approved: number; fully_correct: number };

/** One split's result, in receipts. `target` is a share of the auto-approved, 0 to 1. */
export type SavedReport = {
  split: "dev" | "test";
  command: string;
  target: number;
  threshold: number;
  receipts: number;
  auto_approved: number;
  auto_approved_different: number;
  auto_approved_fully_correct: number;
  auto_approved_strictly_correct: number;
  accept_all: number;
  one_reader_no_checks: number;
  second_reader_no_checks: number;
  curve: CurvePoint[];
};

export const imageUrl = (receiptId: string) => `/api/samples/${encodeURIComponent(receiptId)}/image`;

type Answer<T> = { state: "loading" } | { state: "error" } | { state: "missing" } | { state: "ready"; data: T };
export type Loaded<T> = Answer<T> & { retry: () => void };

/** One sample receipt. "missing" is the API's 404. */
export const useSample = (receiptId: string): Loaded<SampleReceipt> =>
  useAnswer(`/api/samples/${encodeURIComponent(receiptId)}`, ask<SampleReceipt>);

/** Every sample with its whole reading: the list, then each receipt on it, since the list has no confidences. */
export const useSamples = (): Loaded<SampleReceipt[]> => useAnswer("/api/samples", askAll);

/** The saved reports, test before dev: the first one is the headline. Empty until one is saved. */
export const useReports = (): Loaded<SavedReport[]> => useAnswer("/api/reports", ask<SavedReport[]>);

/** Load `path`; `retry` asks again after an error. */
function useAnswer<T>(path: string, load: (path: string, signal: AbortSignal) => Promise<Answer<T>>): Loaded<T> {
  const [answer, setAnswer] = useState<Answer<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);

  // `attempt` is listed so that a retry asks again.
  useEffect(() => {
    const abort = new AbortController();
    setAnswer({ state: "loading" });
    load(path, abort.signal).then(
      (next) => setAnswer(next),
      () => abort.signal.aborted || setAnswer({ state: "error" }), // no network, or an answer that is not JSON
    );
    return () => abort.abort();
  }, [path, load, attempt]);

  return { ...answer, retry: () => setAttempt((count) => count + 1) };
}

async function ask<T>(path: string, signal: AbortSignal): Promise<Answer<T>> {
  const response = await fetch(path, { signal });
  if (response.status === 404) return { state: "missing" };
  if (!response.ok) return { state: "error" };
  return { state: "ready", data: await response.json() };
}

async function askAll(path: string, signal: AbortSignal): Promise<Answer<SampleReceipt[]>> {
  const list = await ask<SampleSummary[]>(path, signal);
  if (list.state !== "ready") return { state: "error" };
  const answers = await Promise.all(
    list.data.map(({ receipt_id }) => ask<SampleReceipt>(`${path}/${encodeURIComponent(receipt_id)}`, signal)),
  );
  const samples = answers.flatMap((answer) => (answer.state === "ready" ? [answer.data] : []));
  return samples.length === answers.length ? { state: "ready", data: samples } : { state: "error" };
}
