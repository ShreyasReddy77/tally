"""An upload: a visitor's own receipt photo, read by the real readers.

Hides everything between the file they sent and a receipt they can open: what counts as a photo, how it is kept, and what
a failed reading costs. A file it does not take is an HTTPException with the words the visitor sees.
"""

import hashlib
from email.utils import format_datetime
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps

from tally import llm, storage
from tally.check import check_receipt

MAX_PIXELS = 50_000_000
# Pure noise at this size is 3.6 MB as JPEG: under aicredits.in's 5 MiB for a message and Vercel's 4.5 MB for an answer.
MAX_SIDE = 2000

NOT_A_PHOTO = (
    "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. "
    "An iPhone's HEIC photo has to be saved as JPEG first."
)
TOO_MANY_PIXELS = "This photo is over 50 megapixels. Save it smaller and try again."
CAP_REACHED = f"All {storage.UPLOADS_A_DAY} uploads of today are used."
NO_ANSWER = (
    "The AI readers did not answer. Tally kept nothing of your photo. Try again later, or open a sample receipt."
)


def read_upload(visitor: str, file: bytes) -> storage.Upload:
    """Read the visitor's photo and save the verdict. The same file again gives the same upload and spends nothing;
    while the first one is still being read, that upload has no verdict yet.

    A reading that fails leaves no row. It keeps its place in the daily cap unless surely nothing was paid.
    """
    content_hash = hashlib.sha256(file).hexdigest()
    photo = as_photo(file)  # before the claim: a refused file costs nothing
    try:
        receipt_id = storage.claim_upload(visitor, content_hash, photo)
    except storage.DailyCapReachedError as error:
        opens = format_datetime(storage.uploads_left().opens_at, usegmt=True)
        raise HTTPException(429, CAP_REACHED, {"Retry-After": opens}) from error
    if receipt_id:
        _read(receipt_id, photo)
    upload = storage.find_upload(visitor, content_hash)
    if upload is None:  # a second tap whose first one has just failed
        raise HTTPException(503, NO_ANSWER)
    return upload


def _read(receipt_id: str, photo: bytes) -> None:
    saved = False
    with llm.for_a_visitor(on_call=lambda: storage.count_call(receipt_id)) as visit:
        try:
            storage.finish_upload(receipt_id, check_receipt(photo))
            saved = True
        except llm.NoAnswer as error:
            raise HTTPException(503, NO_ANSWER) from error
        finally:
            if not saved:
                storage.drop_upload(receipt_id, give_back=not visit.maybe_paid)


def as_photo(file: bytes) -> bytes:
    """The photo as Tally keeps it and shows it to the readers: an upright JPEG with none of the file's metadata."""
    jpeg = BytesIO()
    try:
        # The content decides, not the name, and no decoder but these three can be reached.
        with Image.open(BytesIO(file), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:  # known from the header: nothing is decoded yet
                raise HTTPException(415, TOO_MANY_PIXELS)
            image.load()
            image.getexif()  # Pillow keeps what it read here, so the photo can still be turned
            image.info.clear()  # else a comment is saved again, and an odd camera's EXIF stops the turning
            photo = ImageOps.exif_transpose(image).convert("RGB")
        photo.thumbnail((MAX_SIDE, MAX_SIDE))
        photo.save(jpeg, "JPEG", quality=llm.JPEG_QUALITY)
    except HTTPException:
        raise
    except Image.DecompressionBombError as error:  # Pillow's own limit, which it checks before we can
        raise HTTPException(415, TOO_MANY_PIXELS) from error
    except Exception as error:  # on broken files Pillow raises nearly anything, AttributeError too
        raise HTTPException(415, NOT_A_PHOTO) from error
    return jpeg.getvalue()
