import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { SampleReceipt } from "./api.ts";
import { linesOf, money, whyChecked, whyQueued } from "./reading.ts";

// The saved dev run itself, so the page is checked on the readings it shows.
const saved = new Map(
  readFileSync(new URL("../../runs/dev-100.jsonl", import.meta.url), "utf-8")
    .trim()
    .split("\n")
    .map((row): [string, SampleReceipt] => {
      const { receipt_id, verdict } = JSON.parse(row);
      return [receipt_id, { ...verdict, receipt_id }];
    }),
);

function sample(id: string): SampleReceipt {
  const found = saved.get(id);
  assert.ok(found, id);
  return found;
}

const notes = (id: string) => linesOf(sample(id)).map((line) => line.note);

test("a clean receipt prints its items and total, no line lit", () => {
  assert.deepEqual(notes("dev-000"), [null, null, null, null]);
});

test("doubtful items light as one block with one note, on its last line", () => {
  const lines = linesOf(sample("dev-028"));
  assert.deepEqual(
    lines.map((line) => [line.doubt, line.note]),
    [
      [0.25, null],
      [0.25, "readers differ"],
      [null, null],
    ],
  );
});

test("a blank field is printed only when it is doubtful", () => {
  const blank = linesOf(sample("dev-095")).filter((line) => line.amount === null);
  assert.deepEqual(
    blank.map((line) => [line.label, line.note]),
    [
      ["Service charge", "sum fails"],
      ["Discount", "sum fails"],
    ],
  );
});

test("a blank amount does not claim that the receipt leaves it out", () => {
  // The photo of dev-008 prints a discount of 7,800; one reading missed it and one put it among the items.
  const discount = linesOf(sample("dev-008")).find((line) => line.field === "discount");
  assert.equal(money(discount?.amount ?? null), "none read");
});

test("each kind of doubt is explained once", () => {
  const shortWords = (id: string) => whyChecked(sample(id)).map((doubt) => doubt.short);
  assert.deepEqual(shortWords("dev-021"), ["readers differ", "sum fails"]);
  assert.deepEqual(shortWords("dev-008"), ["no two agree", "readers differ"]);
  assert.deepEqual(shortWords("dev-000"), []);
});

test("a row of the queue says why it waits: the doubtful fields, the near-duplicate or both", () => {
  const near_duplicate_of = "up-1a2b3c4d5e6f";
  assert.equal(whyQueued({ doubtful_fields: 1, near_duplicate_of: null }), "1 doubtful field");
  assert.equal(whyQueued({ doubtful_fields: 3, near_duplicate_of: null }), "3 doubtful fields");
  assert.equal(whyQueued({ doubtful_fields: 0, near_duplicate_of }), "Near-duplicate");
  assert.equal(whyQueued({ doubtful_fields: 1, near_duplicate_of }), "Near-duplicate, 1 doubtful field");
});
