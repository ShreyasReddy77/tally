"""Fully-correct scoring: which scored fields a reading got wrong, and the report on a saved run.

Numbers match by value, text after normalising, line items as a multiset (order does not matter, counts do).
"""

import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from tally.reader import FLASH_LITE_READER, READERS
from tally.receipt import AMOUNT_FIELDS, EvalRecord, FieldName, LineItem, ReceiptFields

type ItemKey = tuple[str, int | None, int | None]


class Mismatch(BaseModel):
    """One scored field where a reading differs from the label (or from another reading)."""

    field: FieldName
    kind: Literal["wrong", "missed", "extra"]  # an amount is wrong; a line item is missed or extra
    detail: str

    @property
    def failure_type(self) -> str:
        """The failure type it is counted under, such as "total wrong" or "line_items missed"."""
        return f"{self.field} {self.kind}"

    def __str__(self) -> str:
        return f"{self.failure_type}: {self.detail}"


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


def normalise_text(text: str) -> str:
    """Keep letters and digits only, any case: "S-Ovaltine 50%" and "s ovaltine 50" are the same name."""
    return re.sub(r"[\W_]", "", text.casefold())


def mismatches(read: ReceiptFields, label: ReceiptFields) -> list[Mismatch]:
    """Every scored field the reading got wrong. Empty means the receipt is fully correct."""
    found = []
    for amount in AMOUNT_FIELDS:
        read_value, label_value = getattr(read, amount), getattr(label, amount)
        if read_value != label_value:
            found.append(Mismatch(field=amount, kind="wrong", detail=f"read {read_value}, label {label_value}"))

    read_items, label_items = _item_counts(read.line_items), _item_counts(label.line_items)
    names = {_key(item): item.name for item in read.line_items + label.line_items}
    differences: tuple[tuple[Literal["missed", "extra"], Counter[ItemKey]], ...] = (
        ("missed", label_items - read_items),
        ("extra", read_items - label_items),
    )
    for kind, difference in differences:
        for key, count in difference.items():
            _, quantity, price = key
            detail = f"{names[key]} x{quantity} = {price}"
            found += [Mismatch(field="line_items", kind=kind, detail=detail)] * count
    return found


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


def _key(item: LineItem) -> ItemKey:
    return (normalise_text(item.name), item.quantity, item.price)


def _item_counts(items: list[LineItem]) -> Counter[ItemKey]:
    return Counter(_key(item) for item in items)
