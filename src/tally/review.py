"""The review's own logic, with no model and no database: which line items are doubtful, and what a reviewer changed."""

from itertools import zip_longest

from tally.matching import mismatches
from tally.receipt import AMOUNT_FIELDS, Change, LineItem, ReceiptFields, Verdict


def doubtful_items(verdict: Verdict) -> list[int]:
    """The places (from 0) of the doubtful line items: each without a price or missing from one of the readings.

    The verdict only says that the item list is doubtful. When no item stands out, every item is.
    """
    if "line_items" not in verdict.doubtful:
        return []
    items = verdict.fields.line_items
    readings = [reading for reading in verdict.readings.values() if reading is not None]
    standing_out = [
        place
        for place, item in enumerate(items)
        if item.price is None or any(_is_missing_from(reading, item) for reading in readings)
    ]
    return standing_out or list(range(len(items)))


def changes(old: ReceiptFields, new: ReceiptFields) -> list[Change]:
    """What the reviewer changed, line items first. Items are paired in order, so an edited one reads as old to new."""
    gone = list(old.line_items)
    added = []
    for item in new.line_items:
        if item in gone:
            gone.remove(item)
        else:
            added.append(item)
    found = [Change(field="line_items", old=before, new=after) for before, after in zip_longest(gone, added)]
    for amount in AMOUNT_FIELDS:
        before, after = getattr(old, amount), getattr(new, amount)
        if before != after:
            found.append(Change(field=amount, old=before, new=after))
    return found


def _is_missing_from(reading: ReceiptFields, item: LineItem) -> bool:
    """By the frozen comparison, so an item differs here exactly where the readers were said to differ."""
    alone = reading.model_copy(update={"line_items": [item]})
    return any(mismatch.kind == "extra" for mismatch in mismatches(alone, reading))
