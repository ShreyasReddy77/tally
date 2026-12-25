"""Score a saved run against the labels and print the report.

The report: its own command, the threshold (on dev the one the written rule picks, on test dev's own), reader rates, the
curve, both baselines, the receipts that are in the split more than once, every failure with its Langfuse trace id (a
receipt answered from the cache has no trace).

Usage: uv run python -m tally.score dev runs/dev-30.jsonl
With --save it also puts the report in the database for the site (DATABASE_URL set, a run of the whole split with
today's setup and threshold):
uv run python -m tally.score dev runs/dev-100.jsonl --save
"""

import argparse
import sys
from pathlib import Path

from tally import PROJECT_DIR
from tally.cord import load_split
from tally.freeze import setup_hash
from tally.receipt import EvalRecord, RunCounts
from tally.scoring import TARGET_FULLY_CORRECT, pick_threshold, repeats, score_run
from tally.storage import SavedReport, save_report
from tally.threshold import THRESHOLD
from tally.tracing import trace_id


def share(count: int, of: int) -> str:
    return f"{count}/{of} ({count / of:.1%})" if of else f"{count}/0"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("records", type=Path, help="a saved run, one eval record per line")
    parser.add_argument("--save", action="store_true", help="put the report in the database, for the site")
    args = parser.parse_args()

    lines = args.records.read_text(encoding="utf-8").splitlines()
    records = [EvalRecord.model_validate_json(line) for line in lines]
    receipts = {receipt.id: receipt for receipt in load_split(args.split)}
    labels = {receipt.id: receipt.label for receipt in receipts.values()}
    repeated = repeats(list(receipts.values()))
    report = score_run(records, labels, repeated)

    total = report.receipts
    setups = {record.setup_hash or "none (saved before the freeze)" for record in records}
    run = args.records.resolve()
    if run.is_relative_to(PROJECT_DIR):  # else the site would show the folders of this laptop
        run = run.relative_to(PROJECT_DIR)
    command = f"uv run python -m tally.score {args.split} {run.as_posix()}"
    out = [
        f"command: {command}",
        f"setup hash: {', '.join(sorted(setups))}",
    ]
    if args.split == "dev":  # the threshold is picked on dev only; the test run reports with it (T1)
        rule = f"lowest score with auto-approved >= {TARGET_FULLY_CORRECT:.0%} fully correct"
        picked = pick_threshold(report.curve)
        if picked:
            out += [
                f"threshold: {picked.threshold:.2f} ({rule})",
                f"straight-through rate at it: {share(picked.auto_approved, total)}",
            ]
        else:
            out.append(f"threshold: none ({rule})")
    else:
        approved = sum(record.verdict.score >= THRESHOLD for record in records)
        out += [
            f"threshold: {THRESHOLD:.2f} (picked on dev, unchanged)",
            f"straight-through rate at it: {share(approved, total)}",
        ]
    out += [
        f"{model}: {share(correct, total)} fully correct" for model, correct in report.fully_correct_by_reader.items()
    ]
    out += [
        f"auto-approved: {share(report.auto_approved, total)}, of which fully correct "
        + share(report.auto_approved_fully_correct, report.auto_approved),
        f"  different receipts among them: {report.auto_approved_different}",
        "  by the strict rule (T12 loosened the scoring after the full dev run): "
        + share(report.auto_approved_strictly_correct, report.auto_approved),
        f"baseline accept all: {share(report.accept_all, total)} fully correct",
        f"baseline one reader, no checks: {share(report.one_reader_no_checks, total)} fully correct",
        "curve (receipt score >= threshold: auto-approved, of which fully correct):",
    ]
    out += [
        f"  {point.threshold:.2f}: {share(point.auto_approved, total)}, {share(point.fully_correct, point.auto_approved)}"
        for point in report.curve
    ]
    out += [
        f"repeats (equal label, similar photo): {len(repeated)}",
        *(f"  {later} repeats {first}" for later, first in repeated.items()),
    ]
    out += ["failures by type (Tally's fields):", *(f"  {kind}: {count}" for kind, count in report.failures.items())]
    for record in records:
        found = report.mismatches.get(record.receipt_id, [])
        out.append(
            f"{record.receipt_id}  score {record.verdict.score}  {record.verdict.outcome}  doubtful {record.verdict.doubtful}"
        )
        out += [f"    {mismatch}" for mismatch in found]
        if found:
            out.append(f"    trace {trace_id(receipts[record.receipt_id].image)}")
    sys.stdout.write("\n".join(out) + "\n")

    if args.save:
        read = {record.receipt_id for record in records}
        if len(records) != len(receipts) or read != set(receipts):
            sys.exit(
                f"Not saved: {args.records.as_posix()} has {len(records)} records and holds {len(read)} of the "
                f"{len(receipts)} receipts of the {args.split} split. The site shows whole splits only."
            )
        if {record.setup_hash for record in records} != {setup_hash()}:
            sys.exit(f"Not saved: {args.records.as_posix()} holds records that did not run with today's setup.")
        if any((record.verdict.score >= THRESHOLD) != (record.verdict.outcome == "auto-approve") for record in records):
            sys.exit(
                f"Not saved: {args.records.as_posix()} was not auto-approved at today's threshold {THRESHOLD:.2f}."
            )
        counts = report.model_dump(include=set(RunCounts.model_fields))
        save_report(
            SavedReport(split=args.split, command=command, target=TARGET_FULLY_CORRECT, threshold=THRESHOLD, **counts)
        )
        sys.stdout.write(f"saved the {args.split} report\n")


if __name__ == "__main__":
    main()
