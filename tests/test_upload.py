import hashlib
import json
import struct
import threading
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, tzinfo
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

import httpx
import pytest
from conftest import FakeLangfuse, FakeProvider, png
from fastapi import HTTPException
from PIL import ExifTags, Image

from tally import llm, storage
from tally.check import check_receipt
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.upload import as_photo, read_upload

PHOTO = png(40, 60)
VISITOR, OTHER = "a" * 32, "b" * 32


def fields(total: int = 23_000) -> str:
    """A reader's answer whose sums add up."""
    item = {"name": "Kopi Susu", "quantity": 1, "price": total}
    blank = dict.fromkeys(("subtotal", "tax", "service_charge", "discount"))
    return json.dumps({"line_items": [item], **blank, "total": total})


@pytest.fixture(autouse=True)
def readers(provider: FakeProvider) -> None:
    """The readers differ and the vote sides with the second, so a receipt takes three calls and waits in the queue."""
    provider.answers = {FLASH_LITE_READER: fields(25_000), HAIKU_READER: fields(), GEMINI_VOTER: fields()}


@pytest.fixture(autouse=True)
def database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'tally.db').as_posix()}")
    storage.uploads_left()  # makes the tables, as on the live site: a test's threads would race to make them


@pytest.fixture
def set_clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[datetime], None]:
    """Stops the database's clock at a moment."""

    def stop_at(moment: datetime) -> None:
        class StoppedClock(datetime):
            @classmethod
            def now(cls, tz: tzinfo | None = None) -> Self:
                return cls.fromisoformat(moment.isoformat())

        monkeypatch.setattr(storage, "datetime", StoppedClock)

    return stop_at


def left() -> int:
    return storage.uploads_left().left_today


def refusal_of(visitor: str, file: bytes) -> tuple[int, str]:
    with pytest.raises(HTTPException) as refused:
        read_upload(visitor, file)
    return refused.value.status_code, refused.value.detail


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


NOON = datetime(2026, 12, 24, 12, tzinfo=UTC)
NO_ANSWER = (
    503,
    "The AI readers did not answer. Tally kept nothing of your photo. Try again later, or open a sample receipt.",
)


def test_the_same_image_again_gives_the_same_receipt(provider: FakeProvider) -> None:
    provider.answers[FLASH_LITE_READER] = fields()  # the readers agree: two calls

    first, again = read_upload(VISITOR, PHOTO), read_upload(VISITOR, PHOTO)

    assert first.verdict is not None
    assert again == first
    assert storage.list_uploads(VISITOR) == [first]
    assert (first.calls, len(provider.calls), left()) == (2, 2, 19)


def test_a_second_tap_while_the_first_is_read_spends_nothing(provider: FakeProvider) -> None:
    asked, answer = threading.Event(), threading.Event()

    def hold() -> None:
        asked.set()
        assert answer.wait(30)

    provider.meanwhile = hold
    with ThreadPoolExecutor(1) as browser:
        first = browser.submit(read_upload, VISITOR, PHOTO)
        try:
            assert asked.wait(30)
            second = read_upload(VISITOR, PHOTO)
        finally:
            answer.set()

    assert (second.verdict, second.calls) == (None, 1)
    assert first.result().receipt_id == second.receipt_id
    assert (len(provider.calls), left()) == (3, 19)


def test_of_many_taps_at_the_same_moment_one_is_read(provider: FakeProvider) -> None:
    with ThreadPoolExecutor(8) as taps:
        uploads = list(taps.map(lambda _: read_upload(VISITOR, PHOTO), range(8)))

    assert len({upload.receipt_id for upload in uploads}) == 1
    assert (len(provider.calls), left()) == (3, 19)


def test_the_same_image_from_another_visitor_is_read_anew(provider: FakeProvider) -> None:
    first, second = read_upload(VISITOR, PHOTO), read_upload(OTHER, PHOTO)

    assert first.receipt_id != second.receipt_id
    assert (second.calls, len(provider.calls), left()) == (3, 6, 18)


def test_the_21st_upload_of_the_day_is_refused(provider: FakeProvider, set_clock: Callable[[datetime], None]) -> None:
    set_clock(NOON.replace(hour=23, minute=59))
    first, *_ = [read_upload(VISITOR, png(width, 9)) for width in range(1, 21)]
    calls = len(provider.calls)

    with pytest.raises(HTTPException) as refused:
        read_upload(OTHER, PHOTO)

    assert (refused.value.status_code, refused.value.detail) == (429, "All 20 uploads of today are used.")
    assert refused.value.headers == {"Retry-After": "Fri, 25 Dec 2026 00:00:00 GMT"}
    assert (len(provider.calls), storage.list_uploads(OTHER), left()) == (calls, [], 0)
    assert read_upload(VISITOR, png(1, 9)) == first  # sent before, so it is still answered

    set_clock(NOON + timedelta(hours=12))
    assert read_upload(OTHER, PHOTO).verdict is not None
    assert left() == 19


def test_simultaneous_uploads_never_pass_the_cap(provider: FakeProvider) -> None:
    def outcome(width: int) -> int:
        try:
            read_upload(f"{width:032x}", png(width, 9))
        except HTTPException as refused:
            return refused.status_code
        return 200

    with ThreadPoolExecutor(25) as visitors:
        outcomes = sorted(visitors.map(outcome, range(1, 26)))

    assert outcomes == [200] * 20 + [429] * 5
    assert (len(provider.calls), left()) == (60, 0)


@pytest.mark.parametrize("trouble", ["no credit", "busy", "not reached"])
def test_when_the_readers_do_not_answer_nothing_is_kept(provider: FakeProvider, trouble: str) -> None:
    if trouble == "no credit":
        provider.credit = threading.Semaphore(0)
    elif trouble == "busy":
        provider.busy_answers = 2
    else:
        provider.lost_calls = [httpx.ConnectError("no route")]

    assert refusal_of(VISITOR, PHOTO) == NO_ANSWER

    assert (storage.list_uploads(VISITOR), left()) == ([], 20)
    provider.credit = threading.Semaphore(100)
    assert read_upload(VISITOR, PHOTO).verdict is not None  # the same photo can be sent again


@pytest.mark.parametrize("trouble", ["reader 2 refused", "timeout", "connection lost", "gateway timeout"])
def test_a_reading_that_was_partly_paid_counts(provider: FakeProvider, trouble: str) -> None:
    if trouble == "reader 2 refused":
        provider.credit = threading.Semaphore(1)
    elif trouble == "gateway timeout":
        provider.busy_answers, provider.busy_status = 1, 504
    else:
        provider.lost_calls = [{"timeout": httpx.ReadTimeout, "connection lost": httpx.ReadError}[trouble]("gone")]

    assert refusal_of(VISITOR, PHOTO) == NO_ANSWER

    assert (storage.list_uploads(VISITOR), left()) == ([], 19)


def test_a_missing_key_keeps_nothing_and_spends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AICREDITS_API_KEY")

    with pytest.raises(RuntimeError, match="AICREDITS_API_KEY is not set"):
        read_upload(VISITOR, PHOTO)

    assert (storage.list_uploads(VISITOR), left()) == ([], 20)


def test_a_dead_reading_can_be_sent_again(set_clock: Callable[[datetime], None]) -> None:
    content_hash = hashlib.sha256(PHOTO).hexdigest()
    set_clock(NOON)
    dead = storage.claim_upload(VISITOR, content_hash, b"photo")  # and the function is killed here
    assert dead is not None
    set_clock(NOON + timedelta(minutes=4, seconds=59))
    assert [upload.receipt_id for upload in storage.list_uploads(VISITOR)] == [dead]

    set_clock(NOON + timedelta(minutes=5))

    assert storage.list_uploads(VISITOR) == []
    assert storage.load_upload_image(VISITOR, dead) is None
    again = read_upload(VISITOR, PHOTO)
    assert again.receipt_id != dead
    assert (storage.list_uploads(VISITOR), left()) == ([again], 18)  # the dead one may have been paid
