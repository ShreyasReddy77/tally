"""Run the receipt check over the first receipts of a split and save one eval record per receipt.

Usage: uv run --env-file .env python -m tally.run dev --limit 30
After a stop (no credit left, 503, Ctrl+C), the same command resumes: every answer already given comes from the cache.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor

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

    lines = []
    setup = setup_hash()
    receipts = load_split(args.split)[: args.limit]
    with ThreadPoolExecutor(RECEIPTS_AT_ONCE) as pool:
        verdicts = pool.map(check_receipt, [receipt.image for receipt in receipts])
        for receipt, verdict in zip(receipts, verdicts, strict=True):
            record = EvalRecord(receipt_id=receipt.id, verdict=verdict, setup_hash=setup)
            lines.append(record.model_dump_json() + "\n")
            sys.stdout.write(f"{receipt.id}  {verdict.outcome}  score {verdict.score}\n")

    RUNS_DIR.mkdir(exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_text("".join(lines), encoding="utf-8")
    if path.exists():  # another run of the same command finished first
        sys.exit(f"{path} was saved by another run meanwhile; this run's records are in {partial}.")
    partial.replace(path)  # a run cut short leaves no saved records, only the cache to resume from
    sys.stdout.write(f"saved {len(lines)} records to {path}\n")


if __name__ == "__main__":
    main()
