import sys
from io import BytesIO
from pathlib import Path

import pytest
from conftest import drawn, png, write_cord_parquet

from tally import cord, freeze, score
from tally.matching import mismatches
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.receipt import FIELD_NAMES, CurvePoint, EvalRecord, LineItem, Receipt, ReceiptFields, Verdict
from tally.scoring import Report, pick_threshold, repeats, score_run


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


def one_item_receipt(name: str, quantity: int | None = 1, price: int = 9_000) -> ReceiptFields:
    return fields([LineItem(name=name, quantity=quantity, price=price)])


def scored(read: ReceiptFields, label: ReceiptFields) -> Report:
    """The report on one auto-approved receipt that both readers and Tally read the same way."""
    return score_run([record("dev-000", tally=read, flash_lite=read, haiku=read, score=1.0)], {"dev-000": label}, {})


@pytest.mark.parametrize(
    ("read", "label"),
    [("REDBEAN BREAD", "REDBEAN BRE/D"), ("FC Winger", "KFC Winger"), ("Garlic 2", "Garlik 2")],
    ids=["added", "dropped", "changed"],
)
def test_an_item_name_one_letter_off_the_label_is_fully_correct(read: str, label: str) -> None:
    report = scored(one_item_receipt(read), one_item_receipt(label))

    assert report.mismatches == {}
    assert (report.auto_approved_fully_correct, report.accept_all, report.one_reader_no_checks) == (1, 1, 1)
    assert report.fully_correct_by_reader == {FLASH_LITE_READER: 1, HAIKU_READER: 1}
    assert report.curve == [CurvePoint(threshold=1.0, auto_approved=1, fully_correct=1)]


@pytest.mark.parametrize(
    ("read", "label"),
    [
        (one_item_receipt("BREAD"), one_item_receipt("BRE")),
        (one_item_receipt("BREAD"), one_item_receipt("BROAT")),
        (one_item_receipt("Tea 50"), one_item_receipt("Tea 5")),
        (one_item_receipt("Tea 5"), one_item_receipt("Tea S")),
        (one_item_receipt("BREAD", price=9_000), one_item_receipt("BRED", price=9_500)),
    ],
    ids=["two added", "two changed", "digit added", "digit for a letter", "other price"],
)
def test_an_item_further_off_the_label_is_wrong(read: ReceiptFields, label: ReceiptFields) -> None:
    assert scored(read, label).failures == {"line_items missed": 1, "line_items extra": 1}


def test_a_blank_quantity_counts_as_1_against_the_label() -> None:
    assert scored(one_item_receipt("Tea", quantity=1), one_item_receipt("Tea", quantity=None)).accept_all == 1
    assert scored(one_item_receipt("Tea", quantity=None), one_item_receipt("Tea", quantity=1)).accept_all == 1
    assert scored(one_item_receipt("Tea", quantity=None), one_item_receipt("Tea", quantity=2)).accept_all == 0
    assert scored(one_item_receipt("Tea", quantity=0), one_item_receipt("Tea", quantity=None)).accept_all == 0


def test_items_one_letter_off_still_match_one_to_one() -> None:
    bread, bred, breads, breadsy = (
        LineItem(name=name, quantity=1, price=9_000) for name in ("BREAD", "BRED", "BREADS", "BREADSY")
    )

    twice = scored(fields([bread, bread]), fields([bred]))
    assert [str(mismatch) for mismatch in twice.mismatches["dev-000"]] == ["line_items extra: BREAD x1 = 9000"]
    # BREAD is one letter off BREADS too: it must pair with its own label, or BREADSY is left without one.
    assert scored(fields([bread, breadsy]), fields([breads, bread])).mismatches == {}


def test_the_report_keeps_the_strict_count_beside_the_result() -> None:
    report = scored(one_item_receipt("REDBEAN BREAD"), one_item_receipt("REDBEAN BRE/D"))

    assert (report.auto_approved_fully_correct, report.auto_approved_strictly_correct) == (1, 0)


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

    report = score_run(records, LABELS, {})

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


def test_approved_receipts_with_the_same_label_and_photo_count_once_as_different() -> None:
    records = [
        record("dev-000", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=1.0),
        record("dev-001", tally=WRONG_TOTAL, flash_lite=RIGHT, haiku=RIGHT, score=1.0),  # read differently, same label
        record("dev-002", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=1.0),
        record("dev-003", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=0.5),  # in review, so not counted
    ]
    labels = {"dev-000": RIGHT, "dev-001": RIGHT, "dev-002": fields([TOAST]), "dev-003": fields([TART, TOAST])}

    receipts = [
        Receipt(id=receipt_id, image=png(width, 8), label=label)
        for width, (receipt_id, label) in enumerate(labels.items(), start=8)
    ]

    report = score_run(records, labels, repeats(receipts))

    assert repeats(receipts) == {"dev-001": "dev-000"}
    assert (report.auto_approved, report.auto_approved_different) == (3, 2)


def test_receipts_with_the_same_label_and_other_photos_are_different() -> None:
    records = [
        record("test-000", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=1.0),
        record("test-001", tally=RIGHT, flash_lite=RIGHT, haiku=RIGHT, score=1.0),
    ]
    other_photo = BytesIO()
    drawn(1).save(other_photo, "PNG")
    receipts = [
        Receipt(id="test-000", image=png(8, 8), label=RIGHT),
        Receipt(id="test-001", image=other_photo.getvalue(), label=RIGHT),
    ]

    report = score_run(records, {"test-000": RIGHT, "test-001": RIGHT}, repeats(receipts))

    assert repeats(receipts) == {}
    assert (report.auto_approved, report.auto_approved_different) == (2, 2)


def test_failures_counted_by_type() -> None:
    records = [
        record("dev-000", tally=WRONG_TOTAL, flash_lite=None, haiku=None, score=0.0),
        record("dev-001", tally=WRONG_TOTAL, flash_lite=None, haiku=None, score=0.0),
        record("dev-002", tally=MISSED_ITEM, flash_lite=None, haiku=None, score=0.0),
    ]

    report = score_run(records, LABELS, {})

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


def printed_report(
    split: str,
    tally: list[ReceiptFields],
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    last_score: float = 1.0,
) -> list[str]:
    """The lines `tally.score` prints for a run of egg tart receipts on a fake, unsealed split, all approved but the last
    if its score is lower."""
    label: dict[str, object] = {
        "menu": {"nm": "EGG TART", "cnt": "1", "price": "13.000"},
        "total": {"total_price": "13.000"},
    }
    write_cord_parquet(folder / f"{split}.parquet", [label] * len(tally), [png(8, 8)] * len(tally))
    (folder / "freeze.txt").write_text(freeze.setup_hash(), encoding="utf-8")
    monkeypatch.setattr(cord, "CORD_DIR", folder)
    monkeypatch.setattr(freeze, "FREEZE_MARKER", folder / "freeze.txt")
    scores = [1.0] * (len(tally) - 1) + [last_score]
    records = [
        record(f"{split}-{index:03d}", read, read, read, score)
        for index, (read, score) in enumerate(zip(tally, scores, strict=True))
    ]
    saved = folder / "run.jsonl"
    saved.write_text("".join(line.model_dump_json() + "\n" for line in records), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["tally.score", split, str(saved)])
    score.main()
    return capsys.readouterr().out.splitlines()


def test_the_dev_report_gives_its_command_and_the_threshold_it_picks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dev = printed_report("dev", [RIGHT], tmp_path, monkeypatch, capsys)

    assert dev[0] == f"command: uv run python -m tally.score dev {(tmp_path / 'run.jsonl').as_posix()}"
    assert "threshold: 1.00 (lowest score with auto-approved >= 97% fully correct)" in dev


def test_the_test_report_uses_the_dev_threshold_and_picks_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    dev = printed_report("dev", [RIGHT, WRONG_TOTAL], tmp_path, monkeypatch, capsys)
    test = printed_report("test", [WRONG_TOTAL, RIGHT], tmp_path, monkeypatch, capsys, last_score=0.75)

    def threshold_lines(report: list[str]) -> list[str]:
        return [line for line in report if line.startswith(("threshold:", "straight-through"))]

    assert threshold_lines(dev) == ["threshold: none (lowest score with auto-approved >= 97% fully correct)"]
    assert threshold_lines(test) == [
        "threshold: 1.00 (picked on dev, unchanged)",
        "straight-through rate at it: 1/2 (50.0%)",
    ]


def test_a_share_just_under_the_target_is_not_printed_as_97_percent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    one_letter_off = fields([TART.model_copy(update={"name": "EGG TARTS"})], total=13_000)
    report = printed_report("dev", [RIGHT] * 27 + [one_letter_off, WRONG_TOTAL], tmp_path, monkeypatch, capsys)

    assert "auto-approved: 29/29 (100.0%), of which fully correct 28/29 (96.6%)" in report
    assert "  by the strict rule (T12 loosened the scoring after the full dev run): 27/29 (93.1%)" in report
    assert "threshold: none (lowest score with auto-approved >= 97% fully correct)" in report
