"""The shapes every part shares: a receipt and its fields, the verdict on it, its review, and the counts over a saved run."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

type FieldName = Literal["line_items", "subtotal", "tax", "service_charge", "discount", "total"]
type DoubtReason = Literal["disagreement", "failed sum", "malformed"]
type Outcome = Literal["auto-approve", "review queue"]
type Split = Literal["dev", "test"]
type Decision = Literal["approve", "reject"]
type AuditAction = Literal["approve", "reject", "undo"]

AMOUNT_FIELDS: tuple[FieldName, ...] = ("subtotal", "tax", "service_charge", "discount", "total")
FIELD_NAMES: tuple[FieldName, ...] = ("line_items", *AMOUNT_FIELDS)


class LineItem(BaseModel):
    name: str
    quantity: int | None
    price: int | None  # whole Rupiah, as printed on the line (usually quantity x unit price)


class ReceiptFields(BaseModel):
    """The scored fields of one receipt, as a reader read them or as the label gives them. Money is whole Rupiah."""

    line_items: list[LineItem]
    subtotal: int | None
    tax: int | None
    service_charge: int | None
    discount: int | None
    total: int | None


class Receipt(BaseModel):
    id: str
    image: bytes  # PNG, as CORD v2 ships it
    label: ReceiptFields


class Verdict(BaseModel):
    """What the receipt check decided: the fields, how confident it is in each, why any is doubtful, the outcome."""

    readings: dict[str, ReceiptFields | None]  # what each model asked read; None when its answer was off-shape
    fields: ReceiptFields
    confidence: dict[FieldName, float]
    doubtful: dict[FieldName, list[DoubtReason]]
    outcome: Outcome

    @property
    def score(self) -> float:
        """The receipt's score: its least confident field."""
        return min(self.confidence.values())


class FieldBox(BaseModel):
    """Where a doubtful field is printed on the photo. The numbers are shares of the photo's width and height, 0 to 1."""

    field: FieldName
    item: int | None  # which line item, counted from 0; None for an amount
    left: float
    top: float
    width: float
    height: float


class Change(BaseModel):
    """One value a reviewer changed. An added line item has no old value, a removed one no new value."""

    field: FieldName
    old: LineItem | int | None
    new: LineItem | int | None


class AuditEvent(BaseModel):
    """One decision, or its undo: what the reviewer did with a receipt and what they changed in Tally's fields."""

    receipt_id: str
    action: AuditAction
    changes: list[Change]
    at: datetime  # UTC


class EvalRecord(BaseModel):
    """One receipt's line in a saved run; every metric is computed from these (M3)."""

    receipt_id: str
    verdict: Verdict
    setup_hash: str | None = None  # the frozen setup it ran with (freeze.py); None only in the pilot's saved run


class CurvePoint(BaseModel):
    """At one threshold: how many receipts are auto-approved, and how many of those are fully correct."""

    threshold: float
    auto_approved: int
    fully_correct: int


class RunCounts(BaseModel):
    """What a saved run scored against the labels comes to. Counts are receipts; shares are worked out when shown."""

    receipts: int
    auto_approved: int  # by the verdicts' outcome
    auto_approved_different: int  # a receipt that is in the split twice counts once
    auto_approved_fully_correct: int
    auto_approved_strictly_correct: int  # the same by the frozen comparison, published beside it (T12)
    accept_all: int  # baseline: Tally's fields, every receipt approved
    one_reader_no_checks: int  # baseline: reader 1's fields, every receipt approved
    second_reader_no_checks: int  # the same with reader 2's, to hold accept all against
    curve: list[CurvePoint]  # one point per receipt score that occurs, strictest first
