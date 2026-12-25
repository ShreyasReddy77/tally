"""An upload: a visitor's own receipt photo, read by the real readers.

Hides everything between the file they sent and a receipt they can open: what counts as a photo, how it is kept, and what
a failed reading costs. A file it does not take is an HTTPException with the words the visitor sees.
"""

import hashlib
import threading
from email.utils import format_datetime
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps

from tally import llm, storage
from tally.check import check_receipt
from tally.duplicates import points_apart, same_items, same_total, similar_photos
from tally.receipt import ReceiptFields

MAX_PIXELS = 50_000_000
# Pure noise at this size is 3.6 MB as JPEG: under aicredits.in's 5 MiB for a message and Vercel's 4.5 MB for an answer.
MAX_SIDE = 2000
# One 50 megapixel photo takes hundreds of MB while it is decoded, so one at a time.
# shortcut: per process only, a lower MAX_PIXELS if a Vercel function runs out of memory
_decoding = threading.Lock()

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
        _read(visitor, receipt_id, photo)
    upload = storage.find_upload(visitor, content_hash)
    if upload is None:  # a second tap whose first one has just failed
        raise HTTPException(503, NO_ANSWER)
    return upload


def _read(visitor: str, receipt_id: str, photo: bytes) -> None:
    saved = False
    with llm.for_a_visitor(receipt_id, on_call=lambda: storage.count_call(receipt_id)) as visit:
        try:
            verdict = check_receipt(photo)
            storage.finish_upload(receipt_id, verdict, _earlier_receipt(visitor, photo, verdict.fields))
            saved = True
        except llm.NoAnswer as error:
            raise HTTPException(503, NO_ANSWER) from error
        finally:
            if not saved:
                storage.drop_upload(receipt_id, give_back=not visit.maybe_paid)


def _earlier_receipt(visitor: str, photo: bytes, fields: ReceiptFields) -> str | None:
    """The oldest of the visitor's own uploads that this one repeats. Another visitor's is never named: it would tell that
    somebody else sent it.
    """
    # shortcut: two copies read at the same moment in two tabs do not see each other, a lock per visitor if that is seen
    for earlier in reversed(storage.list_uploads(visitor)):
        read = earlier.verdict.fields if earlier.verdict else None
        if read and same_total(read, fields) and same_items(read, fields):
            image = storage.load_upload_image(visitor, earlier.receipt_id)
            if image and similar_photos(points_apart(image, photo)):
                return earlier.receipt_id
    return None


def as_photo(file: bytes) -> bytes:
    """The photo as Tally keeps it and shows it to the readers: an upright JPEG with none of the file's metadata, and white
    where the file is see-through."""
    jpeg = BytesIO()
    try:
        # The content decides, not the name, and no decoder but these three can be reached.
        with _decoding, Image.open(BytesIO(file), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > MAX_PIXELS:  # known from the header: nothing is decoded yet
                raise HTTPException(415, TOO_MANY_PIXELS)
            image.load()
            image.getexif()  # Pillow keeps what it read here, so the photo can still be turned
            see_through = image.info.get("transparency")
            image.info.clear()  # else a comment is saved again, and an odd camera's EXIF stops the turning
            if see_through is not None:
                image.info["transparency"] = see_through  # which colour of a PNG is not to be seen
            photo = ImageOps.exif_transpose(image)
            if photo.mode == "I;16":  # 16-bit grey: Pillow would make everything above 255 white
                photo = photo.point(lambda grey: grey / 256)
            elif photo.has_transparency_data:  # else black ink on nothing becomes black on black
                photo = photo.convert("RGBA")
                photo = Image.alpha_composite(Image.new("RGBA", photo.size, "white"), photo)
            photo = photo.convert("RGB")
            photo.thumbnail((MAX_SIDE, MAX_SIDE))
        photo.save(jpeg, "JPEG", quality=llm.JPEG_QUALITY)
    except HTTPException:
        raise
    except Image.DecompressionBombError as error:  # Pillow's own limit, which it checks before we can
        raise HTTPException(415, TOO_MANY_PIXELS) from error
    except Exception as error:  # on broken files Pillow raises nearly anything, AttributeError too
        raise HTTPException(415, NOT_A_PHOTO) from error
    return jpeg.getvalue()
