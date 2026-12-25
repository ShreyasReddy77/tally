"""The near-duplicate check: whether two receipts are one claim sent twice.

Hides the image hash and how much two readings of one paper may differ. The limits were picked on the odd-numbered dev
receipts and fixed before the measurement (learn/plans/slice-09.md): a change makes the published numbers untrue.
"""

from difflib import SequenceMatcher
from io import BytesIO

from PIL import Image

from tally.matching import normalise_text
from tally.receipt import ReceiptFields

NAMES_ALIKE = 0.6  # two readings of one paper differ a little: "1 MINERAL 600 ML" and "MINERAL 600 ML"
HASH_SIDE = 16
MAX_POINTS_APART = 76  # of the 256 points of the hash


def same_total(first: ReceiptFields, second: ReceiptFields) -> bool:
    """Both have a total, and it is the same one."""
    return first.total is not None and first.total == second.total


def same_items(first: ReceiptFields, second: ReceiptFields) -> bool:
    """The same prices in any order, blanks and zeros left out, and names that are much alike."""
    alike = SequenceMatcher(None, _names(first), _names(second), autojunk=False).ratio()
    return _prices(first) == _prices(second) and alike >= NAMES_ALIKE


def similar_photos(points: int) -> bool:
    """Whether photos this many points apart show the same paper."""
    return points <= MAX_POINTS_APART


def points_apart(first: bytes, second: bytes) -> int:
    """In how many of the 256 points the image hashes of two photos differ."""
    return sum(one != other for one, other in zip(_image_hash(first), _image_hash(second), strict=True))


def _prices(fields: ReceiptFields) -> list[int]:
    return sorted(item.price for item in fields.line_items if item.price)


def _names(fields: ReceiptFields) -> str:
    return "".join(sorted(normalise_text(item.name) for item in fields.line_items))


def _image_hash(photo: bytes) -> list[bool]:
    """dHash: in a tiny grey copy, whether each point is darker than the one to its right. Light and size hardly matter."""
    with Image.open(BytesIO(photo)) as image:
        grey = image.convert("L").resize((HASH_SIDE + 1, HASH_SIDE), Image.Resampling.LANCZOS).tobytes()
    rows = [grey[start : start + HASH_SIDE + 1] for start in range(0, len(grey), HASH_SIDE + 1)]
    return [row[column] < row[column + 1] for row in rows for column in range(HASH_SIDE)]
