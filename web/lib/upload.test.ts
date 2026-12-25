import assert from "node:assert/strict";
import { afterEach, beforeEach, mock, test } from "node:test";
import type { Upload, Uploads } from "./api.ts";
import { capReached, opensAt, pillWords, readPhoto, refusalOf } from "./upload.ts";

process.env.TZ = "Asia/Kolkata"; // the visitor's clock

const TOO_LARGE = "This file is over 2 MB. Crop the photo to the receipt, or save it smaller, and try again.";
const NOT_A_PHOTO =
  "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. An iPhone's HEIC photo has to be saved as JPEG first.";
const NO_ANSWER =
  "The AI readers did not answer. Tally kept nothing of your photo. Try again later, or open a sample receipt.";
const LOST = "Tally did not answer. Try again: a photo that did arrive is not read a second time.";

test("a file over 2 MB is refused before it is sent, one of exactly 2 MB is not", () => {
  assert.equal(refusalOf({ size: 2_097_153, type: "image/jpeg" }), TOO_LARGE);
  assert.equal(refusalOf({ size: 2_097_152, type: "image/jpeg" }), null);
});

test("only JPEG, PNG and WebP are taken", () => {
  for (const type of ["image/jpeg", "image/png", "image/webp"]) assert.equal(refusalOf({ size: 9, type }), null);
  for (const type of ["image/heic", "image/gif", "application/pdf", ""])
    assert.equal(refusalOf({ size: 9, type }), NOT_A_PHOTO);
});

test("the pill counts the model calls that started", () => {
  assert.deepEqual([0, 1, 2, 3].map(pillWords), [
    "Sending",
    "Reader 1/2",
    "Reader 2/2",
    "The readers differ: a third model votes",
  ]);
});

test("the words for a cap that is used up name the cap the API sent", () => {
  assert.equal(capReached(7), "All 7 uploads of today are used.");
});

test("the cap opens again at a time on the visitor's own clock", () => {
  assert.equal(opensAt("2026-12-25T00:00:00Z"), "05:30 on 25 December");
});

// Tally's API, faked at the browser's `fetch`.
const row = (receipt_id: string, calls: number, outcome: Upload["outcome"] = null): Upload => ({
  receipt_id,
  at: "2026-12-24T10:00:00Z",
  calls,
  outcome,
  total: null,
});
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const list = (...uploads: Upload[]) =>
  json({ uploads, cap: 20, left_today: 19, opens_at: "2026-12-25T00:00:00Z" } satisfies Uploads);

let lists: (Response | "offline")[]; // the next answers of GET /api/uploads, the last one for ever
let post: Promise<Response>; // the answer of POST /api/uploads
let posts: number;

beforeEach(() => {
  mock.timers.enable({ apis: ["setTimeout"] });
  lists = [];
  posts = 0;
  mock.method(globalThis, "fetch", async (path: string, options?: RequestInit) => {
    assert.equal(path, "/api/uploads");
    options?.signal?.throwIfAborted();
    if (options?.method === "POST") {
      posts++;
      const { promise: gaveUp, reject } = Promise.withResolvers<never>();
      options.signal?.addEventListener("abort", () => reject(options.signal?.reason));
      return Promise.race([post, gaveUp]);
    }
    const next = lists.length > 1 ? lists.shift() : lists[0];
    if (!next || next === "offline") throw new TypeError("Failed to fetch");
    return next.clone();
  });
});
afterEach(() => mock.restoreAll());
afterEach(() => mock.timers.reset());

/** Let `seconds` pass, and everything that waits for them. */
async function pass(seconds: number) {
  for (let second = 0; second < seconds; second++) {
    mock.timers.tick(1000);
    await new Promise((next) => setImmediate(next));
  }
}

const photo = new Blob(["a receipt"]);
const read = (before: Upload[] = []) => {
  const seen: (number | undefined)[] = [];
  const answer = readPhoto(photo, before, (uploads, own) => {
    assert.equal(uploads.left_today, 19);
    seen.push(own?.calls);
  });
  return { answer, seen };
};

test("a photo is sent once and followed until its receipt is there", async () => {
  const sent = Promise.withResolvers<Response>();
  post = sent.promise;
  lists = [list(row("up-1", 1)), list(row("up-1", 2)), list(row("up-1", 3))];
  const { answer, seen } = read();
  await pass(3);
  sent.resolve(json(row("up-1", 3, "review queue")));
  assert.deepEqual(await answer, { receiptId: "up-1" });
  await pass(2);
  assert.deepEqual(seen, [1, 2, 3]);
  assert.equal(posts, 1);
});

test("a reading in another tab is not taken for this one", async () => {
  const sent = Promise.withResolvers<Response>();
  post = sent.promise;
  const other = row("up-other", 2);
  lists = [list(other), list(row("up-1", 1), other)];
  const { answer, seen } = read([other]);
  await pass(2);
  sent.resolve(json(row("up-1", 2, "auto-approve")));
  await answer;
  assert.deepEqual(seen, [undefined, 1]);
});

test("the same photo while it is still being read waits for that reading", async () => {
  const reading = row("up-1", 2);
  post = Promise.resolve(json(reading, 202));
  lists = [list(reading), list(row("up-1", 2, "auto-approve"))];
  const { answer, seen } = read([reading]);
  await pass(1);
  assert.deepEqual(await answer, { receiptId: "up-1" });
  assert.deepEqual(seen, [2, 2]);
});

test("a reading that fails while it is waited for ends in the words of a failed one", async () => {
  const reading = row("up-1", 1);
  post = Promise.resolve(json(reading, 202));
  lists = [list(reading), list()];
  const { answer } = read([reading]);
  await pass(1);
  assert.deepEqual(await answer, { failure: NO_ANSWER });
});

test("the API's refusals are shown in its own words", async () => {
  lists = [list()];
  for (const [status, kind] of [
    [415, "refusal"],
    [429, "refusal"],
    [503, "failure"],
  ] as const) {
    post = Promise.resolve(json({ detail: `words for ${status}` }, status));
    assert.deepEqual(await read().answer, { [kind]: `words for ${status}` });
  }
});

test("a file that Vercel itself finds too large is refused in our words", async () => {
  lists = [list()];
  post = Promise.resolve(new Response("Request Entity Too Large\nFUNCTION_PAYLOAD_TOO_LARGE", { status: 413 }));
  assert.deepEqual(await read().answer, { refusal: TOO_LARGE });
});

test("when the answer is lost, the reading that goes on is followed", async () => {
  for (const lost of [Promise.reject(new TypeError("Failed to fetch")), new Response("timeout", { status: 504 })]) {
    post = Promise.resolve(lost);
    post.catch(() => {});
    lists = [list(row("up-1", 2)), list(row("up-1", 2, "review queue"))];
    const { answer } = read();
    await pass(1);
    assert.deepEqual(await answer, { receiptId: "up-1" });
  }
});

test("when the photo never arrived, it can be sent again", async () => {
  post = Promise.resolve(json({ detail: "Something went wrong at Tally. Try again later." }, 500));
  lists = [list()];
  assert.deepEqual(await read().answer, { failure: LOST });
});

test("a connection that stays away is not waited for without end", async () => {
  post = Promise.resolve(json(row("up-1", 1), 202));
  lists = ["offline"];
  const { answer } = read();
  await pass(10);
  assert.deepEqual(await answer, { failure: LOST });
});

test("a reading that was cut off is not waited for longer than the API can take", async () => {
  const never = new Promise<Response>(() => {});
  const lost = new Response("gone", { status: 502 });
  for (const answerOfPost of [never, Promise.resolve(lost)]) {
    post = answerOfPost;
    lists = [list(row("up-1", 1))];
    let ending: unknown;
    const { answer, seen } = read();
    answer.then((reading) => {
      ending = reading;
    });
    await pass(109);
    assert.equal(ending, undefined);
    await pass(2);
    assert.deepEqual(ending, { failure: LOST });
    const asked = seen.length;
    await pass(5);
    assert.equal(seen.length, asked);
  }
});
