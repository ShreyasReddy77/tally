"""The report on a saved run: reader rates, the auto-approved set, the curve, both baselines, failures by type."""

from collections import Counter

from pydantic import BaseModel

from tally.matching import Mismatch, mismatches
from tally.reader import FLASH_LITE_READER, READERS
from tally.receipt import EvalRecord, ReceiptFields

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
    accept_all: int  # baseline: Tally's fields, every receipt approved
    one_reader_no_checks: int  # baseline: reader 1's fields, every receipt approved
    curve: list[CurvePoint]  # one point per receipt score that occurs, strictest first
    failures: dict[str, int]  # Tally's mismatches counted by failure type
    mismatches: dict[str, list[Mismatch]]  # receipt id -> Tally's mismatches, for reading every failure (M4)


def score_run(records: list[EvalRecord], labels: dict[str, ReceiptFields]) -> Report:
    """Score saved records against the labels: reader rates, the auto-approved set, the curve and both baselines."""
    found = {record.receipt_id: mismatches(record.verdict.fields, labels[record.receipt_id]) for record in records}
    correct = {receipt_id for receipt_id, wrong in found.items() if not wrong}

    def reader_correct(model: str) -> int:
        readings = [(record.verdict.readings[model], labels[record.receipt_id]) for record in records]
        return sum(1 for read, label in readings if read is not None and not mismatches(read, label))

    def approved_point(threshold: float) -> CurvePoint:
        approved = [record.receipt_id for record in records if record.verdict.score >= threshold]
        return CurvePoint(threshold=threshold, auto_approved=len(approved), fully_correct=len(correct & set(approved)))

    auto_approved = {record.receipt_id for record in records if record.verdict.outcome == "auto-approve"}
    return Report(
        receipts=len(records),
        fully_correct_by_reader={model: reader_correct(model) for model in READERS},
        auto_approved=len(auto_approved),
        auto_approved_fully_correct=len(auto_approved & correct),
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
