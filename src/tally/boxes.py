"""The image boxes: where a verdict's doubtful fields are printed on the photo, found by one small model call.

Hides the square canvas, the prompt and the model's own coordinates. A box is a hint for the reviewer: it never changes
a field or the outcome. Usage: uv run --env-file .env python -m tally.boxes (after tally.seed)
"""

import sys
from io import BytesIO
from math import ceil

from PIL import Image
from pydantic import BaseModel, ValidationError

from tally import llm
from tally.reader import FLASH_LITE_READER
from tally.receipt import AMOUNT_FIELDS, FieldBox, FieldName, Verdict
from tally.review import doubtful_items
from tally.storage import list_samples, load_image, save_boxes

BOX_SCALE = 1000  # Gemini gives every box from 0 to 1000 over the whole image, whatever its shape
AMOUNT_WORDS: dict[FieldName, str] = {
    "subtotal": "Subtotal",
    "tax": "Tax",
    "service_charge": "Service charge",
    "discount": "Discount",
    "total": "Total to pay",
}
BOX_PROMPT = """\
This is a photo of a shop or restaurant receipt from Indonesia. Find where each numbered entry below is printed on it.

{entries}

Answer once per entry, in order. printed is the text of the printed line it stands on, copied exactly. box_2d is \
[ymin, xmin, ymax, xmax] of that same line, normalised to 0-1000 over the whole photo. Use null for both when the \
entry is not printed.
"""


class FoundBox(BaseModel):
    number: int
    printed: str | None  # never read: the model writes the line's text before its box, as in the trial
    box_2d: list[int] | None


class FoundBoxes(BaseModel):
    boxes: list[FoundBox]


def find_boxes(photo: bytes, verdict: Verdict) -> list[FieldBox]:
    """The places of the doubtful fields that have a value, as shares of the photo. Boxes that make no sense are left out."""
    asked = _asked_for(verdict)
    if not asked:
        return []
    canvas, width_share, height_share = _on_a_square(photo)
    entries = "\n".join(f"{number}. {entry}" for number, (_, _, entry) in enumerate(asked, 1))
    try:
        answer = llm.ask(FLASH_LITE_READER, BOX_PROMPT.format(entries=entries), canvas, FoundBoxes)
    except ValidationError:
        return []  # an off-shape answer: the review screen works without boxes
    found = {box.number: box.box_2d for box in answer.boxes}

    boxes = []
    for number, (field, place, _) in enumerate(asked, 1):
        corners = found.get(number)
        if corners is None or len(corners) != 4:
            continue
        ymin, xmin, ymax, xmax = corners
        # Rounded up: the edge of the photo can fall between two of the model's whole numbers.
        if not (
            0 <= xmin < xmax <= ceil(BOX_SCALE * width_share) and 0 <= ymin < ymax <= ceil(BOX_SCALE * height_share)
        ):
            continue
        left, right = (min(corner / BOX_SCALE / width_share, 1) for corner in (xmin, xmax))
        top, bottom = (min(corner / BOX_SCALE / height_share, 1) for corner in (ymin, ymax))
        boxes.append(FieldBox(field=field, item=place, left=left, top=top, width=right - left, height=bottom - top))
    return boxes


def save_queue_boxes() -> None:
    """Find and save the boxes of every sample in the review queue. A second run is answered from the cache."""
    for sample in list_samples():
        if sample.verdict.outcome != "review queue":
            continue
        photo = load_image(sample.receipt_id)
        assert photo is not None  # a sample is always saved with its photo
        boxes = find_boxes(photo, sample.verdict)
        save_boxes(sample.receipt_id, boxes)
        sys.stdout.write(f"{sample.receipt_id}: boxes saved: {len(boxes)}\n")


def _asked_for(verdict: Verdict) -> list[tuple[FieldName, int | None, str]]:
    """Each doubtful field that has a value, the place of its line item, and the words the model is given for it."""
    asked: list[tuple[FieldName, int | None, str]] = []
    for place in doubtful_items(verdict):
        item = verdict.fields.line_items[place]
        price = "" if item.price is None else f", {item.price:,}"
        asked.append(("line_items", place, f'Item "{item.name}"{price}'))
    for amount in AMOUNT_FIELDS:
        value = getattr(verdict.fields, amount)
        if amount in verdict.doubtful and value is not None:
            asked.append((amount, None, f"{AMOUNT_WORDS[amount]}, {value:,}"))
    return asked


def _on_a_square(photo: bytes) -> tuple[bytes, float, float]:
    """The photo on a black square, and the share of its width and height the photo takes up.

    On tall photos some boxes sat about one line off; on a square far fewer do (trial in learn/plans/slice-06.md).
    """
    with Image.open(BytesIO(photo)) as image:
        side = max(image.size)
        square = Image.new("RGB", (side, side))
        square.paste(image, (0, 0))
        width_share, height_share = image.width / side, image.height / side
    canvas = BytesIO()
    square.save(canvas, "PNG")
    return canvas.getvalue(), width_share, height_share


if __name__ == "__main__":
    save_queue_boxes()
