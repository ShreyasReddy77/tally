import json
import struct
import zlib
from io import BytesIO
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from conftest import FakeLangfuse, FakeProvider, png
from fastapi import HTTPException
from PIL import ExifTags, Image

from tally import llm
from tally.check import check_receipt
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.upload import as_photo

PHOTO = png(40, 60)


def fields(total: int = 23_000) -> str:
    """A reader's answer whose sums add up."""
    item = {"name": "Kopi Susu", "quantity": 1, "price": total}
    blank = dict.fromkeys(("subtotal", "tax", "service_charge", "discount"))
    return json.dumps({"line_items": [item], **blank, "total": total})


@pytest.fixture(autouse=True)
def readers(provider: FakeProvider) -> None:
    """The readers differ and the vote sides with the second, so a receipt takes three calls and waits in the queue."""
    provider.answers = {FLASH_LITE_READER: fields(25_000), HAIKU_READER: fields(), GEMINI_VOTER: fields()}


def nothing() -> None:
    pass


def test_a_visitors_check_gives_up_in_time(provider: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    seconds = [0.0]  # a clock that only waiting moves
    waits: list[float] = []

    def wait(length: float) -> None:
        waits.append(length)
        seconds.append(length)

    monkeypatch.setattr(llm, "time", SimpleNamespace(monotonic=lambda: sum(seconds), sleep=wait))
    monkeypatch.setattr(llm, "VISITOR_RETRY_WAIT_SECONDS", 3)
    provider.meanwhile = lambda: seconds.append(48)  # each call takes 48 seconds
    provider.busy_answers = 1

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    # Busy until 48, asked again at 51, answered at 99. The second reader has 1 second left, the vote is never asked.
    assert provider.calls == [FLASH_LITE_READER, FLASH_LITE_READER, HAIKU_READER]
    assert provider.timeouts == [100, 49, 1]
    assert max(waits) == 3


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ConnectError])
def test_a_visitors_call_that_may_have_been_paid_is_not_sent_again(
    provider: FakeProvider, error: type[httpx.TransportError]
) -> None:
    provider.lost_calls = [error("no answer")]

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    assert len(provider.calls) == 1


def test_an_upload_leaves_no_trace_and_no_cache_file(
    provider: FakeProvider, langfuse: FakeLangfuse, capsys: pytest.CaptureFixture[str]
) -> None:
    with llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    assert langfuse.traces == []
    assert not llm.CACHE_DIR.exists()
    first, *others = capsys.readouterr().err.splitlines()
    assert first == f"upload: {FLASH_LITE_READER}, 9088 tokens, Rs 3.22, 0.0 s"
    assert len(others) == 2


def saved_as(kind: str, image: Image.Image, **options: Any) -> bytes:
    file = BytesIO()
    image.save(file, kind, **options)
    return file.getvalue()


def test_a_phone_photo_is_turned_upright_and_loses_its_metadata() -> None:
    lying = Image.new("RGB", (60, 40), "white")
    lying.paste("red", (0, 0, 60, 10))  # red along the top; turned a quarter clockwise it is on the right
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.ImageDescription] = "secret"
    exif.get_ifd(ExifTags.IFD.GPSInfo)[ExifTags.GPS.GPSLatitudeRef] = "S"
    file = saved_as("JPEG", lying, exif=exif, comment=b"secret", xmp=b"secret", quality=95)
    assert file.count(b"secret") == 3

    photo = as_photo(file)

    with Image.open(BytesIO(photo)) as kept:
        assert (kept.format, kept.size) == ("JPEG", (40, 60))
        assert kept.convert("RGB").getpixel((37, 30)) == pytest.approx((254, 0, 0), abs=6)
        assert dict(kept.getexif()) == {}
    assert b"secret" not in photo


def test_a_camera_with_odd_metadata_is_no_reason_to_refuse_a_photo() -> None:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6
    exif[ExifTags.Base.XResolution] = 72.0
    file = saved_as("JPEG", Image.new("RGB", (60, 40)), exif=exif)
    odd = file.replace(b"\x01\x1a\x00\x05", b"\x01\x1a\x00\x02")  # says "text": Pillow reads it, but cannot write it

    with Image.open(BytesIO(as_photo(odd))) as kept:
        assert kept.size == (40, 60)


def png_header(width: int, height: int) -> bytes:
    """A PNG that says how large it is, with nothing after that: decoding it fails."""
    size = b"IHDR" + struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = b"IDAT"
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(chunk) - 4) + chunk + struct.pack(">I", zlib.crc32(chunk)) for chunk in (size, data)
    )


@pytest.mark.parametrize("height", [5_001, 30_000])  # the second is past Pillow's own limit too
def test_a_photo_with_too_many_pixels_is_refused_before_it_is_decoded(height: int) -> None:
    with pytest.raises(HTTPException) as refused:
        as_photo(png_header(10_000, height))
    assert (refused.value.status_code, refused.value.detail) == (
        415,
        "This photo is over 50 megapixels. Save it smaller and try again.",
    )

    with pytest.raises(HTTPException, match="cannot read this file as a photo"):
        as_photo(png_header(10_000, 5_000))  # 50 megapixels are allowed, so this one is decoded


def test_a_large_photo_is_kept_at_2000_pixels() -> None:
    with Image.open(BytesIO(as_photo(png(1000, 3000)))) as kept:
        assert kept.size == (667, 2000)
    with Image.open(BytesIO(as_photo(png(1500, 2000)))) as kept:
        assert kept.size == (1500, 2000)
