import assert from "node:assert/strict";
import { test } from "node:test";
import type { DuplicateReport, SavedReport } from "./api.ts";
import { chartOf, duplicateWords, outOf, share, tallyGroups, targetWord } from "./report.ts";

// A made-up run, so no number here can be mistaken for the measured one.
const madeUp: SavedReport = {
  split: "test",
  command: "made up",
  target: 0.9,
  threshold: 0.75,
  receipts: 40,
  auto_approved: 20,
  auto_approved_different: 20,
  auto_approved_fully_correct: 19,
  auto_approved_strictly_correct: 18,
  accept_all: 26,
  one_reader_no_checks: 12,
  second_reader_no_checks: 25,
  curve: [
    { threshold: 1, auto_approved: 5, fully_correct: 5 },
    { threshold: 0.75, auto_approved: 20, fully_correct: 19 },
    { threshold: 0, auto_approved: 40, fully_correct: 26 },
  ],
};

test("a share prints with one decimal, and none when it is whole", () => {
  assert.equal(share(62, 63), "98.4%");
  assert.equal(share(83, 100), "83%");
  assert.equal(outOf(59, 63), "59 of 63 (93.7%)");
});

test("32 of 33 prints as 97% and still misses a target of 97%", () => {
  const report = { ...madeUp, target: 0.97, auto_approved: 33, auto_approved_fully_correct: 32 };
  assert.equal(share(32, 33), "97%");
  assert.equal(targetWord(report), "missed");
  assert.equal(targetWord({ ...report, auto_approved: 100, auto_approved_fully_correct: 97 }), "reached");
});

test("a run that approves nothing has no share, does not reach the target and draws no dot for it", () => {
  const nothing = { ...madeUp, auto_approved: 0, auto_approved_fully_correct: 0, auto_approved_strictly_correct: 0 };
  assert.equal(share(0, 0), null);
  assert.equal(outOf(0, 0), "none approved");
  assert.equal(targetWord(nothing), "missed");
  const chart = chartOf({ ...nothing, curve: [{ threshold: 0.75, auto_approved: 0, fully_correct: 0 }] });
  assert.deepEqual(chart.curve, []);
});

test("the axes of any run start below its lowest dot and end at 100%", () => {
  const chart = chartOf(madeUp);
  const dots = [...chart.curve, chart.acceptAll, chart.oneReader];
  assert.equal(dots.length, 5);
  for (const { left, top } of dots) assert.ok(left > 0 && left <= 100 && top >= 0 && top < 100, `${left} ${top}`);
  // Lowest dots: 5 of 40 approved is 12.5%, 12 of 40 fully correct is 30%.
  assert.deepEqual([chart.across.from, chart.up.from], [10, 20]);
  assert.deepEqual(chart.oneReader, { left: 100, top: 87.5 });
});

test("the target line lies inside the axes too", () => {
  const chart = chartOf({ ...madeUp, target: 0.15 });
  assert.equal(chart.up.from, 10);
  assert.ok(chart.targetTop < 100);
});

test("two baselines close together leave room for both names under the dots", () => {
  // 26 and 25 of 40: 65% and 62.5% fully correct. The curve and the target are higher.
  const chart = chartOf({ ...madeUp, one_reader_no_checks: 25 });
  assert.ok(chart.up.from <= 52.5, `${chart.up.from}`);
  const level = chartOf({ ...madeUp, one_reader_no_checks: 26 });
  assert.ok(level.up.from <= 55, `${level.up.from}`);
});

test("baselines 10 points apart need no more room: the axis starts under the lower one as before", () => {
  // 83 and 73 of 100, as on dev.
  const apart = { ...madeUp, receipts: 100, accept_all: 83, one_reader_no_checks: 73, curve: madeUp.curve.slice(0, 1) };
  assert.equal(chartOf(apart).up.from, 70);
});

test("ticks stand at every ten, at every twenty when there would be too many for a phone", () => {
  assert.deepEqual(chartOf(madeUp).across.ticks, [20, 40, 60, 80, 100]);
  const short = { ...madeUp, one_reader_no_checks: 30, curve: madeUp.curve.slice(1) };
  assert.deepEqual(chartOf(short).up.ticks, [60, 70, 80, 90, 100]);
});

test("the dot at the saved threshold is the chosen one", () => {
  const chosen = chartOf(madeUp).curve.filter((dot) => dot.chosen);
  assert.deepEqual(
    chosen.map((dot) => dot.auto_approved),
    [20],
  );
});

test("a threshold's name stands below its dot only when the next dot is less than 5 points away", () => {
  // 80, 85 and 89 of 100 approved: 5 points apart, then 4.
  const curve = [80, 85, 89].map((approved) => ({ threshold: 0.5, auto_approved: approved, fully_correct: 70 }));
  const chart = chartOf({ ...madeUp, receipts: 100, curve });
  assert.deepEqual(
    chart.curve.map((dot) => dot.nameBelow),
    [false, true, false],
  );
});

test("the tally has one mark per receipt, in fives, the right ones first", () => {
  assert.deepEqual(tallyGroups({ right: 4, wrong: 2, person: 1 }), [
    ["right", "right", "right", "right", "wrong"],
    ["wrong", "person"],
  ]);
});

// Made up too. The totals alone flag every pair, as they do in the real counts.
const duplicates = (copies: number[], sameTotal: number[], repeats: number[]): DuplicateReport => {
  const counts = ([pairs = 0, by_items = 0, by_photo = 0, flagged = 0]: number[]) => ({
    pairs,
    by_total: pairs,
    by_items,
    by_photo,
    flagged,
  });
  return { command: "made up", copies: counts(copies), same_total: counts(sameTotal), repeats: counts(repeats) };
};

test("the near-duplicate counts get their recall, their precision and a sentence on what they show", () => {
  assert.deepEqual(duplicateWords(duplicates([40, 37, 38, 36], [30, 2, 5, 1], [2, 1, 2, 1])), {
    recall: "recall 90%",
    precision: "So 36 of 37 flags were right (precision 97.3%).",
    pairs: "The pairs are easy: their items alone would have flagged 2, their photos alone 5.",
    repeats: "Some receipts really are in the dev split twice: 1 of the 2 was flagged.",
  });
});

test("a check that flags nothing has no precision, and none is claimed", () => {
  const { recall, precision, repeats } = duplicateWords(duplicates([40, 0, 0, 0], [30, 0, 0, 0], [2, 0, 0, 0]));
  assert.equal(recall, "recall 0%");
  assert.equal(precision, null);
  assert.equal(repeats, "Some receipts really are in the dev split twice: 0 of the 2 were flagged.");
});

test("the pairs are called easy only when one condition alone tells most of them apart", () => {
  const pairs = (by_items: number, by_photo: number) =>
    duplicateWords(duplicates([40, 40, 40, 40], [30, by_items, by_photo, 0], [2, 2, 2, 2])).pairs;
  assert.match(pairs(1, 29), /^The pairs are easy: /);
  assert.match(pairs(29, 1), /^The pairs are easy: /);
  assert.equal(pairs(20, 16), "The items of the pairs alone would have flagged 20, their photos alone 16.");
});
