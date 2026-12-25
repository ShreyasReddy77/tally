import type { DoubtReason, FieldName, Outcome, ReadReceipt, ReviewSummary } from "./api.ts";

/** One printed line of the paper. `note` is set on the last line of a doubtful field. */
export type Line = {
  field: FieldName;
  label: string;
  quantity: number | null;
  amount: number | null;
  doubt: number | null; // 1 - confidence; null when the field is not doubtful
  note: string | null;
};

export const FIELD_LABELS: Record<FieldName, string> = {
  line_items: "Items",
  subtotal: "Subtotal",
  service_charge: "Service charge",
  tax: "Tax",
  discount: "Discount",
  total: "Total",
};

export const OUTCOME_LABELS: Record<Outcome, string> = {
  "auto-approve": "Auto-approved",
  "review queue": "Review queue",
};

/** The short words of each reason, wherever no vote is told apart. */
export const REASON_WORDS: Record<DoubtReason, string> = {
  disagreement: "readers differ",
  "failed sum": "sum fails",
  malformed: "not a valid amount",
};

const rupiah = new Intl.NumberFormat("en", {
  style: "currency",
  currency: "IDR",
  currencyDisplay: "narrowSymbol",
  maximumFractionDigits: 0,
});

/** "none read" says only what the reading holds: the receipt may still print the amount. */
export const money = (amount: number | null) => (amount === null ? "none read" : rupiah.format(amount));

/** A total of twelve digits is wider than a phone's row: it may break after a comma, at a space of no width. */
export const breakableMoney = (total: number | null) => money(total).replaceAll(",", ",\u200b");

export const doubtCount = (receipt: ReadReceipt) => Object.keys(receipt.doubtful).length;

/** Every item, then the amounts that were read or are doubtful, then the total. */
export function linesOf(receipt: ReadReceipt): Line[] {
  const { fields, confidence, doubtful } = receipt;
  const line = (
    field: FieldName,
    label: string,
    amount: number | null,
    isLast = true,
    quantity: number | null = null,
  ) => {
    const reasons = doubtful[field];
    return {
      field,
      label,
      quantity,
      amount,
      doubt: reasons ? 1 - confidence[field] : null,
      note:
        reasons && isLast
          ? doubtsOf(reasons, confidence[field])
              .map((doubt) => doubt.short)
              .join(", ")
          : null,
    };
  };
  const items = fields.line_items.map((item, index) =>
    line("line_items", item.name, item.price, index === fields.line_items.length - 1, item.quantity),
  );
  const amounts = (["subtotal", "service_charge", "tax", "discount"] as const)
    .filter((field) => fields[field] !== null || doubtful[field])
    .map((field) => line(field, FIELD_LABELS[field], fields[field]));
  return [...items, ...amounts, line("total", FIELD_LABELS.total, fields.total)];
}

/** Why a person checks the receipt: each kind of doubt once, with the words its lines use. */
export function whyChecked(receipt: ReadReceipt): Doubt[] {
  const doubts = (Object.entries(receipt.doubtful) as [FieldName, DoubtReason[]][]).flatMap(([field, reasons]) =>
    doubtsOf(reasons, receipt.confidence[field]),
  );
  return [...new Map(doubts.map((doubt) => [doubt.long, doubt])).values()];
}

/** The same for a row of the review queue, in a few words. */
export function whyQueued(row: Pick<ReviewSummary, "doubtful_fields" | "near_duplicate_of">): string {
  const doubts = `${row.doubtful_fields} doubtful ${row.doubtful_fields === 1 ? "field" : "fields"}`;
  if (!row.near_duplicate_of) return doubts;
  return row.doubtful_fields > 0 ? `Near-duplicate, ${doubts}` : "Near-duplicate";
}

type Doubt = { short: string; long: string };

function doubtsOf(reasons: DoubtReason[], confidence: number): Doubt[] {
  return reasons.map((reason) => {
    if (reason === "failed sum")
      return {
        short: REASON_WORDS[reason],
        long: "These amounts do not add up. The check cannot tell where the difference comes from, so all of them are lit.",
      };
    if (reason === "malformed")
      return {
        short: REASON_WORDS[reason],
        long: "An amount is missing or below zero, or an item has no price.",
      };
    if (confidence > 0)
      return {
        short: REASON_WORDS[reason],
        long: "The two readers gave different answers. A third model voted, and two of the three agreed.",
      };
    // A malformed field is at 0 whatever the vote said, so the vote is not mentioned.
    if (reasons.includes("malformed"))
      return { short: REASON_WORDS[reason], long: "The two readers gave different answers." };
    return { short: "no two agree", long: "The two readers and the vote gave three different answers." };
  });
}
