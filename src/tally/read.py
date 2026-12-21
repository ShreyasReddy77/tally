"""Read a few receipts of a split with one reader and print how many it read fully correct.

Usage: uv run --env-file .env python -m tally.read dev --limit 5
"""

import argparse
import sys

from tally.cord import load_split
from tally.reader import GEMINI_READER, read_receipt
from tally.scoring import mismatches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test"])
    parser.add_argument("--limit", type=int, required=True, help="read only the first N receipts")
    args = parser.parse_args()

    receipts = load_split(args.split)[: args.limit]
    fully_correct = 0
    for receipt in receipts:
        found = mismatches(read_receipt(GEMINI_READER, receipt.image), receipt.label)
        fully_correct += not found
        sys.stdout.write(f"{receipt.id}  {'fully correct' if not found else f'{len(found)} mismatches'}\n")
        sys.stdout.writelines(f"  {line}\n" for line in found)
    sys.stdout.write(f"{GEMINI_READER}: {fully_correct}/{len(receipts)} fully correct\n")


if __name__ == "__main__":
    main()
