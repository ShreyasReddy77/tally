import type { CurvePoint, DuplicateReport, SavedReport } from "./api.ts";

/** Hides how the saved counts become the shares, sentences and dots a visitor sees. */

const MOST_TENS = 7; // more printed ticks than this touch each other on a phone
// shortcut: with three dots this close in a row two names touch, give every second one the other side if a run has that
const CLOSE_DOTS = 0.05; // nearer across to the next dot than this, a threshold's name stands below its own
const CLOSE_BASELINES = 0.1; // closer than this, the names stand one under the other and get this much room below

/** At most one decimal: 98.4%, 83%. Never compare what this prints: 32 of 33 prints as 97%. */
const percent = (part: number) => `${Math.round(part * 1000) / 10}%`;

/** Null when there is nothing to take a share of. */
export const share = (count: number, of: number) => (of === 0 ? null : percent(count / of));

/** A count with its share, of the auto-approved receipts or of all: "62 of 63 (98.4%)". */
export const outOf = (count: number, of: number) =>
  of === 0 ? "none approved" : `${count} of ${of} (${share(count, of)})`;

/** Goes by the counts. A run that approved nothing has no share, so it does not reach the target. */
export const targetWord = ({ auto_approved, auto_approved_fully_correct, target }: SavedReport) =>
  auto_approved > 0 && auto_approved_fully_correct / auto_approved >= target ? "reached" : "missed";

const were = (count: number) => (count === 1 ? "was" : "were");

/** What the drawn near-duplicate counts do not say by themselves. Precision: the flags on altered copies, out of all flags. */
export function duplicateWords({ copies, same_total: pairs, repeats }: DuplicateReport) {
  const flags = copies.flagged + pairs.flagged;
  const precision = share(copies.flagged, flags);
  const areEasy = Math.min(pairs.by_items, pairs.by_photo) < pairs.pairs / 2;
  return {
    recall: `recall ${share(copies.flagged, copies.pairs)}`,
    precision:
      precision && `So ${copies.flagged} of ${flags} flags ${were(copies.flagged)} right (precision ${precision}).`,
    pairs:
      `${areEasy ? "The pairs are easy: their items" : "The items of the pairs"} alone would have flagged ` +
      `${pairs.by_items}, their photos alone ${pairs.by_photo}.`,
    repeats:
      "Some receipts really are in the dev split twice: " +
      `${repeats.flagged} of the ${repeats.pairs} ${were(repeats.flagged)} flagged.`,
  };
}

export type Mark = "right" | "wrong" | "person";

/** One mark per receipt, in groups of five: the right ones, then the wrong ones, then those sent to a person. */
export function tallyGroups(counts: Record<Mark, number>): Mark[][] {
  const marks = (["right", "wrong", "person"] as const).flatMap((mark) => Array<Mark>(counts[mark]).fill(mark));
  return Array.from({ length: Math.ceil(marks.length / 5) }, (_, group) => marks.slice(group * 5, group * 5 + 5));
}

/** A place in the plot, in percent of its width and height from the top left corner. */
type Place = { left: number; top: number };
type CurveDot = CurvePoint & Place & { chosen: boolean; nameBelow: boolean };

/** Where everything stands in the chart: across, the share approved; up, the share of those that is fully correct. */
export function chartOf(report: SavedReport) {
  const { receipts, target, threshold, accept_all, one_reader_no_checks } = report;
  const points = report.curve.filter((point) => point.auto_approved > 0);
  const across = axis(points.map((point) => point.auto_approved / receipts));
  const areClose = Math.abs(accept_all - one_reader_no_checks) < CLOSE_BASELINES * receipts;
  const lowerBaseline = Math.min(accept_all, one_reader_no_checks) / receipts;
  const up = axis([
    target,
    lowerBaseline - (areClose ? CLOSE_BASELINES : 0),
    ...points.map((point) => point.fully_correct / point.auto_approved),
  ]);
  const place = (approved: number, correct: number): Place => ({
    left: across.at(approved),
    top: 100 - up.at(correct),
  });
  return {
    across,
    up,
    curve: points.map(
      (point, index): CurveDot => ({
        ...point,
        ...place(point.auto_approved / receipts, point.fully_correct / point.auto_approved),
        chosen: point.threshold === threshold,
        nameBelow: (points[index + 1]?.auto_approved ?? Infinity) - point.auto_approved < CLOSE_DOTS * receipts,
      }),
    ),
    acceptAll: place(1, accept_all / receipts),
    oneReader: place(1, one_reader_no_checks / receipts),
    areClose,
    targetTop: 100 - up.at(target),
  };
}

/** From the ten below the lowest share to 100%, with its ticks, all in percent. */
function axis(shares: number[]) {
  const from = Math.max(Math.ceil(Math.min(1, ...shares) * 10) * 10 - 10, 0);
  const step = (100 - from) / 10 > MOST_TENS ? 20 : 10;
  const ticks = [];
  for (let tick = 100; tick >= from; tick -= step) ticks.unshift(tick);
  return { from, ticks, at: (part: number) => ((part * 100 - from) / (100 - from)) * 100 };
}
