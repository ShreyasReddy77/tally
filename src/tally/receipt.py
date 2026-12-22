"""The shapes every part shares: the fields a reader reads and a label holds, a receipt, and the verdict on it."""

from typing import Literal

from pydantic import BaseModel

type FieldName = Literal["line_items", "subtotal", "tax", "service_charge", "discount", "total"]
type DoubtReason = Literal["disagreement", "failed sum", "malformed"]
type Outcome = Literal["auto-approve", "review queue"]

AMOUNT_FIELDS: tuple[FieldName, ...] = ("subtotal", "tax", "service_charge", "discount", "total")
# shortcut: the item list is one field (compared as a multiset), split it per item when the review screen lands (#7).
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


class EvalRecord(BaseModel):
    """One receipt's line in a saved run; every metric is computed from these (M3)."""

    receipt_id: str
    verdict: Verdict
    setup_hash: str | None = None  # the frozen setup it ran with (freeze.py); None only in the pilot's saved run
