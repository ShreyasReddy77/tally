from tally.matching import mismatches
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.receipt import FIELD_NAMES, EvalRecord, LineItem, ReceiptFields, Verdict
from tally.scoring import CurvePoint, pick_threshold, score_run


def fields(line_items: list[LineItem], total: int | None = 45_500, tax: int | None = None) -> ReceiptFields:
    return ReceiptFields(line_items=line_items, subtotal=None, tax=tax, service_charge=None, discount=None, total=total)


def lines(read: ReceiptFields, label: ReceiptFields) -> list[str]:
    return [str(mismatch) for mismatch in mismatches(read, label)]


TART = LineItem(name="EGG TART", quantity=1, price=13_000)
TOAST = LineItem(name="PIZZA TOAST", quantity=1, price=16_000)


def test_numbers_match_by_value() -> None:
    label = fields([TART], total=45_500, tax=None)

    assert mismatches(fields([TART], total=45_500, tax=None), label) == []
    assert lines(fields([TART], total=45_000, tax=None), label) == ["total wrong: read 45000, label 45500"]
    assert lines(fields([TART], total=45_500, tax=4_550), label) == ["tax wrong: read 4550, label None"]


def test_printed_zero_matches_blank_on_tax_service_and_discount() -> None:
    blank = fields([TART])
    zeros = blank.model_copy(update={"tax": 0, "service_charge": 0, "discount": 0})

    assert mismatches(zeros, blank) == []
    assert mismatches(blank, zeros) == []
    assert lines(zeros, zeros.model_copy(update={"tax": 500})) == ["tax wrong: read 0, label 500"]
    assert lines(fields([TART], total=0), fields([TART], total=None)) == ["total wrong: read 0, label None"]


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
    assert lines(fields([TOAST, TART]), label) == ["line_items missed: EGG TART x1 = 13000"]
    assert lines(fields([TOAST, TART, TART, TART]), label) == ["line_items extra: EGG TART x1 = 13000"]


def record(
    receipt_id: str,
    tally: ReceiptFields,
    flash_lite: ReceiptFields | None,
    haiku: ReceiptFields | None,
    score: float,
) -> EvalRecord:
    """A saved record whose every field has the given confidence; auto-approved only at 1.0, the threshold."""
    readings = {FLASH_LITE_READER: flash_lite, HAIKU_READER: haiku, GEMINI_VOTER: tally}
    verdict = Verdict(
        readings=readings,
        fields=tally,
        confidence=dict.fromkeys(FIELD_NAMES, score),
        doubtful={},
        outcome="auto-approve" if score == 1.0 else "review queue",
    )
    return EvalRecord(receipt_id=receipt_id, verdict=verdict)


RIGHT = fields([TART], total=13_000)
WRONG_TOTAL = fields([TART], total=31_000)
MISSED_ITEM = fields([], total=13_000)
LABELS = {"dev-000": RIGHT, "dev-001": RIGHT, "dev-002": RIGHT}


def test_score_run_gives_rate_curve_and_baselines() -> None:
    records = [
        record("dev-000", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=1.0),
        record("dev-001", tally=RIGHT, flash_lite=WRONG_TOTAL, haiku=RIGHT, score=0.75),
        record("dev-002", tally=WRONG_TOTAL, flash_lite=WRONG_TOTAL, haiku=None, score=0.5),
    ]

    report = score_run(records, LABELS)

    assert report.receipts == 3
    assert report.fully_correct_by_reader == {FLASH_LITE_READER: 1, HAIKU_READER: 2}
    assert (report.auto_approved, report.auto_approved_fully_correct) == (1, 1)
    assert report.accept_all == 2
    assert report.one_reader_no_checks == 1
    assert report.curve == [
        CurvePoint(threshold=1.0, auto_approved=1, fully_correct=1),
        CurvePoint(threshold=0.75, auto_approved=2, fully_correct=2),
        CurvePoint(threshold=0.5, auto_approved=3, fully_correct=2),
    ]


def test_failures_counted_by_type() -> None:
    records = [
        record("dev-000", tally=WRONG_TOTAL, flash_lite=None, haiku=None, score=0.0),
        record("dev-001", tally=WRONG_TOTAL, flash_lite=None, haiku=None, score=0.0),
        record("dev-002", tally=MISSED_ITEM, flash_lite=None, haiku=None, score=0.0),
    ]

    report = score_run(records, LABELS)

    assert report.failures == {"total wrong": 2, "line_items missed": 1}
    assert [str(mismatch) for mismatch in report.mismatches["dev-002"]] == ["line_items missed: EGG TART x1 = 13000"]


def test_threshold_is_the_lowest_score_with_97_percent_fully_correct() -> None:
    curve = [
        CurvePoint(threshold=1.0, auto_approved=40, fully_correct=40),
        CurvePoint(threshold=0.75, auto_approved=50, fully_correct=48),  # 96%: missed here, reached again below
        CurvePoint(threshold=0.5, auto_approved=100, fully_correct=97),
        CurvePoint(threshold=0.25, auto_approved=104, fully_correct=100),  # 96.2%
    ]

    assert pick_threshold(curve) == curve[2]


def test_no_threshold_when_no_score_reaches_97_percent() -> None:
    assert pick_threshold([CurvePoint(threshold=1.0, auto_approved=100, fully_correct=96)]) is None
