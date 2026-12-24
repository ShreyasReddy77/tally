"""An upload: a visitor's own receipt photo, read by the real readers.

Hides everything between the file they sent and a receipt they can open: what counts as a photo, how it is kept, and what
a failed reading costs. A file it does not take is an HTTPException with the words the visitor sees.
"""

from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps

from tally.llm import JPEG_QUALITY

MAX_PIXELS = 50_000_000
# Pure noise at this size is 3.6 MB as JPEG: under aicredits.in's 5 MiB for a message and Vercel's 4.5 MB for an answer.
MAX_SIDE = 2000

NOT_A_PHOTO = (
    "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. "
    "An iPhone's HEIC photo has to be saved as JPEG first."
)
TOO_MANY_PIXELS = "This photo is over 50 megapixels. Save it smaller and try again."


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
        photo.save(jpeg, "JPEG", quality=JPEG_QUALITY)
    except HTTPException:
        raise
    except Image.DecompressionBombError as error:  # Pillow's own limit, which it checks before we can
        raise HTTPException(415, TOO_MANY_PIXELS) from error
    except Exception as error:  # on broken files Pillow raises nearly anything, AttributeError too
        raise HTTPException(415, NOT_A_PHOTO) from error
    return jpeg.getvalue()
