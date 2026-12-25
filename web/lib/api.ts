"use client";

import { useCallback, useEffect, useState } from "react";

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

export type ReadReceipt = {
  receipt_id: string;
  fields: ReceiptFields;
  confidence: Record<FieldName, number>;
  doubtful: Doubts;
  outcome: Outcome;
  score: number;
  threshold: number;
  mismatched_fields?: FieldName[]; // against CORD's label, which an upload does not have
  near_duplicate_of?: string | null; // the visitor's earlier upload it repeats, which a sample does not have
};
export type SampleReceipt = ReadReceipt & { mismatched_fields: FieldName[] };

/** One of the visitor's uploads. Without an outcome it is still being read. */
export type Upload = {
  receipt_id: string;
  at: string; // UTC, ISO 8601
  calls: number; // model calls started
  outcome: Outcome | null;
  total: number | null;
  near_duplicate_of: string | null;
};

/** All visitors share the daily cap: `cap` uploads, of which `left_today` are left until `opens_at`. */
export type Uploads = { uploads: Upload[]; cap: number; left_today: number; opens_at: string };

export type Decision = "approve" | "reject";

export type ReviewSummary = {
  receipt_id: string;
  total: number | null; // the visitor's own once they saved one
  doubtful_fields: number;
  near_duplicate_of: string | null; // null for every sample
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
  near_duplicate_of: string | null; // null for every sample
  decision: Decision | null;
};

export type AuditAction = Decision | "undo";

/** One value the visitor changed in Tally's reading. An added item has no old value, a removed one no new value. */
export type Change =
  | { field: "line_items"; old: LineItem | null; new: LineItem | null }
  | { field: AmountField; old: number | null; new: number | null };

export type AuditEvent = {
  receipt_id: string;
  action: AuditAction;
  changes: Change[];
  at: string; // UTC, ISO 8601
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

/** Of one set of receipt pairs: how many each condition of the near-duplicate check would flag alone, and all three. */
export type DuplicateCounts = { pairs: number; by_total: number; by_items: number; by_photo: number; flagged: number };

/** How well the near-duplicate check did, on receipts of the dev split. */
export type DuplicateReport = {
  command: string;
  copies: DuplicateCounts; // a receipt and its altered copy
  same_total: DuplicateCounts; // two different receipts with the same total
  repeats: DuplicateCounts; // two photos of one receipt that CORD v2 itself holds
};

/** Uploads and samples have the same pages. Their ids tell them apart. */
export const isUpload = (receiptId: string) => receiptId.startsWith("up-");

/** The page a receipt was opened from: the visitor's uploads or the samples. */
export const wayBack = (receiptId: string) =>
  isUpload(receiptId)
    ? { href: "/upload#your-uploads", words: "Your uploads" }
    : { href: "/#samples", words: "All samples" };

const receiptUrl = (receiptId: string) =>
  `/api/${isUpload(receiptId) ? "uploads" : "samples"}/${encodeURIComponent(receiptId)}`;
export const imageUrl = (receiptId: string) => `${receiptUrl(receiptId)}/image`;

type Answer<T> = { state: "loading" } | { state: "error" } | { state: "missing" } | { state: "ready"; data: T };
/** `update` puts a newer answer in the place of this one. */
export type Loaded<T> = Answer<T> & { retry: () => void; update: (data: T) => void };

/** One receipt that Tally read, a sample or the visitor's own upload. "missing" is the API's 404. */
export const useReceipt = (receiptId: string): Loaded<ReadReceipt> =>
  useAnswer(receiptUrl(receiptId), ask<ReadReceipt>);

/** Every sample with its whole reading: the list, then each receipt on it, since the list has no confidences. */
export const useSamples = (): Loaded<SampleReceipt[]> => useAnswer("/api/samples", askAll);

/** The visitor's uploads and what is left of today's cap. The answer brings the cookie that a photo is sent with. */
export const useUploads = (): Loaded<Uploads> => useAnswerOnReturn("/api/uploads", ask<Uploads>);

/** The saved reports, test before dev: the first one is the headline. Empty until one is saved. */
export const useReports = (): Loaded<SavedReport[]> => useAnswer("/api/reports", ask<SavedReport[]>);

/** The measured near-duplicate check. "missing" until it is saved. */
export const useDuplicates = (): Loaded<DuplicateReport> => useAnswer("/api/duplicates", ask<DuplicateReport>);

/** The visitor's review queue, the decided receipts included. */
export const useReviewQueue = (): Loaded<ReviewSummary[]> => useAnswerOnReturn("/api/review", ask<ReviewSummary[]>);

/** Everything this visitor approved, rejected or undid, newest first. */
export const useAuditLog = (): Loaded<AuditEvent[]> => useAnswerOnReturn("/api/review/audit", ask<AuditEvent[]>);

/** One receipt of the review queue. "missing" is the API's 404. */
export const useReview = (receiptId: string): Loaded<ReviewReceipt> =>
  useAnswer(reviewUrl(receiptId), ask<ReviewReceipt>);

const reviewUrl = (receiptId: string) => `/api/review/${encodeURIComponent(receiptId)}`;

/** Why the API did not save, in words for the visitor. `isStale`: the receipt was decided or undone somewhere else. */
export type Refusal = { reason: string; isStale: boolean };

/** Approve or reject with the visitor's fields. Null when it is saved. */
export const decide = (receiptId: string, decision: Decision, fields: ReceiptFields) =>
  save(`${reviewUrl(receiptId)}/decision`, { decision, fields });

/** Put a decided receipt back in the visitor's queue. Null when it is saved. */
export const undo = (receiptId: string) => save(`${reviewUrl(receiptId)}/undo`);

async function save(path: string, body?: object): Promise<Refusal | null> {
  const notSaved = { reason: "That was not saved. Nothing is lost: try again.", isStale: false };
  try {
    const response = await post(path, body);
    if (response.ok) return null;
    if (response.status >= 500) return notSaved;
    const { detail }: { detail: string } = await response.json();
    return { reason: detail, isStale: response.status === 409 };
  } catch {
    return notSaved; // no network, or an answer that is not JSON
  }
}

const post = (path: string, body?: object, signal?: AbortSignal) =>
  fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
    signal,
  });

const TYPING_PAUSE_MS = 250;

export type SumCheck = {
  /** What the last answer said. It stays while the next one is on its way. */
  doubts: Doubts;
  state: "checking" | "failed" | "done";
  retry: () => void;
};

/**
 * The validation rules on a draft, run by the API once the visitor stops typing. `fields` is null while the draft cannot be
 * sent; `known` is what the rules say about the first one, when that is known already. An answer to an older draft is dropped.
 */
export function useSumCheck(fields: ReceiptFields | null, known: Doubts | null): SumCheck {
  const draft = fields && JSON.stringify(fields);
  const [answer, setAnswer] = useState({ draft: known && draft, doubts: known ?? {} });
  const [failed, setFailed] = useState<string | null>(null);
  const isAnswered = draft === answer.draft;

  useEffect(() => {
    if (draft === null || isAnswered || failed === draft) return;
    const abort = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await post("/api/review/check", JSON.parse(draft), abort.signal);
        if (!response.ok) throw new Error(`The check answered ${response.status}`);
        setAnswer({ draft, doubts: await response.json() });
      } catch {
        if (!abort.signal.aborted) setFailed(draft);
      }
    }, TYPING_PAUSE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [draft, isAnswered, failed]);

  const state = isAnswered ? "done" : failed === draft && draft !== null ? "failed" : "checking";
  return { doubts: answer.doubts, state, retry: () => setFailed(null) };
}

const MOST_WAIT_MS = 30_000;

/** Load `path`; `retry` asks again. No answer after `MOST_WAIT_MS` is an error. */
function useAnswer<T>(path: string, load: (path: string, signal: AbortSignal) => Promise<Answer<T>>): Loaded<T> {
  const [answer, setAnswer] = useState<Answer<T>>({ state: "loading" });
  const [attempt, setAttempt] = useState(0);

  // `attempt` is listed so that a retry asks again.
  useEffect(() => {
    const abort = new AbortController();
    setAnswer({ state: "loading" });
    const late = setTimeout(() => {
      abort.abort();
      setAnswer({ state: "error" });
    }, MOST_WAIT_MS);
    load(path, abort.signal)
      .then(
        (next) => setAnswer(next),
        () => abort.signal.aborted || setAnswer({ state: "error" }), // no network, or an answer that is not JSON
      )
      .finally(() => clearTimeout(late));
    return () => {
      clearTimeout(late);
      abort.abort();
    };
  }, [path, load, attempt]);

  const update = useCallback((data: T) => setAnswer({ state: "ready", data }), []);
  return { ...answer, retry: () => setAttempt((count) => count + 1), update };
}

/**
 * The same, asked again when the browser's Back brings the page back as it was left: the visitor may have decided something
 * since. Not for a receipt: its form would lose what was typed.
 */
function useAnswerOnReturn<T>(...asked: Parameters<typeof useAnswer<T>>): Loaded<T> {
  const answer = useAnswer(...asked);
  const { retry } = answer;
  useEffect(() => {
    const onShow = (event: PageTransitionEvent) => event.persisted && retry();
    window.addEventListener("pageshow", onShow);
    return () => window.removeEventListener("pageshow", onShow);
  }, [retry]);
  return answer;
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
