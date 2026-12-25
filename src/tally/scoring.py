"""The report on a saved run: reader rates, the auto-approved set, the curve, both baselines, failures by type.

A line item is scored against its label a little looser than the frozen comparison that readers are held to (T12): a name
one letter off counts as the same, and a blank quantity as 1.
"""

from collections import Counter
from collections.abc import Callable
from itertools import combinations
from operator import eq
from os.path import commonprefix

from tally.duplicates import points_apart, similar_photos
from tally.matching import Mismatch, mismatches, normalise_text
from tally.reader import FLASH_LITE_READER, HAIKU_READER, READERS
from tally.receipt import CurvePoint, EvalRecord, LineItem, Receipt, ReceiptFields, RunCounts

TARGET_FULLY_CORRECT = 0.97  # of the auto-approved receipts, the written rule's target (T1)


class Report(RunCounts):
    """A saved run scored against the labels: the counts a visitor sees, and what tuning needs beside them."""

    fully_correct_by_reader: dict[str, int]  # each reader's own fields, an off-shape answer counts as wrong
    failures: dict[str, int]  # Tally's mismatches counted by failure type
    mismatches: dict[str, list[Mismatch]]  # receipt id -> Tally's mismatches, for reading every failure (M4)


def label_mismatches(read: ReceiptFields, label: ReceiptFields) -> list[Mismatch]:
    """Every scored field the reading got wrong against the label, by the scoring rules (T12). Empty: fully correct."""
    paired: list[LineItem] = []
    left_read, left_label = list(read.line_items), list(label.line_items)
    # shortcut: pairs greedily (equal names first), so a chain of near names at one price can score a receipt too low,
    # never too high; find the best pairing when a saved run shows one.
    for same_name in (eq, _one_letter_off):
        for item in list(left_read):
            match = next((other for other in left_label if _same_item(item, other, same_name)), None)
            if match:
                left_read.remove(item)
                left_label.remove(match)
                paired.append(match)
    return mismatches(read.model_copy(update={"line_items": paired + left_read}), label)


def _same_item(read: LineItem, label: LineItem, same_name: Callable[[str, str], bool]) -> bool:
    quantities = [1 if item.quantity is None else item.quantity for item in (read, label)]
    return (
        same_name(normalise_text(read.name), normalise_text(label.name))
        and quantities[0] == quantities[1]
        and read.price == label.price
    )


def _one_letter_off(first: str, second: str) -> bool:
    """One letter added, dropped or changed, never a digit: "Tea 5" and "Tea 50" are different items."""
    shorter, longer = sorted((first, second), key=len)
    start = len(commonprefix([shorter, longer]))
    rest = shorter[start:] if len(shorter) < len(longer) else shorter[start + 1 :]
    return rest == longer[start + 1 :] and _digits(first) == _digits(second)


def _digits(name: str) -> list[str]:
    return [character for character in name if character.isdigit()]


def repeats(receipts: list[Receipt]) -> dict[str, str]:
    """The receipts that are in the split again: each later id to the first one with an equal label and a similar photo.

    Two real receipts can have equal items and amounts, so the label alone does not tell.
    """
    first_ids: dict[str, str] = {}
    for first, later in combinations(receipts, 2):
        if first.label == later.label and similar_photos(points_apart(first.image, later.image)):
            first_ids.setdefault(later.id, first.id)
    return first_ids


def score_run(records: list[EvalRecord], labels: dict[str, ReceiptFields], repeated: dict[str, str]) -> Report:
    """Score saved records against the labels: reader rates, the auto-approved set, the curve and both baselines.

    `repeated` is what `repeats` found in the split: a receipt and its repeat count once as different.
    """
    found = {
        record.receipt_id: label_mismatches(record.verdict.fields, labels[record.receipt_id]) for record in records
    }
    correct = {receipt_id for receipt_id, wrong in found.items() if not wrong}

    def reader_correct(model: str) -> int:
        readings = [(record.verdict.readings[model], labels[record.receipt_id]) for record in records]
        return sum(1 for read, label in readings if read is not None and not label_mismatches(read, label))

    def approved_point(threshold: float) -> CurvePoint:
        approved = [record.receipt_id for record in records if record.verdict.score >= threshold]
        return CurvePoint(threshold=threshold, auto_approved=len(approved), fully_correct=len(correct & set(approved)))

    auto_approved = {record.receipt_id for record in records if record.verdict.outcome == "auto-approve"}
    strictly_correct = {
        record.receipt_id for record in records if not mismatches(record.verdict.fields, labels[record.receipt_id])
    }
    return Report(
        receipts=len(records),
        fully_correct_by_reader={model: reader_correct(model) for model in READERS},
        auto_approved=len(auto_approved),
        auto_approved_different=len({repeated.get(receipt_id, receipt_id) for receipt_id in auto_approved}),
        auto_approved_fully_correct=len(auto_approved & correct),
        auto_approved_strictly_correct=len(auto_approved & strictly_correct),
        accept_all=len(correct),
        one_reader_no_checks=reader_correct(FLASH_LITE_READER),
        second_reader_no_checks=reader_correct(HAIKU_READER),
        curve=[approved_point(score) for score in sorted({record.verdict.score for record in records}, reverse=True)],
        failures=dict(Counter(mismatch.failure_type for wrong in found.values() for mismatch in wrong).most_common()),
        mismatches={receipt_id: wrong for receipt_id, wrong in found.items() if wrong},
    )


def pick_threshold(curve: list[CurvePoint]) -> CurvePoint | None:
    """The written rule: the lowest score whose auto-approved receipts are >= 97% fully correct; None if none is."""
    reached = [point for point in curve if point.fully_correct / point.auto_approved >= TARGET_FULLY_CORRECT]
    return min(reached, key=lambda point: point.threshold, default=None)
