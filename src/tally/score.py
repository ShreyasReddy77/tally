"""Score a saved run against the labels and print the report.

The report: its own command, the threshold the written rule picks (dev only), reader rates, the curve, both baselines,
every failure with its Langfuse trace id (a receipt answered from the cache has no trace).

Usage: uv run python -m tally.score dev runs/dev-30.jsonl
"""

import argparse
import sys
from pathlib import Path

from tally.cord import load_split
from tally.receipt import EvalRecord
from tally.scoring import TARGET_FULLY_CORRECT, pick_threshold, score_run
from tally.tracing import trace_id


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("records", type=Path, help="a saved run, one eval record per line")
    args = parser.parse_args()

    lines = args.records.read_text(encoding="utf-8").splitlines()
    records = [EvalRecord.model_validate_json(line) for line in lines]
    receipts = {receipt.id: receipt for receipt in load_split(args.split)}
    labels = {receipt.id: receipt.label for receipt in receipts.values()}
    report = score_run(records, labels)

    def share(count: int, of: int) -> str:
        return f"{count}/{of} ({count / of:.1%})" if of else f"{count}/0"

    total = report.receipts
    setups = {record.setup_hash or "none (saved before the freeze)" for record in records}
    out = [
        f"command: uv run python -m tally.score {args.split} {args.records.as_posix()}",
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
    out += [
        f"{model}: {share(correct, total)} fully correct" for model, correct in report.fully_correct_by_reader.items()
    ]
    out += [
        f"auto-approved: {share(report.auto_approved, total)}, of which fully correct "
        + share(report.auto_approved_fully_correct, report.auto_approved),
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


if __name__ == "__main__":
    main()
