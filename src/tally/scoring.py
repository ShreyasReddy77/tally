"""The report on a saved run: reader rates, the auto-approved set, the curve, both baselines, failures by type.

A line item is scored against its label a little looser than the frozen comparison that readers are held to (T12): a name
one letter off counts as the same, and a blank quantity as 1.
"""

from collections import Counter
from collections.abc import Callable
from operator import eq
from os.path import commonprefix

from pydantic import BaseModel

from tally.matching import Mismatch, mismatches, normalise_text
from tally.reader import FLASH_LITE_READER, READERS
from tally.receipt import EvalRecord, LineItem, ReceiptFields

TARGET_FULLY_CORRECT = 0.97  # of the auto-approved receipts, the written rule's target (T1)


class CurvePoint(BaseModel):
    """At one threshold: how many receipts are auto-approved, and how many of those are fully correct."""

    threshold: float
    auto_approved: int
    fully_correct: int


class Report(BaseModel):
    """A saved run scored against the labels. Counts are receipts; shares are worked out when printed."""

    receipts: int
    fully_correct_by_reader: dict[str, int]  # each reader's own fields, an off-shape answer counts as wrong
    auto_approved: int  # by the verdicts' outcome
    auto_approved_fully_correct: int
    auto_approved_strictly_correct: int  # the same by the frozen comparison, published beside it (T12)
    accept_all: int  # baseline: Tally's fields, every receipt approved
    one_reader_no_checks: int  # baseline: reader 1's fields, every receipt approved
    curve: list[CurvePoint]  # one point per receipt score that occurs, strictest first
    failures: dict[str, int]  # Tally's mismatches counted by failure type
    mismatches: dict[str, list[Mismatch]]  # receipt id -> Tally's mismatches, for reading every failure (M4)


def label_mismatches(read: ReceiptFields, label: ReceiptFields) -> list[Mismatch]:
    """Every scored field the reading got wrong against the label, by the scoring rules (T12). Empty: fully correct."""
    paired: list[LineItem] = []
    left_read, left_label = list(read.line_items), list(label.line_items)
    # shortcut: pairs greedily, equal names first; a chain of near names at one price can miss a full pairing, which only
    # scores a receipt too low. Match properly if a saved run ever shows one.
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


def score_run(records: list[EvalRecord], labels: dict[str, ReceiptFields]) -> Report:
    """Score saved records against the labels: reader rates, the auto-approved set, the curve and both baselines."""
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
        auto_approved_fully_correct=len(auto_approved & correct),
        auto_approved_strictly_correct=len(auto_approved & strictly_correct),
        accept_all=len(correct),
        one_reader_no_checks=reader_correct(FLASH_LITE_READER),
        curve=[approved_point(score) for score in sorted({record.verdict.score for record in records}, reverse=True)],
        failures=dict(Counter(mismatch.failure_type for wrong in found.values() for mismatch in wrong).most_common()),
        mismatches={receipt_id: wrong for receipt_id, wrong in found.items() if wrong},
    )


def pick_threshold(curve: list[CurvePoint]) -> CurvePoint | None:
    """The written rule: the lowest score whose auto-approved receipts are >= 97% fully correct; None if none is."""
    reached = [point for point in curve if point.fully_correct / point.auto_approved >= TARGET_FULLY_CORRECT]
    return min(reached, key=lambda point: point.threshold, default=None)
