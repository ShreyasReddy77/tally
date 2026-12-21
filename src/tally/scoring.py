"""Fully-correct scoring: which scored fields a reader got wrong against the label.

Numbers match by value, text after normalising, line items as a multiset (order does not matter, counts do).
"""

import re
from collections import Counter

from tally.receipt import LineItem, ReceiptFields

SCORED_AMOUNTS = ("subtotal", "tax", "service_charge", "discount", "total")

type ItemKey = tuple[str, int | None, int | None]


def normalise_text(text: str) -> str:
    """Keep letters and digits only, lower case: "S-Ovaltine 50%" and "s ovaltine 50" are the same name."""
    return re.sub(r"[^0-9a-z]", "", text.lower())


def mismatches(read: ReceiptFields, label: ReceiptFields) -> list[str]:
    """Every scored field the reader got wrong, as plain lines. Empty means the receipt is fully correct."""
    found = []
    for amount in SCORED_AMOUNTS:
        read_value, label_value = getattr(read, amount), getattr(label, amount)
        if read_value != label_value:
            found.append(f"{amount}: read {read_value}, label {label_value}")

    read_items, label_items = _item_counts(read.line_items), _item_counts(label.line_items)
    names = {_key(item): item.name for item in read.line_items + label.line_items}
    for kind, difference in (("missed", label_items - read_items), ("extra", read_items - label_items)):
        for key, count in difference.items():
            _, quantity, price = key
            found += [f"line item {kind}: {names[key]} x{quantity} = {price}"] * count
    return found


def _key(item: LineItem) -> ItemKey:
    return (normalise_text(item.name), item.quantity, item.price)


def _item_counts(items: list[LineItem]) -> Counter[ItemKey]:
    return Counter(_key(item) for item in items)
