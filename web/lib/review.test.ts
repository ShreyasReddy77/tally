import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Change, ReceiptFields, ReviewReceipt, ReviewSummary } from "./api.ts";
import {
  addItem,
  changeWords,
  type Draft,
  draftOf,
  fieldsOf,
  knownDoubts,
  nextWaiting,
  notesOf,
  readAmount,
  showAmount,
  showTime,
  zoomOn,
} from "./review.ts";

// The four receipts of the review queue, from the saved dev run. Which items stand out is what `/api/review/{id}` answers.
// dev-007 is no sample: its readers agree on every item, but the items do not add up, so the API names them all.
const DOUBTFUL_ITEMS: Record<string, number[]> = {
  "dev-007": [0, 1],
  "dev-008": [1, 2],
  "dev-021": [],
  "dev-028": [1],
  "dev-095": [],
};
const queue = new Map(
  readFileSync(new URL("../../runs/dev-100.jsonl", import.meta.url), "utf-8")
    .trim()
    .split("\n")
    .map((row) => JSON.parse(row))
    .filter(({ receipt_id }) => receipt_id in DOUBTFUL_ITEMS)
    .map(({ receipt_id, verdict }): [string, ReviewReceipt] => [
      receipt_id,
      {
        receipt_id,
        read: verdict.fields,
        fields: verdict.fields,
        doubtful: verdict.doubtful,
        doubtful_items: DOUBTFUL_ITEMS[receipt_id] ?? [],
        boxes: [],
        near_duplicate_of: null,
        decision: null,
      },
    ]),
);

function receipt(id: string, saved?: Partial<ReceiptFields>): ReviewReceipt {
  const found = queue.get(id);
  assert.ok(found, id);
  return { ...found, fields: { ...found.fields, ...saved } };
}

const withAmounts = (draft: Draft, amounts: Partial<Draft["amounts"]>): Draft => ({
  ...draft,
  amounts: { ...draft.amounts, ...amounts },
});

test("an amount is read the way a receipt prints it", () => {
  const read = ["194,726", "194.726", "Rp 194726", " -7,800 ", "-Rp 7,800", "Rp -7,800", "0", ""].map(readAmount);
  assert.deepEqual(read, [194726, 194726, 194726, -7800, -7800, -7800, 0, null]);
});

test("an amount that is not whole Rupiah, not a number or over 12 digits is refused", () => {
  for (const text of ["12.5", "abc", "1,23", "194,726.50", "1.234,567", "--5", "-", "1234567890123"])
    assert.equal(readAmount(text), "unreadable", text);
});

test("an amount shows as the receipt page prints it, and reads back as itself", () => {
  assert.equal(showAmount(194726), "194,726");
  assert.equal(showAmount(-7800), "-7,800");
  assert.equal(showAmount(null), "");
});

test("a draft nobody touched sends back the fields it was made from", () => {
  for (const id of Object.keys(DOUBTFUL_ITEMS))
    assert.deepEqual(fieldsOf(draftOf(receipt(id))), receipt(id).fields, id);
});

test("a draft with an unreadable amount or quantity has no fields to send", () => {
  const draft = draftOf(receipt("dev-028"));
  assert.equal(fieldsOf(withAmounts(draft, { tax: "12.5" })), null);
  assert.equal(fieldsOf({ ...draft, items: draft.items.map((item) => ({ ...item, quantity: "two" })) }), null);
});

test("only the items the readers differ on are lit, not their neighbours", () => {
  const review = receipt("dev-008");
  const notes = notesOf(review, draftOf(review), {});
  assert.deepEqual(notes.items, [[], ["readers differ"], ["readers differ"]]);
  assert.deepEqual(notes.list, []);
  assert.deepEqual(notes.amounts.discount, ["readers differ"]);
  assert.deepEqual(notes.amounts.total, []);
});

test("items the readers agree on are lit by the failed sum alone, and go out with it", () => {
  const review = receipt("dev-007");
  assert.deepEqual(review.doubtful.line_items, ["failed sum"]);
  const lit = notesOf(review, draftOf(review), knownDoubts(review) ?? {});
  assert.deepEqual([lit.list, lit.items], [["sum fails"], [[], []]]);
  const settled = notesOf(review, draftOf(review), {});
  assert.deepEqual([settled.list, settled.items], [[], [[], []]]);
});

test("clearing the discount of dev-021 puts out every failed sum, and the readers' doubt on the discount", () => {
  const review = receipt("dev-021");
  const known = knownDoubts(review) ?? {};
  const lit = ({ amounts }: ReturnType<typeof notesOf>) => Object.entries(amounts).filter(([, notes]) => notes.length);
  assert.deepEqual(lit(notesOf(review, draftOf(review), known)), [
    ["subtotal", ["readers differ", "sum fails"]],
    ["service_charge", ["sum fails"]],
    ["tax", ["sum fails"]],
    ["discount", ["readers differ", "sum fails"]],
    ["total", ["sum fails"]],
  ]);
  const cleared = withAmounts(draftOf(review), { discount: "" });
  assert.deepEqual(lit(notesOf(review, cleared, {})), [["subtotal", ["readers differ"]]]);
});

test("a corrected item goes out, and lights again when the correction is taken back", () => {
  const review = receipt("dev-028");
  const draft = draftOf(review);
  const priced = (price: string) => ({
    ...draft,
    items: draft.items.map((item, index) => (index === 1 ? { ...item, price } : item)),
  });
  assert.deepEqual(notesOf(review, priced("11,000"), {}).items, [[], []]);
  assert.deepEqual(notesOf(review, priced("10.000"), {}).items, [[], ["readers differ"]]);
  const counted = { ...draft, items: draft.items.map((item) => ({ ...item, quantity: "7" })) };
  assert.deepEqual(notesOf(review, counted, {}).items, [[], []]);
});

test("after an undo the doubt stays with its own item, wherever it now stands", () => {
  // Saved with the first item removed and one added: "MIKA KECIL" was the third and is now the second.
  const [, amount, mika] = receipt("dev-008").read.line_items;
  assert.ok(amount && mika);
  const review = receipt("dev-008", { line_items: [{ ...amount, name: "DISC" }, mika, { ...mika, name: "BAG" }] });
  const draft = draftOf(review);
  assert.deepEqual(
    draft.items.map((item) => item.place),
    [null, 2, null],
  );
  assert.deepEqual(notesOf(review, draft, {}).items, [[], ["readers differ"], []]);
});

test("after an undo an edited item keeps its place, and so its box, while its name is the same", () => {
  const [talam, amount, mika] = receipt("dev-008").read.line_items;
  assert.ok(talam && amount && mika);
  const review = receipt("dev-008", { line_items: [{ ...mika, price: 500 }, { ...talam, quantity: 2 }, amount] });
  const draft = draftOf(review);
  assert.deepEqual(
    draft.items.map((item) => item.place),
    [2, 0, 1],
  );
  assert.deepEqual(notesOf(review, draft, {}).items, [[], [], ["readers differ"]]);
});

test("an untouched item takes its own place before an edited one of the same name", () => {
  const [bread] = receipt("dev-028").read.line_items;
  assert.ok(bread);
  const read = { ...receipt("dev-028").read, line_items: [bread, { ...bread, price: 1 }] };
  const fields = { ...read, line_items: [{ ...bread, price: 2 }, bread] };
  assert.deepEqual(
    draftOf({ ...receipt("dev-028"), read, fields }).items.map((item) => item.place),
    [1, 0],
  );
});

test("two equal items keep a place each", () => {
  const [bread] = receipt("dev-028").read.line_items;
  assert.ok(bread);
  const twice = { ...receipt("dev-028").read, line_items: [bread, bread] };
  const draft = draftOf({ ...receipt("dev-028"), read: twice, fields: twice });
  assert.deepEqual(
    draft.items.map((item) => item.place),
    [0, 1],
  );
});

test("an added item is lit for its missing price, the failed sum on the list as a whole", () => {
  const review = receipt("dev-028");
  const draft = addItem(draftOf(review));
  assert.equal(new Set(draft.items.map((item) => item.key)).size, 3);
  const notes = notesOf(review, draft, { line_items: ["malformed", "failed sum"], total: ["failed sum"] });
  assert.deepEqual(notes.items, [[], ["readers differ"], ["not a valid amount"]]);
  assert.deepEqual(notes.list, ["sum fails"]);
});

test("an unreadable amount says how to write it, in place of any other reason", () => {
  const review = receipt("dev-021");
  const notes = notesOf(review, withAmounts(draftOf(review), { tax: "12.5" }), { tax: ["failed sum"] });
  assert.deepEqual(notes.amounts.tax, ["whole Rupiah only, like 194,726"]);
  const long = notesOf(review, withAmounts(draftOf(review), { tax: "1,234,567,890,123" }), {});
  assert.deepEqual(long.amounts.tax, ["12 digits at most"]);
});

test("the saved verdict stands in for the first check only while nothing was edited", () => {
  assert.deepEqual(knownDoubts(receipt("dev-008")), {});
  assert.deepEqual(knownDoubts(receipt("dev-095"))?.total, ["failed sum"]);
  assert.equal(knownDoubts(receipt("dev-021", { discount: null })), null);
});

test("the next receipt is the next one still waiting, from the top again after the last", () => {
  const waiting = (receipt_id: string, decision: ReviewSummary["decision"] = null): ReviewSummary => ({
    receipt_id,
    total: 1,
    doubtful_fields: 1,
    near_duplicate_of: null,
    decision,
  });
  const rows = [waiting("dev-008"), waiting("dev-021", "reject"), waiting("dev-028"), waiting("dev-095")];
  assert.equal(nextWaiting(rows, "dev-008"), "dev-028");
  assert.equal(nextWaiting(rows, "dev-095"), "dev-008");
  assert.equal(nextWaiting([waiting("dev-008")], "dev-008"), null);
});

test("a change is written with its old and new value", () => {
  // The first four and AMOUNT to KOPI are what the audit log gave on the real samples (learn/plans/slice-07.md).
  const [, amount, mika] = receipt("dev-008").read.line_items;
  assert.ok(amount && mika);
  const kopi = { name: "KOPI", quantity: 1, price: 5000 };
  const written = (change: Change) =>
    Object.values(changeWords(change)).map((words) => words.replaceAll("\u00a0", " "));
  const table: [Change, string[]][] = [
    [{ field: "discount", old: 34363, new: null }, ["Discount", "Rp 34,363", "blank"]],
    [
      { field: "line_items", old: mika, new: { ...mika, quantity: 2 } },
      ["Item", "1 × MIKA KECIL, Rp 0", "2 × MIKA KECIL, Rp 0"],
    ],
    [{ field: "line_items", old: null, new: kopi }, ["Item added", "none read", "1 × KOPI, Rp 5,000"]],
    [{ field: "line_items", old: amount, new: null }, ["Item removed", "AMOUNT, -Rp 7,800", "removed"]],
    [{ field: "line_items", old: amount, new: kopi }, ["Item", "AMOUNT, -Rp 7,800", "1 × KOPI, Rp 5,000"]],
    [{ field: "total", old: 32000, new: 25000 }, ["Total", "Rp 32,000", "Rp 25,000"]],
    [{ field: "tax", old: null, new: 0 }, ["Tax", "none read", "Rp 0"]],
    [
      { field: "line_items", old: null, new: { name: " ", quantity: null, price: null } },
      ["Item added", "none read", "no name, no price"],
    ],
    [
      { field: "line_items", old: null, new: { ...kopi, quantity: 1200 } },
      ["Item added", "none read", "1,200 × KOPI, Rp 5,000"],
    ],
    [
      { field: "line_items", old: { ...kopi, name: "2 KOPI", quantity: null }, new: { ...kopi, quantity: 2 } },
      ["Item", "2 KOPI, Rp 5,000", "2 × KOPI, Rp 5,000"],
    ],
  ];
  for (const [change, words] of table) assert.deepEqual(written(change), words);
});

test("a time is shown on the visitor's own clock, with its zone", () => {
  const zone = process.env.TZ;
  try {
    process.env.TZ = "Asia/Jakarta";
    assert.equal(showTime("2026-12-24T17:30:00Z"), "25 Dec 2026, 00:30 GMT+7");
    process.env.TZ = "Asia/Kolkata";
    assert.equal(showTime("2026-12-24T09:24:47.214223Z"), "24 Dec 2026, 14:54 GMT+5:30");
  } finally {
    if (zone === undefined) delete process.env.TZ;
    else process.env.TZ = zone;
  }
});

test("the photo zooms until the box nearly fills the pane, with the box in the middle", () => {
  const size = { width: 100, height: 200 };
  const box = { left: 0.25, top: 0.5, width: 0.5, height: 0.02 };
  const { scale, x, y } = zoomOn(box, size, size);
  assert.deepEqual(
    [scale, x, y].map((value) => Number(value.toFixed(3))),
    [1.8, 0, -3.6],
  );
});

test("the zoom stops at the photo's edge, and never makes it smaller than the pane shows it", () => {
  const size = { width: 100, height: 200 };
  const corner = zoomOn({ left: 0, top: 0, width: 0.5, height: 0.02 }, size, size);
  assert.deepEqual([corner.x, corner.y], [40, 80]);
  assert.equal(zoomOn({ left: 0, top: 0, width: 1, height: 0.02 }, size, size).scale, 1);
});

test("a photo narrower than its pane stays in the middle until it is wider than the pane", () => {
  // 50 x 200 in a pane of 400 x 200: a box half as wide is 25, so filling 360 asks for 14 times; 6 is the most.
  const { scale, x } = zoomOn(
    { left: 0, top: 0.4, width: 0.5, height: 0.01 },
    { width: 50, height: 200 },
    { width: 400, height: 200 },
  );
  assert.deepEqual([scale, x], [6, 0]);
});
