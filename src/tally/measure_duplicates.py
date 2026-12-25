"""Measure the near-duplicate check on dev: altered copies that should be flagged, and different receipts that should not.

Synthetic: Tally makes the copies itself, of the even-numbered receipts, since the limits were picked on the odd ones. The
other pairs are real receipts with the same label total. The originals' readings are those of the published dev run.

Usage: uv run --env-file .env python -m tally.measure_duplicates
The first run pays for reading the copies (about Rs 20) and saves the records in runs/. After a stop the same command
goes on from the cache. Once they are saved it only counts, with no key: uv run python -m tally.measure_duplicates
With --save it also puts the counts in the database for the site (DATABASE_URL set).
"""

import argparse
import json
import random
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from itertools import combinations
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from tally import llm
from tally.check import check_receipt
from tally.cord import load_split
from tally.duplicates import points_apart, same_items, same_total, similar_photos
from tally.freeze import setup_hash
from tally.matching import mismatches
from tally.receipt import EvalRecord, Receipt, ReceiptFields
from tally.run import RECEIPTS_AT_ONCE, RUNS_DIR, save_run
from tally.score import share
from tally.storage import DuplicateCounts, DuplicateReport, save_duplicate_report
from tally.upload import as_photo

COMMAND = "uv run python -m tally.measure_duplicates"
ORIGINALS_RUN = "dev-100.jsonl"
# CORD has these two receipts in dev twice. Counted apart: they are no altered copies, and no different receipts.
REPEATS = (("dev-016", "dev-038"), ("dev-027", "dev-044"))

# How much a copy is altered at most. Every copy gets all of it at once, each by its own random part.
TURN_DEGREES = 3
CUT_OFF = 0.05  # of each side
TILT = 0.04
BRIGHTNESS = 0.25
CONTRAST = 0.2
SMALLEST_SIZE = 0.5
BLUR = 1
JPEG_QUALITIES = (40, 85)
GREY = (128, 128, 128)  # what a turn or a tilt uncovers


class CopyRecord(EvalRecord):
    """What the readers read on the altered copy of a dev receipt, and how far its photo is from the original's."""

    points: int  # of the 256 of the image hash


@dataclass
class Pair:
    """Two receipts to compare."""

    name: str
    first: ReceiptFields
    second: ReceiptFields
    points: int


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true", help="put the counts in the database, for the site")
    args = parser.parse_args()

    receipts = load_split("dev")  # dev only: the test split stays sealed (T1)
    photos = {receipt.id: as_photo(receipt.image) for receipt in receipts}
    second_photos = {second for _, second in REPEATS}
    copied = [receipt.id for receipt in receipts[::2] if receipt.id not in second_photos]
    path = RUNS_DIR / f"duplicates-{len(copied)}.jsonl"
    if not path.exists():
        _read_copies(copied, photos, path)

    copies = [CopyRecord.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()]
    lines = (RUNS_DIR / ORIGINALS_RUN).read_text(encoding="utf-8").splitlines()
    originals = {record.receipt_id: record.verdict.fields for record in map(EvalRecord.model_validate_json, lines)}

    def pair(first: str, second: str) -> Pair:
        points = points_apart(photos[first], photos[second])
        return Pair(f"{first} and {second}", originals[first], originals[second], points)

    copy_pairs = [
        Pair(copy.receipt_id, originals[copy.receipt_id], copy.verdict.fields, copy.points) for copy in copies
    ]
    same_total_pairs = [pair(*ids) for ids in _same_total_ids(receipts, second_photos)]
    repeat_pairs = [pair(*ids) for ids in REPEATS]
    report = DuplicateReport(
        command=COMMAND, copies=_count(copy_pairs), same_total=_count(same_total_pairs), repeats=_count(repeat_pairs)
    )
    flags = report.copies.flagged + report.same_total.flagged
    out = [
        f"command: {COMMAND}",
        _line("altered copies", report.copies),
        _line("different receipts with the same total", report.same_total),
        _line("receipts that are in dev twice", report.repeats),
        f"precision: {share(report.copies.flagged, flags)} of the flags are right",
        f"recall: {share(report.copies.flagged, report.copies.pairs)} of the altered copies are flagged",
        "missed:",
        *(f"  {missed.name}: {'; '.join(why)}" for missed in copy_pairs + repeat_pairs if (why := _reasons(missed))),
        "wrongly flagged:",
        *(f"  {flagged.name}" for flagged in same_total_pairs if not _reasons(flagged)),
    ]
    sys.stdout.write("\n".join(out) + "\n")

    if args.save:
        if [copy.receipt_id for copy in copies] != copied or {copy.setup_hash for copy in copies} != {setup_hash()}:
            sys.exit(f"Not saved: {path.name} does not hold each of the {len(copied)} copies, read with today's setup.")
        save_duplicate_report(report)
        sys.stdout.write("saved the near-duplicate report\n")


def altered(photo: bytes, seed: str) -> bytes:
    """The photo as if somebody had sent it again: turned, cut, tilted, in other light, smaller, blurred and saved anew.

    The same seed gives the same bytes, so a second run finds its answers in the cache. No noise: Pillow's has no seed.
    """
    draw = random.Random(seed)
    with Image.open(BytesIO(photo)) as original:
        copy = original.rotate(
            draw.uniform(-TURN_DEGREES, TURN_DEGREES), Image.Resampling.BICUBIC, expand=True, fillcolor=GREY
        )
    left, top, right, bottom = (draw.uniform(0, CUT_OFF) for _ in range(4))
    width, height = copy.size
    copy = copy.crop((int(width * left), int(height * top), int(width * (1 - right)), int(height * (1 - bottom))))
    copy = _tilted(copy, draw.uniform(0, TILT))
    copy = ImageEnhance.Brightness(copy).enhance(draw.uniform(1 - BRIGHTNESS, 1 + BRIGHTNESS))
    copy = ImageEnhance.Contrast(copy).enhance(draw.uniform(1 - CONTRAST, 1 + CONTRAST))
    size = draw.uniform(SMALLEST_SIZE, 1)
    copy = copy.resize((int(copy.width * size), int(copy.height * size)))
    copy = copy.filter(ImageFilter.GaussianBlur(draw.uniform(0, BLUR)))
    jpeg = BytesIO()
    copy.save(jpeg, "JPEG", quality=draw.randint(*JPEG_QUALITIES))
    return jpeg.getvalue()


def _tilted(photo: Image.Image, tilt: float) -> Image.Image:
    """As if the camera was held at an angle."""
    width, height = photo.size
    # Where the four corners of the copy come from, clockwise from the top left.
    x0, y0 = width * tilt, height * tilt * 0.5
    x1, y1 = width * (1 - tilt * 0.3), 0
    x2, y2 = width, height
    x3, y3 = 0, height * (1 - tilt * 0.4)
    # The perspective through four points, in the closed form of Heckbert's "Fundamentals of Texture Mapping" (1989).
    sum_x, sum_y = x0 - x1 + x2 - x3, y0 - y1 + y2 - y3
    scale = (x1 - x2) * (y3 - y2) - (x3 - x2) * (y1 - y2)
    across = (sum_x * (y3 - y2) - (x3 - x2) * sum_y) / scale
    down = ((x1 - x2) * sum_y - sum_x * (y1 - y2)) / scale
    perspective = (
        (x1 - x0 + across * x1) / width,
        (x3 - x0 + down * x3) / height,
        x0,
        (y1 - y0 + across * y1) / width,
        (y3 - y0 + down * y3) / height,
        y0,
        across / width,
        down / height,
    )
    return photo.transform(
        photo.size, Image.Transform.PERSPECTIVE, perspective, Image.Resampling.BICUBIC, fillcolor=GREY
    )


def _read_copies(receipt_ids: Sequence[str], photos: dict[str, bytes], path: Path) -> None:
    """Make the copy of each receipt, let the real readers read it, and save the records when all are read."""
    setup = setup_hash()

    def read(receipt_id: str) -> CopyRecord:
        copy = as_photo(altered(photos[receipt_id], receipt_id))  # as an upload is kept
        points = points_apart(photos[receipt_id], copy)
        return CopyRecord(receipt_id=receipt_id, verdict=check_receipt(copy), setup_hash=setup, points=points)

    # To stderr, which is never held back: whoever watches the money sees each line at once.
    sys.stderr.write(f"Rs {_rupees_in_the_call_log():.2f} in the call log before the first copy\n")
    records = []
    with ThreadPoolExecutor(RECEIPTS_AT_ONCE) as pool:
        # The loop alone holds the map: when Ctrl+C ends it, the copies not yet begun are cancelled and never paid for.
        for record in pool.map(read, receipt_ids):
            records.append(record)
            rupees = _rupees_in_the_call_log()
            sys.stderr.write(f"{record.receipt_id}  {record.points} points  Rs {rupees:.2f} in the call log\n")
    save_run(path, records)


def _rupees_in_the_call_log() -> float:
    """What every call from this laptop has cost, those of earlier runs too."""
    log = llm.CACHE_DIR / "calls.jsonl"
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    return sum(json.loads(line).get("cost") or 0 for line in lines)


def _same_total_ids(receipts: list[Receipt], second_photos: set[str]) -> list[tuple[str, str]]:
    """Different receipts with the same label total, without the pairs that the limits were picked on: both odd."""
    return [
        (first.id, second.id)
        for (first_number, first), (second_number, second) in combinations(enumerate(receipts), 2)
        if same_total(first.label, second.label)
        and not (first_number % 2 and second_number % 2)
        and not {first.id, second.id} & second_photos
    ]


def _count(pairs: list[Pair]) -> DuplicateCounts:
    return DuplicateCounts(
        pairs=len(pairs),
        by_total=sum(same_total(pair.first, pair.second) for pair in pairs),
        by_items=sum(same_items(pair.first, pair.second) for pair in pairs),
        by_photo=sum(similar_photos(pair.points) for pair in pairs),
        flagged=sum(not _reasons(pair) for pair in pairs),
    )


def _reasons(pair: Pair) -> list[str]:
    """Why the pair is not flagged. Empty when it is."""
    reasons = []
    if not same_total(pair.first, pair.second):
        reasons.append(f"total {pair.first.total} and {pair.second.total}")
    if not same_items(pair.first, pair.second):
        found = [str(found) for found in mismatches(pair.second, pair.first) if found.field == "line_items"]
        reasons.append(", ".join(found))
    if not similar_photos(pair.points):
        reasons.append(f"photos {pair.points} points apart")
    return reasons


def _line(name: str, counts: DuplicateCounts) -> str:
    return (
        f"{name}: {counts.pairs} pairs, flagged {counts.flagged} "
        f"(by the total alone {counts.by_total}, the items alone {counts.by_items}, the photo alone {counts.by_photo})"
    )


if __name__ == "__main__":
    main()
