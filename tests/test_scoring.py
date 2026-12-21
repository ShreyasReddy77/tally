from tally.receipt import LineItem, ReceiptFields
from tally.scoring import mismatches


def fields(line_items: list[LineItem], total: int | None = 45_500, tax: int | None = None) -> ReceiptFields:
    return ReceiptFields(line_items=line_items, subtotal=None, tax=tax, service_charge=None, discount=None, total=total)


TART = LineItem(name="EGG TART", quantity=1, price=13_000)
TOAST = LineItem(name="PIZZA TOAST", quantity=1, price=16_000)


def test_numbers_match_by_value() -> None:
    label = fields([TART], total=45_500, tax=None)

    assert mismatches(fields([TART], total=45_500, tax=None), label) == []
    assert mismatches(fields([TART], total=45_000, tax=None), label) == ["total: read 45000, label 45500"]
    assert mismatches(fields([TART], total=45_500, tax=4_550), label) == ["tax: read 4550, label None"]


def test_text_matches_after_normalising() -> None:
    label = fields([LineItem(name="S-Ovaltine 50%", quantity=1, price=20_000)])
    read = fields([LineItem(name="s ovaltine  50", quantity=1, price=20_000)])

    assert mismatches(read, label) == []
    misread = fields([LineItem(name="Ovaltine", quantity=1, price=20_000)])
    assert mismatches(misread, label) != []
    accent = fields([LineItem(name="Café Latte", quantity=1, price=20_000)])
    assert mismatches(fields([LineItem(name="Caf Latte", quantity=1, price=20_000)]), accent) != []


def test_line_items_match_as_multiset() -> None:
    label = fields([TART, TART, TOAST])

    assert mismatches(fields([TOAST, TART, TART]), label) == []
    assert mismatches(fields([TOAST, TART]), label) == ["line item missed: EGG TART x1 = 13000"]
    assert mismatches(fields([TOAST, TART, TART, TART]), label) == ["line item extra: EGG TART x1 = 13000"]
