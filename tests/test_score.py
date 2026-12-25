from pathlib import Path

import pytest
from conftest import save_the_report

from tally import score, storage
from tally.receipt import CurvePoint, EvalRecord
from tally.storage import SavedReport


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
            second_reader_no_checks=3,
            curve=[
                CurvePoint(threshold=1.0, auto_approved=2, fully_correct=2),
                CurvePoint(threshold=0.25, auto_approved=3, fully_correct=2),
            ],
        )
    ]
    printed = capsys.readouterr().out
    assert "  different receipts among them: 1\n" in printed
    # Those in the split more than once, approved or not.
    assert (
        "\nrepeats (equal label, similar photo): 2\n  dev-001 repeats dev-000\n  dev-002 repeats dev-000\n" in printed
    )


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


@pytest.mark.parametrize("hashes", [[None] * 3, ["another"] * 3, ["today", "today", None]])
def test_a_run_of_another_setup_is_not_saved(
    hashes: list[str | None], saved_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    records = [EvalRecord.model_validate_json(line) for line in saved_run.read_text(encoding="utf-8").splitlines()]
    for record, setup in zip(records, hashes, strict=True):
        if setup != "today":
            record.setup_hash = setup
    saved_run.write_text("\n".join(record.model_dump_json() for record in records), encoding="utf-8")

    with pytest.raises(SystemExit, match="Not saved: .* today's setup"):
        save_the_report(saved_run, monkeypatch)

    assert storage.list_reports() == []


def test_a_run_approved_at_another_threshold_is_not_saved(saved_run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = saved_run.read_text(encoding="utf-8")
    saved_run.write_text(lines.replace("review queue", "auto-approve"), encoding="utf-8")

    with pytest.raises(SystemExit, match="Not saved: .* threshold 1.00"):
        save_the_report(saved_run, monkeypatch)

    assert storage.list_reports() == []


def test_the_saved_command_names_a_run_inside_the_project_from_its_folder(
    saved_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(score, "PROJECT_DIR", saved_run.parents[1])

    save_the_report(saved_run, monkeypatch)

    [report] = storage.list_reports()
    assert report.command == f"uv run python -m tally.score dev {saved_run.parent.name}/{saved_run.name}"


def test_saving_a_report_again_replaces_only_that_split(saved_run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    save_the_report(saved_run, monkeypatch)
    [dev] = storage.list_reports()
    test = dev.model_copy(update={"split": "test"})
    storage.save_report(test)

    newer = dev.model_copy(update={"auto_approved": 1})
    storage.save_report(newer)

    assert {report.split: report for report in storage.list_reports()} == {"dev": newer, "test": test}
