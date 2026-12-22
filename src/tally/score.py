"""Score a saved run against the labels and print the report: reader rates, the curve, both baselines, failures.

Usage: uv run python -m tally.score dev runs/dev-30.jsonl
"""

import argparse
import sys
from pathlib import Path

from tally.cord import load_split
from tally.receipt import EvalRecord
from tally.scoring import score_run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("records", type=Path, help="a saved run, one eval record per line")
    args = parser.parse_args()

    lines = args.records.read_text(encoding="utf-8").splitlines()
    records = [EvalRecord.model_validate_json(line) for line in lines]
    labels = {receipt.id: receipt.label for receipt in load_split(args.split)}
    report = score_run(records, labels)

    def share(count: int, of: int) -> str:
        return f"{count}/{of} ({count / of:.0%})" if of else f"{count}/0"

    total = report.receipts
    setups = {record.setup_hash or "none (saved before the freeze)" for record in records}
    out = [f"setup hash: {', '.join(sorted(setups))}"]
    out += [
        f"{model}: {share(correct, total)} fully correct" for model, correct in report.fully_correct_by_reader.items()
    ]
    out += [
        f"auto-approved: {share(report.auto_approved, total)}, of which fully correct "
        + share(report.auto_approved_fully_correct, report.auto_approved),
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
    sys.stdout.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
