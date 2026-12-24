import type {
  AmountField,
  AuditAction,
  Change,
  Decision,
  Doubts,
  FieldBox,
  LineItem,
  ReceiptFields,
  ReviewReceipt,
  ReviewSummary,
} from "./api.ts";
import { FIELD_LABELS, money, REASON_WORDS } from "./reading.ts";

/** The amounts in the order the paper prints them. */
export const AMOUNTS = ["subtotal", "service_charge", "tax", "discount", "total"] as const;

export const DECISION_LABELS: Record<Decision, string> = { approve: "Approved", reject: "Rejected" };
export const ACTION_LABELS: Record<AuditAction, string> = { ...DECISION_LABELS, undo: "Undone" };
export const ACTION_ICONS = { approve: "check", reject: "close", undo: "again" } as const;

/** What stands in the form: text, as typed. `place` is the item's place in Tally's reading, null for one that is not in it. */
export type DraftItem = { key: number; place: number | null; quantity: string; name: string; price: string };
export type Draft = { items: DraftItem[]; amounts: Record<AmountField, string> };

const WHOLE_AMOUNT = /^(-?)(?:Rp\.?)?\s*(-?)(\d{1,3}(?:,\d{3})+|\d{1,3}(?:\.\d{3})+|\d+)$/i;
const MAX_DIGITS = 12; // the API takes no more

/** Whole Rupiah from typed text, null when it is blank. Dots and commas only group thousands: "12.5" is refused. */
export function readAmount(text: string): number | null | "unreadable" {
  const typed = text.trim();
  if (!typed) return null;
  const [, sign, laterSign, number] = WHOLE_AMOUNT.exec(typed) ?? [];
  const digits = number?.replace(/[.,]/g, "");
  if (!digits || digits.length > MAX_DIGITS || (sign && laterSign)) return "unreadable";
  return Number(digits) * (Number(digits) && (sign || laterSign) ? -1 : 1);
}

const grouped = new Intl.NumberFormat("en");
export const showAmount = (amount: number | null) => (amount === null ? "" : grouped.format(amount));

/** The "×" tells a quantity from a number that is part of the name. */
function itemWords({ quantity, name, price }: LineItem): string {
  const count = quantity === null ? "" : `${showAmount(quantity)} × `;
  const cost = price === null ? "no price" : money(price);
  return `${count}${name.trim() || "no name"}, ${cost}`;
}

/** One line of the audit log: what was changed, what Tally read there, and what the visitor made of it. */
export function changeWords(change: Change): { label: string; old: string; new: string } {
  if (change.field !== "line_items")
    return {
      label: FIELD_LABELS[change.field],
      old: money(change.old),
      new: change.new === null ? "blank" : money(change.new),
    };
  return {
    label: change.old === null ? "Item added" : change.new === null ? "Item removed" : "Item",
    old: change.old === null ? money(null) : itemWords(change.old),
    new: change.new === null ? "removed" : itemWords(change.new),
  };
}

/** A UTC time on the visitor's own clock, with its zone. */
export const showTime = (at: string) =>
  new Date(at).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "shortOffset",
  });

const isSameName = (one: LineItem, other: LineItem) => one.name === other.name;
const isSame = (one: LineItem, other: LineItem) =>
  one.name === other.name && one.quantity === other.quantity && one.price === other.price;

export function draftOf({ read, fields }: ReviewReceipt): Draft {
  // An item nobody changed takes its own place first, then an edited one by its name.
  // shortcut: a renamed item loses its place and its box, until the API keeps the place of every item
  const places: (number | null)[] = fields.line_items.map(() => null);
  for (const matches of [isSame, isSameName])
    fields.line_items.forEach((item, key) => {
      const place = read.line_items.findIndex((other, index) => !places.includes(index) && matches(item, other));
      if (places[key] === null && place !== -1) places[key] = place;
    });
  const items = fields.line_items.map((item, key) => ({
    key,
    place: places[key] ?? null,
    quantity: showAmount(item.quantity),
    name: item.name,
    price: showAmount(item.price),
  }));
  const amounts = Object.fromEntries(AMOUNTS.map((field) => [field, showAmount(fields[field])]));
  return { items, amounts: amounts as Draft["amounts"] };
}

export function addItem(draft: Draft): Draft {
  const key = Math.max(-1, ...draft.items.map((item) => item.key)) + 1;
  return { ...draft, items: [...draft.items, { key, place: null, quantity: "", name: "", price: "" }] };
}

/** The draft as the API takes it, or null while an amount or a quantity cannot be read. */
export function fieldsOf({ items, amounts }: Draft): ReceiptFields | null {
  const numbers = AMOUNTS.map((field) => [field, readAmount(amounts[field])]);
  const line_items = items.map(({ name, quantity, price }) => ({
    name,
    quantity: readAmount(quantity),
    price: readAmount(price),
  }));
  const all = [...numbers.map(([, value]) => value), ...line_items.flatMap((item) => [item.quantity, item.price])];
  if (all.includes("unreadable")) return null;
  return { line_items, ...Object.fromEntries(numbers) } as ReceiptFields;
}

/** Why something is lit, in words. Nothing in it: not lit. `list` is about the items together. */
export type Notes = { list: string[]; items: string[][]; amounts: Record<AmountField, string[]> };

const whyUnreadable = (text: string) =>
  text.replace(/\D/g, "").length > MAX_DIGITS ? `${MAX_DIGITS} digits at most` : "whole Rupiah only, like 194,726";

/** The readers' doubt stays until the value is changed; the rest is what the last check of the sums said. */
export function notesOf(review: ReviewReceipt, draft: Draft, broken: Doubts): Notes {
  const { read, doubtful, doubtful_items } = review;
  // Where the items only fail to add up, no single one is to blame: that stands on the list as a whole.
  const differing = doubtful.line_items?.includes("disagreement") ? doubtful_items : [];
  const items = draft.items.map(({ place, name, ...typed }) => {
    const quantity = readAmount(typed.quantity);
    const price = readAmount(typed.price);
    if (quantity === "unreadable") return [whyUnreadable(typed.quantity)];
    if (price === "unreadable") return [whyUnreadable(typed.price)];
    const before = place !== null && differing.includes(place) ? read.line_items[place] : undefined;
    return [
      ...(before && isSame(before, { name, quantity, price }) ? [REASON_WORDS.disagreement] : []),
      ...(price === null && broken.line_items?.includes("malformed") ? [REASON_WORDS.malformed] : []),
    ];
  });
  const amounts = Object.fromEntries(
    AMOUNTS.map((field) => {
      const amount = readAmount(draft.amounts[field]);
      if (amount === "unreadable") return [field, [whyUnreadable(draft.amounts[field])]];
      const differs = amount === read[field] && doubtful[field]?.includes("disagreement");
      const rules = broken[field]?.map((reason) => REASON_WORDS[reason]) ?? [];
      return [field, differs ? [REASON_WORDS.disagreement, ...rules] : rules];
    }),
  );
  return {
    list: broken.line_items?.includes("failed sum") ? [REASON_WORDS["failed sum"]] : [],
    items,
    amounts: amounts as Notes["amounts"],
  };
}

/** What the rules say about the visitor's fields, when the saved verdict tells: they are still Tally's own reading. */
export function knownDoubts({ read, fields, doubtful }: ReviewReceipt): Doubts | null {
  if (JSON.stringify(read) !== JSON.stringify(fields)) return null;
  const rules = Object.entries(doubtful)
    .map(([field, reasons]) => [field, reasons.filter((reason) => reason !== "disagreement")] as const)
    .filter(([, reasons]) => reasons.length > 0);
  return Object.fromEntries(rules);
}

/** The receipt to open after this one: the next in the queue that waits, from the top again after the last. */
export function nextWaiting(queue: ReviewSummary[], receiptId: string): string | null {
  const here = queue.findIndex((row) => row.receipt_id === receiptId);
  const after = [...queue.slice(here + 1), ...queue.slice(0, Math.max(here, 0))];
  return after.find((row) => row.decision === null)?.receipt_id ?? null;
}

export type Size = { width: number; height: number };

const MAX_ZOOM = 6;
const BOX_WIDTH = 0.9; // of the pane
const BOX_HEIGHT = 0.4;

/**
 * The transform, from its middle, that brings `box` to the middle of the pane around a photo shown whole. The photo's edges
 * stay outside the pane wherever the zoomed photo is large enough.
 */
export function zoomOn(box: Omit<FieldBox, "field" | "item">, photo: Size, pane: Size) {
  const fit = Math.min(pane.width / photo.width, pane.height / photo.height);
  const shown = { width: photo.width * fit, height: photo.height * fit };
  const wanted = Math.min(
    (pane.width * BOX_WIDTH) / (box.width * shown.width),
    (pane.height * BOX_HEIGHT) / (box.height * shown.height),
  );
  const scale = Math.min(Math.max(wanted, 1), MAX_ZOOM);
  const shift = (middle: number, length: number, room: number) => {
    const slack = Math.max((length * scale - room) / 2, 0);
    return Math.min(Math.max((0.5 - middle) * length * scale, -slack), slack);
  };
  return {
    scale,
    x: shift(box.left + box.width / 2, shown.width, pane.width),
    y: shift(box.top + box.height / 2, shown.height, pane.height),
  };
}
