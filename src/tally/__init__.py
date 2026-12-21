"""Tally: reads receipts for a fictional expense-claims desk and decides which need a human."""

from pathlib import Path

# Anchored to the project folder, not the current directory.
PROJECT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_DIR / "data"  # local data (CORD files, model cache), gitignored
