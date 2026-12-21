"""The validation rules: arithmetic and well-formedness checks that make fields doubtful with no label to hand.

Part of the frozen setup (T2). Rules: item prices sum to the subtotal (when printed); the subtotal (or the items'
sum) + tax + service - discount = total; summary amounts are not negative; a positive total is printed; every item has a price.
"""

from tally.receipt import AMOUNT_FIELDS, DoubtReason, FieldName, ReceiptFields


def broken_rules(fields: ReceiptFields) -> dict[FieldName, list[DoubtReason]]:
    """Each field a rule doubts, with the reasons. A failed sum doubts every field in it: no rule says which is wrong."""
    doubts: dict[FieldName, list[DoubtReason]] = {}

    def doubt(names: tuple[FieldName, ...], reason: DoubtReason) -> None:
        for name in names:
            if reason not in doubts.setdefault(name, []):
                doubts[name].append(reason)

    for amount in AMOUNT_FIELDS:
        value = getattr(fields, amount)
        if value is not None and value < 0:
            doubt((amount,), "malformed")
    if fields.total is None or fields.total <= 0:
        doubt(("total",), "malformed")

    prices = [item.price for item in fields.line_items if item.price is not None]
    items_sum = sum(prices) if len(prices) == len(fields.line_items) else None
    if items_sum is None:
        doubt(("line_items",), "malformed")
    elif fields.subtotal is not None and items_sum != fields.subtotal:
        doubt(("line_items", "subtotal"), "failed sum")

    base_field: FieldName = "subtotal" if fields.subtotal is not None else "line_items"
    base = fields.subtotal if fields.subtotal is not None else items_sum
    if base is not None and fields.total is not None:
        extras = (fields.tax or 0) + (fields.service_charge or 0) - (fields.discount or 0)
        if base + extras != fields.total:
            doubt((base_field, "tax", "service_charge", "discount", "total"), "failed sum")
    return doubts
