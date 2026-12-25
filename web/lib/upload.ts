import type { Upload, Uploads } from "./api.ts";

/** Hides one upload's way from the visitor's file to a receipt they can open, and every way it can end. */

export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 2 * 1024 * 1024; // the API's own limit
/** As in `upload.py`, which makes every photo this small anyway. */
const MAX_SIDE = 2000;
const JPEG_QUALITY = 0.9;

/** The same words as in `api.py` and `upload.py`, for what the page finds out by itself. */
const TOO_LARGE = "This file is over 2 MB. Crop the photo to the receipt, or save it smaller, and try again.";
export const NOT_A_PHOTO =
  "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. An iPhone's HEIC photo has to be saved as JPEG first.";
export const capReached = (cap: number) => `All ${cap} uploads of today are used.`;
/** A reading that ended with no result. Not "kept nothing": one that was killed leaves its photo until the nightly clean-up. */
const NO_RESULT = "The AI readers did not finish. Try again later, or open a sample receipt.";
export const LOST = "Tally did not answer. Try again: a photo that did arrive is not read a second time.";

/** Why this file is not worth sending, null when it is. */
export function refusalOf({ type }: { type: string }): string | null {
  return PHOTO_TYPES.includes(type) ? null : NOT_A_PHOTO;
}

/** The size of a photo once its longest side is `MAX_SIDE` or less. */
export function smallerSize({ width, height }: { width: number; height: number }) {
  const scale = Math.min(MAX_SIDE / Math.max(width, height), 1);
  const scaled = (side: number) => Math.max(Math.round(side * scale), 1);
  return { width: scaled(width), height: scaled(height) };
}

/** The file as it is up to 2 MB. A larger one is drawn again as a smaller JPEG, upright and on white, or refused. */
export async function fitted(file: Blob): Promise<Blob | { refusal: string }> {
  if (file.size <= MAX_BYTES) return file;
  try {
    const photo = await createImageBitmap(file).catch(() => null); // turned upright by the browser
    if (!photo) return { refusal: NOT_A_PHOTO };
    const { width, height } = smallerSize(photo);
    const canvas = new OffscreenCanvas(width, height);
    // Not on the graphics card, so that the same file gives the same bytes: the API knows a repeat by its hash.
    // shortcut: another browser may give other bytes, so there the photo is read again, send the file's own hash if that matters
    const pen = canvas.getContext("2d", { willReadFrequently: true });
    if (!pen) return { refusal: TOO_LARGE };
    pen.fillStyle = "white";
    pen.fillRect(0, 0, width, height);
    pen.imageSmoothingQuality = "high";
    pen.drawImage(photo, 0, 0, width, height);
    photo.close();
    const smaller = await canvas.convertToBlob({ type: "image/jpeg", quality: JPEG_QUALITY });
    return smaller.size <= MAX_BYTES ? smaller : { refusal: TOO_LARGE };
  } catch {
    return { refusal: TOO_LARGE }; // a good photo that this browser cannot make smaller
  }
}

/** What the pill says once `calls` models were asked. */
export function pillWords(calls: number): string {
  if (calls === 0) return "Sending";
  return calls > 2 ? "The readers differ: a third model votes" : `Reader ${calls}/2`;
}

/** When the cap opens again, on the visitor's own clock: "05:30 on 25 December". */
export function opensAt(at: string): string {
  const time = new Date(at);
  const clock = time.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${clock} on ${time.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
}

/** `refusal`: this photo will not be read. `failure`: the same photo can be sent again. */
export type Reading = { receiptId: string } | { refusal: string } | { failure: string };

const POLL_MS = 1000;
const MOST_MISSES = 5; // lists in a row that did not come, before the page stops waiting for them
/** The API gives its readers 100 seconds (`VISITOR_SECONDS` in `llm.py`). These start before the photo is sent. */
const GIVE_UP_MS = 110_000;
export const nextPoll = () => new Promise<void>((next) => setTimeout(next, POLL_MS));

/** The visitor's uploads as they are now, null when the answer did not come. */
export async function askUploads(signal?: AbortSignal): Promise<Uploads | null> {
  try {
    const response = await fetch("/api/uploads", { signal });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

/**
 * Send the photo and follow it to its receipt. `before` are the uploads the page knew already. `onUploads` gets each newer list,
 * and in it this photo's own row once it is there. After `GIVE_UP_MS` it stops waiting, whatever it waits for.
 */
export async function readPhoto(
  photo: Blob,
  before: Upload[],
  onUploads: (uploads: Uploads, own: Upload | undefined) => void,
): Promise<Reading> {
  const patience = new AbortController();
  const { signal } = patience;
  setTimeout(() => patience.abort(), GIVE_UP_MS);
  let own: string | undefined;
  const look = async () => {
    const list = await askUploads(signal);
    if (!list) return null;
    // Until the photo's own answer names its row, that is the one the page did not know.
    own ??= list.uploads.find((row) => !before.some((known) => known.receipt_id === row.receipt_id))?.receipt_id;
    const row = list.uploads.find((upload) => upload.receipt_id === own);
    onUploads(list, row);
    return { row };
  };

  let isSending = true;
  const watch = async () => {
    for (await nextPoll(); isSending; await nextPoll()) await look();
  };
  watch();
  const sent = await send(photo, signal);
  isSending = false;

  if (typeof sent === "object" && !("receipt_id" in sent)) {
    await look(); // the reading may have used one of today's
    return sent;
  }
  if (sent !== "lost") {
    own = sent.receipt_id;
    if (sent.outcome) return { receiptId: own };
  }
  // Still being read, or its answer was lost on the way. A reading that fails takes its row away.
  for (let misses = 0; misses < MOST_MISSES && !signal.aborted; await nextPoll()) {
    const seen = await look();
    if (!seen) misses++;
    else if (!seen.row) return { failure: own ? NO_RESULT : LOST };
    else if (seen.row.outcome) return { receiptId: seen.row.receipt_id };
    else misses = 0;
  }
  return { failure: LOST };
}

async function send(
  photo: Blob,
  signal: AbortSignal,
): Promise<Upload | { refusal: string } | { failure: string } | "lost"> {
  try {
    const response = await fetch("/api/uploads", { method: "POST", body: photo, signal });
    if (response.ok) return await response.json();
    if (response.status === 413) return { refusal: TOO_LARGE }; // Vercel's own 413 comes without our words
    const { detail }: { detail: string } = await response.json();
    if (response.status === 503) return { failure: detail };
    return response.status < 500 ? { refusal: detail } : "lost";
  } catch {
    return "lost"; // no network, no patience left, or an answer that is not JSON: the photo may have arrived all the same
  }
}
