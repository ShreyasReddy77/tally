import multiprocessing
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Semaphore

import httpx
import pytest
from conftest import FakeProvider, drawn, reading, real_verdict, write_cord_parquet

from tally import cord, measure_duplicates, storage
from tally.freeze import setup_hash
from tally.reader import FLASH_LITE_READER, HAIKU_READER
from tally.receipt import EvalRecord, ReceiptFields
from tally.storage import DuplicateCounts, DuplicateReport

COFFEE = reading(("Kopi Susu", 1, 23_000))
# dev-038 and dev-044 are the second photos of two receipts that are in dev twice.
COPIED = [f"dev-{number:03d}" for number in range(0, 45, 2) if number not in (38, 44)]
REPORT = """\
command: uv run python -m tally.measure_duplicates
altered copies: 21 pairs, flagged 19 (by the total alone 20, the items alone 20, the photo alone 21)
different receipts with the same total: 2 pairs, flagged 1 (by the total alone 2, the items alone 2, the photo alone 1)
receipts that are in dev twice: 2 pairs, flagged 1 (by the total alone 2, the items alone 1, the photo alone 2)
precision: 19/20 (95.0%) of the flags are right
recall: 19/21 (90.5%) of the altered copies are flagged
missed:
  dev-008: total 24000 and 23000
  dev-010: line_items missed: Es Teh x1 = 23000, line_items extra: Kopi Susu x1 = 23000
  dev-016 and dev-038: line_items missed: Kopi Susu x1 = 23000, line_items extra: Es Teh x1 = 23000
wrongly flagged:
  dev-004 and dev-005
"""


@pytest.fixture
def runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider, database: None) -> Path:
    """A dev split of 45 receipts with the readings of its run, and readers that read a coffee on every altered copy."""
    totals = {number: str(1_000 + number) for number in range(45)}
    totals[2] = totals[0]
    totals[5] = totals[4]
    totals[3] = totals[1]  # both odd: the limits were picked on such pairs
    totals[38], totals[44] = totals[16], totals[27]
    totals[6] = totals[7] = ""  # no total, which is no equal total
    patterns = {5: 4, 38: 16, 44: 27}
    write_cord_parquet(
        tmp_path / "dev.parquet",
        [{"menu": [], "total": {"total_price": total}} for total in totals.values()],
        [_png(patterns.get(number, number)) for number in range(45)],
    )
    tea = reading(("Es Teh", 1, 23_000))
    read = {8: COFFEE.model_copy(update={"total": 24_000}), 10: tea, 38: tea}
    (tmp_path / "dev-100.jsonl").write_text(
        "".join(_record(number, read.get(number, COFFEE)) for number in range(45)), encoding="utf-8"
    )
    provider.answers = dict.fromkeys((FLASH_LITE_READER, HAIKU_READER), COFFEE.model_dump_json())
    monkeypatch.setattr(cord, "CORD_DIR", tmp_path)
    monkeypatch.setattr(measure_duplicates, "RUNS_DIR", tmp_path)
    return tmp_path


def _png(pattern: int) -> bytes:
    file = BytesIO()
    drawn(pattern).resize((150, 210)).save(file, "PNG")
    return file.getvalue()


def _record(number: int, fields: ReceiptFields) -> str:
    verdict = real_verdict("dev-000").model_copy(update={"fields": fields})
    return EvalRecord(receipt_id=f"dev-{number:03d}", verdict=verdict).model_dump_json() + "\n"


def measure(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["tally.measure_duplicates", *arguments])
    measure_duplicates.main()


def test_the_measurement_is_saved_and_run_again_for_nothing(
    runs: Path, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    measure(monkeypatch)
    first = capsys.readouterr()
    assert first.out == REPORT
    assert first.err.startswith("Rs 0.00 in the call log before the first copy\ndev-000  ")
    assert first.err.endswith(" points  Rs 135.24 in the call log\n")  # 42 calls of Rs 3.22
    records = (runs / "duplicates-21.jsonl").read_bytes()
    assert storage.load_duplicate_report() is None

    measure(monkeypatch, "--save")

    assert capsys.readouterr().out == REPORT + "saved the near-duplicate report\n"
    assert (len(provider.calls), (runs / "duplicates-21.jsonl").read_bytes()) == (42, records)
    assert storage.load_duplicate_report() == DuplicateReport(
        command="uv run python -m tally.measure_duplicates",
        copies=DuplicateCounts(pairs=21, by_total=20, by_items=20, by_photo=21, flagged=19),
        same_total=DuplicateCounts(pairs=2, by_total=2, by_items=2, by_photo=1, flagged=1),
        repeats=DuplicateCounts(pairs=2, by_total=2, by_items=1, by_photo=2, flagged=1),
    )


def test_only_even_receipts_are_measured_and_no_repeat(runs: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    measure(monkeypatch)

    lines = (runs / "duplicates-21.jsonl").read_text(encoding="utf-8").splitlines()
    records = [EvalRecord.model_validate_json(line) for line in lines]
    assert [record.receipt_id for record in records] == COPIED
    assert {record.setup_hash for record in records} == {setup_hash()}


def test_a_stopped_measurement_saves_nothing_and_goes_on_from_the_cache(
    runs: Path, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider.credit = Semaphore(9)
    with pytest.raises(httpx.HTTPStatusError, match="402"):
        measure(monkeypatch, "--save")
    assert list(runs.glob("duplicates-*")) == []
    assert storage.load_duplicate_report() is None

    provider.credit = Semaphore(100)  # topped up
    measure(monkeypatch)

    # The copies are the same bytes again, so none was paid for twice.
    assert len(provider.answered) == len(set(provider.answered)) == 42


def test_after_ctrl_c_no_other_copy_is_paid_for(
    runs: Path, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Terminal:
        """Ctrl+C comes while the first copy's line is printed."""

        def write(self, line: str) -> None:
            if line.startswith("dev-"):
                raise KeyboardInterrupt

    provider.meanwhile = lambda: time.sleep(0.05)
    monkeypatch.setattr(sys, "stderr", Terminal())

    with pytest.raises(KeyboardInterrupt):
        measure(monkeypatch)

    assert len(provider.calls) <= 16  # the first copy, those on their way and the ones they made room for
    assert list(runs.glob("duplicates-*")) == []


def test_a_copy_is_the_same_file_in_another_run_of_python() -> None:
    photo = _png(1)

    with ProcessPoolExecutor(1, multiprocessing.get_context("spawn")) as another:
        copy = another.submit(measure_duplicates.altered, photo, "dev-001").result()

    assert copy == measure_duplicates.altered(photo, "dev-001") != measure_duplicates.altered(photo, "dev-003")


def test_a_finished_measurement_is_never_overwritten(
    runs: Path, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    finished = runs / "duplicates-21.jsonl"
    provider.meanwhile = lambda: finished.write_text("another run's", encoding="utf-8")

    with pytest.raises(SystemExit, match="saved by another run meanwhile"):
        measure(monkeypatch)

    assert finished.read_text(encoding="utf-8") == "another run's"


@pytest.mark.parametrize("trouble", ["one missing", "another setup"])
def test_a_part_or_another_setup_is_not_put_on_the_site(
    runs: Path, monkeypatch: pytest.MonkeyPatch, trouble: str
) -> None:
    measure(monkeypatch)
    saved = runs / "duplicates-21.jsonl"
    records = saved.read_text(encoding="utf-8")
    changed = records.partition("\n")[2] if trouble == "one missing" else records.replace(setup_hash(), "another", 1)
    saved.write_text(changed, encoding="utf-8")

    with pytest.raises(SystemExit, match="Not saved"):
        measure(monkeypatch, "--save")

    assert storage.load_duplicate_report() is None
