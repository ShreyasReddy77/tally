"""Run the receipt check over the first receipts of a split and save one eval record per receipt.

Usage: uv run --env-file .env python -m tally.run dev --limit 30
After a stop (no credit left, 503, Ctrl+C), the same command resumes: every answer already given comes from the cache.
The test split opens only after the freeze, and only whole: --limit is then the number of its receipts.
"""

import argparse
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tally import PROJECT_DIR
from tally.check import check_receipt
from tally.cord import load_split
from tally.freeze import setup_hash
from tally.receipt import EvalRecord

RUNS_DIR = PROJECT_DIR / "runs"
RECEIPTS_AT_ONCE = 4  # each running call holds up to about Rs 3 of the prepaid credit (MAX_ANSWER_TOKENS in llm.py)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, required=True, help="check only the first N receipts")
    args = parser.parse_args()

    path = RUNS_DIR / f"{args.split}-{args.limit}.jsonl"
    if path.exists():
        sys.exit(f"{path} is a saved run and is never overwritten (V8); move it away to run again.")

    records = []
    setup = setup_hash()
    receipts = load_split(args.split)
    if args.split == "test" and args.limit != len(receipts):  # so a test run has one file name, saved once (T1)
        sys.exit(f"The test split is read whole or not at all: --limit must be all {len(receipts)} receipts.")
    receipts = receipts[: args.limit]
    with ThreadPoolExecutor(RECEIPTS_AT_ONCE) as pool:
        verdicts = pool.map(check_receipt, [receipt.image for receipt in receipts])
        for receipt, verdict in zip(receipts, verdicts, strict=True):
            record = EvalRecord(receipt_id=receipt.id, verdict=verdict, setup_hash=setup)
            records.append(record)
            sys.stdout.write(f"{receipt.id}  {verdict.outcome}  score {verdict.score}\n")

    save_run(path, records)
    sys.stdout.write(f"saved {len(records)} records to {path}\n")


def save_run(path: Path, records: Sequence[EvalRecord]) -> None:
    """Save a finished run, one record per line. Never over another one (V8)."""
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_text("".join(record.model_dump_json() + "\n" for record in records), encoding="utf-8")
    if path.exists():  # another run of the same command finished first
        sys.exit(f"{path} was saved by another run meanwhile; this run's records are in {partial}.")
    partial.replace(path)  # a run cut short leaves no saved records, only the cache to resume from


def load_run(path: Path) -> list[EvalRecord]:
    return [EvalRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    main()
