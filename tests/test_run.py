import sys
from pathlib import Path
from threading import Semaphore

import httpx
import pytest
from conftest import FakeProvider, png, write_cord_parquet

from tally import cord, freeze, run
from tally.freeze import setup_hash
from tally.reader import FLASH_LITE_READER, HAIKU_READER
from tally.receipt import EvalRecord, LineItem, ReceiptFields

COFFEE = ReceiptFields(
    line_items=[LineItem(name="Kopi Susu", quantity=1, price=23_000)],
    subtotal=None,
    tax=None,
    service_charge=None,
    discount=None,
    total=23_000,
)
COFFEE_LABEL: dict[str, object] = {
    "menu": {"nm": "Kopi Susu", "cnt": "1x", "price": "23.000"},
    "total": {"total_price": "23.000"},
}


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider) -> Path:
    """A runner that saves here, with three coffee receipts per split and readers that read them right."""
    images = [png(width, 8) for width in (8, 9, 10)]
    for split in ("dev", "test"):
        write_cord_parquet(tmp_path / f"{split}.parquet", [COFFEE_LABEL] * 3, images)
    provider.answers = dict.fromkeys((FLASH_LITE_READER, HAIKU_READER), COFFEE.model_dump_json())
    monkeypatch.setattr(cord, "CORD_DIR", tmp_path)
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(freeze, "FREEZE_MARKER", tmp_path / "freeze.txt")
    return tmp_path


def start_run(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["tally.run", *arguments])
    run.main()


def test_run_requires_a_split(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        start_run(monkeypatch, "--limit", "1")

    assert "required: split" in capsys.readouterr().err
    assert list(folder.glob("*.jsonl")) == []


def test_run_refuses_to_overwrite_saved_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = tmp_path / "dev-30.jsonl"
    saved.write_text('{"receipt_id": "dev-000"}\n', encoding="utf-8")
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path)

    with pytest.raises(SystemExit, match="never overwritten"):
        start_run(monkeypatch, "dev", "--limit", "30")

    assert saved.read_text(encoding="utf-8") == '{"receipt_id": "dev-000"}\n'


def test_run_refuses_the_test_split_before_the_freeze(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="sealed until the freeze"):
        start_run(monkeypatch, "test", "--limit", "1")

    assert not (folder / "test-1.jsonl").exists()


def test_test_split_opens_only_with_a_marker_for_this_setup(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    marker = folder / "freeze.txt"

    marker.write_text("0" * 64 + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sealed until the freeze"):
        start_run(monkeypatch, "test", "--limit", "3")
    assert not (folder / "test-3.jsonl").exists()

    marker.write_text(setup_hash() + "\n", encoding="utf-8")
    start_run(monkeypatch, "test", "--limit", "3")
    assert (folder / "test-3.jsonl").exists()


@pytest.mark.parametrize("limit", ["1", "4"])
def test_the_test_split_is_read_whole_or_not_at_all(
    limit: str, folder: Path, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider
) -> None:
    (folder / "freeze.txt").write_text(setup_hash() + "\n", encoding="utf-8")

    with pytest.raises(SystemExit, match="all 3 receipts"):
        start_run(monkeypatch, "test", "--limit", limit)

    assert provider.calls == []
    assert list(folder.glob("*.jsonl")) == []


def test_run_saves_the_setup_hash_on_every_record(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    start_run(monkeypatch, "dev", "--limit", "3")

    lines = (folder / "dev-3.jsonl").read_text(encoding="utf-8").splitlines()
    assert [EvalRecord.model_validate_json(line).setup_hash for line in lines] == [setup_hash()] * 3


@pytest.mark.parametrize("split", ["dev", "test"])
def test_run_stopped_by_no_credit_resumes_without_repeat_calls(
    split: str, folder: Path, monkeypatch: pytest.MonkeyPatch, provider: FakeProvider
) -> None:
    (folder / "freeze.txt").write_text(setup_hash() + "\n", encoding="utf-8")
    provider.credit = Semaphore(3)
    with pytest.raises(httpx.HTTPStatusError, match="402"):
        start_run(monkeypatch, split, "--limit", "3")
    assert not (folder / f"{split}-3.jsonl").exists()
    assert len(provider.answered) == 3

    provider.credit = Semaphore(100)  # topped up
    start_run(monkeypatch, split, "--limit", "3")

    assert len((folder / f"{split}-3.jsonl").read_text(encoding="utf-8").splitlines()) == 3
    assert len(provider.answered) == len(set(provider.answered)) == 6  # two readers, three receipts
