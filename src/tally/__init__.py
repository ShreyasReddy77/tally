"""Tally: reads receipts for a fictional expense-claims desk and decides which need a human."""

from pathlib import Path

# Local data (CORD files, model cache), gitignored; anchored to the project folder, not the current directory.
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
