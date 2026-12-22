"""Save the sample receipts in the database, from a saved run: no model call.

Usage: uv run python -m tally.seed (with DATABASE_URL set)
"""

import sys
from collections.abc import Sequence
from pathlib import Path

from tally import llm
from tally.cord import load_split
from tally.receipt import FIELD_NAMES, EvalRecord
from tally.run import RUNS_DIR
from tally.scoring import label_mismatches
from tally.storage import Sample, save_sample

SAMPLES_RUN = RUNS_DIR / "dev-100.jsonl"
# Chosen by eye: no readable name, face, phone or card number. Why each one is here: learn/plans/slice-04.md.
SAMPLE_IDS = ("dev-000", "dev-008", "dev-014", "dev-021", "dev-028", "dev-049", "dev-069", "dev-095")


def seed(sample_ids: Sequence[str], run: Path) -> None:
    """Save these dev receipts with their verdicts from the saved run. Again gives the same rows, never a second copy."""
    records = [EvalRecord.model_validate_json(line) for line in run.read_text(encoding="utf-8").splitlines()]
    verdicts = {record.receipt_id: record.verdict for record in records}
    receipts = {receipt.id: receipt for receipt in load_split("dev")}  # dev only: the test split stays sealed (T1)
    for sample_id in sample_ids:
        receipt, verdict = receipts[sample_id], verdicts[sample_id]
        wrong = {mismatch.field for mismatch in label_mismatches(verdict.fields, receipt.label)}
        sample = Sample(
            receipt_id=sample_id, verdict=verdict, mismatched_fields=[name for name in FIELD_NAMES if name in wrong]
        )
        save_sample(sample, llm._as_jpeg(receipt.image))  # what the readers saw: the PNGs reach 11 MB


if __name__ == "__main__":
    seed(SAMPLE_IDS, SAMPLES_RUN)
    sys.stdout.write(f"saved {len(SAMPLE_IDS)} samples\n")
