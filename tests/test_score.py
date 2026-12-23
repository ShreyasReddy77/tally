import sys
from pathlib import Path

import pytest

from tally import score, storage
from tally.receipt import CurvePoint
from tally.storage import SavedReport


def save_the_report(run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["tally.score", "dev", str(run), "--save"])
    score.main()


def test_saving_the_report_puts_its_numbers_in_the_database(
    saved_run: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    save_the_report(saved_run, monkeypatch)

    # Two approved of three; all three receipts carry the same label.
    assert storage.list_reports() == [
        SavedReport(
            split="dev",
            command=f"uv run python -m tally.score dev {saved_run.as_posix()}",
            target=0.97,
            threshold=1.0,
            receipts=3,
            auto_approved=2,
            auto_approved_different=1,
            auto_approved_fully_correct=2,
            auto_approved_strictly_correct=2,
            accept_all=2,
            one_reader_no_checks=2,
            curve=[
                CurvePoint(threshold=1.0, auto_approved=2, fully_correct=2),
                CurvePoint(threshold=0.25, auto_approved=3, fully_correct=2),
            ],
        )
    ]
    assert "  different receipts among them: 1" in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize(
    ("kept", "counts"),
    [
        ([0, 1], "has 2 records and holds 2 of the 3 receipts"),
        ([0, 1, 1], "has 3 records and holds 2 of the 3 receipts"),
        ([0, 1, 2, 2], "has 4 records and holds 3 of the 3 receipts"),
    ],
    ids=["one missing", "one missing, another twice", "all, one twice"],
)
def test_a_run_of_part_of_the_split_is_not_saved(
    kept: list[int], counts: str, saved_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    save_the_report(saved_run, monkeypatch)
    before = storage.list_reports()
    lines = saved_run.read_text(encoding="utf-8").splitlines()
    saved_run.write_text("\n".join(lines[index] for index in kept), encoding="utf-8")

    with pytest.raises(SystemExit, match=counts):
        save_the_report(saved_run, monkeypatch)

    assert storage.list_reports() == before


def test_saving_a_report_again_replaces_only_that_split(saved_run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    save_the_report(saved_run, monkeypatch)
    [dev] = storage.list_reports()
    test = dev.model_copy(update={"split": "test"})
    storage.save_report(test)

    newer = dev.model_copy(update={"auto_approved": 1})
    storage.save_report(newer)

    assert {report.split: report for report in storage.list_reports()} == {"dev": newer, "test": test}
