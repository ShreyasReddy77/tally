"""The comparison of two readings: which scored fields differ between a reading and the label, or between two readers.

Part of the frozen setup (T2). Numbers match by value (on tax, service charge and discount a printed 0 and a blank are
the same), text after normalising, line items as a multiset (order does not matter, counts do).
"""

import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from tally.receipt import AMOUNT_FIELDS, FieldName, LineItem, ReceiptFields

type ItemKey = tuple[str, int | None, int | None]

# A receipt may print "Tax 0" or no tax line at all: the same claim (T10). A total of 0 is not a blank total.
ZERO_IS_BLANK_FIELDS: tuple[FieldName, ...] = ("tax", "service_charge", "discount")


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


def normalise_text(text: str) -> str:
    """Keep letters and digits only, any case: "S-Ovaltine 50%" and "s ovaltine 50" are the same name."""
    return re.sub(r"[\W_]", "", text.casefold())


def mismatches(read: ReceiptFields, label: ReceiptFields) -> list[Mismatch]:
    """Every scored field the reading got wrong. Empty means the receipt is fully correct."""
    found = []
    for amount in AMOUNT_FIELDS:
        read_value, label_value = getattr(read, amount), getattr(label, amount)
        both_blank = amount in ZERO_IS_BLANK_FIELDS and not read_value and not label_value
        if read_value != label_value and not both_blank:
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


def _key(item: LineItem) -> ItemKey:
    return (normalise_text(item.name), item.quantity, item.price)


def _item_counts(items: list[LineItem]) -> Counter[ItemKey]:
    return Counter(_key(item) for item in items)
