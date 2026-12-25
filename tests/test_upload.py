import hashlib
import json
import sqlite3
import struct
import threading
import time
import traceback
import zlib
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta, tzinfo
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

import httpx
import pytest
from conftest import FakeLangfuse, FakeProvider, png, save_the_report
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import ExifTags, Image, ImageOps
from sqlalchemy.exc import DBAPIError

from tally import llm, storage
from tally.api import app
from tally.check import check_receipt
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.receipt import FieldBox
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


def new_visitor() -> TestClient:
    """A browser that opened the upload page. Over https, else the client would not send the Secure cookie back."""
    browser = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    assert browser.get("/api/uploads").status_code == 200
    return browser


@pytest.fixture
def client() -> TestClient:
    return new_visitor()


def rows(database: Path, *tables: str) -> dict[str, list[Any]]:
    """Every row of these tables, to compare them before and after. The API has no way to show boxes of any receipt."""
    with closing(sqlite3.connect(database)) as connection:
        return {table: connection.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall() for table in tables}


def nothing() -> None:
    pass


def test_a_visitors_check_gives_up_in_time(
    provider: FakeProvider, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seconds = [0.0]  # a clock that only waiting moves
    waits: list[float] = []

    def wait(length: float) -> None:
        waits.append(length)
        seconds.append(length)

    monkeypatch.setattr(llm, "time", SimpleNamespace(monotonic=lambda: sum(seconds), sleep=wait))
    monkeypatch.setattr(llm, "VISITOR_RETRY_WAIT_SECONDS", 3)
    provider.meanwhile = lambda: seconds.append(48)  # each call takes 48 seconds
    provider.busy_answers = 1

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor("up-1", nothing):
        check_receipt(PHOTO)

    # Busy until 48, asked again at 51, answered at 99. The second reader has 1 second left, the vote is never asked.
    assert provider.calls == [FLASH_LITE_READER, FLASH_LITE_READER, HAIKU_READER]
    assert provider.timeouts == [100, 49, 1]
    assert max(waits) == 3
    assert capsys.readouterr().err.splitlines()[-1] == f"upload up-1: {GEMINI_VOTER}, no time left, 0.0 s"


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ConnectError])
def test_a_visitors_call_that_got_no_answer_is_not_sent_again(
    provider: FakeProvider, error: type[httpx.TransportError]
) -> None:
    provider.lost_calls = [error("no answer")]

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor("up-1", nothing):
        check_receipt(PHOTO)

    assert len(provider.calls) == 1


def test_an_upload_leaves_no_trace_and_no_cache_file(
    client: TestClient, langfuse: FakeLangfuse, capsys: pytest.CaptureFixture[str]
) -> None:
    assert client.post("/api/uploads", content=PHOTO).status_code == 200

    assert langfuse.traces == []
    assert not llm.CACHE_DIR.exists()
    first, *others = capsys.readouterr().err.splitlines()
    receipt_id = client.get("/api/uploads").json()["uploads"][0]["receipt_id"]
    assert first == f"upload {receipt_id}: {FLASH_LITE_READER}, 9088 tokens, Rs 3.22, 0.0 s"
    assert len(others) == 2
    assert all(line.startswith(f"upload {receipt_id}: ") for line in others)


@pytest.mark.parametrize(
    ("trouble", "reason"),
    [
        ({"busy_answers": 1, "busy_status": 401}, "401"),
        ({"credit": threading.Semaphore(0)}, "402"),
        ({"busy_answers": 2}, "503"),
        ({"lost_calls": [httpx.ReadTimeout("slow")]}, "ReadTimeout"),
        ({"no_usage": True}, "KeyError"),
    ],
    ids=["wrong key", "no credit", "busy", "timeout", "unknown form"],
)
def test_a_failed_call_leaves_one_line_that_says_why(
    provider: FakeProvider, capsys: pytest.CaptureFixture[str], trouble: dict[str, Any], reason: str
) -> None:
    for name, value in trouble.items():
        setattr(provider, name, value)

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor("up-1", nothing):
        check_receipt(PHOTO)

    assert capsys.readouterr().err == f"upload up-1: {FLASH_LITE_READER}, {reason}, 0.0 s\n"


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


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_photo_lying_on_its_side_is_turned_in_every_format(kind: str) -> None:
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6

    photo = as_photo(saved_as(kind, Image.new("RGB", (60, 40)), exif=exif))

    with Image.open(BytesIO(photo)) as kept:
        assert kept.size == (40, 60)


@pytest.mark.parametrize("kind", ["PNG", "WEBP", "PNG with a palette", "PNG in grey"])
def test_a_see_through_photo_is_laid_on_white(kind: str) -> None:
    ink = (0, 0, 60, 10)  # along the top
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6  # turned a quarter clockwise, the ink is on the right
    if kind in ("PNG", "WEBP"):
        see_through = Image.new("RGBA", (60, 40), (0, 0, 0, 0))
        see_through.paste((0, 0, 0, 255), ink)
        file = saved_as(kind, see_through, exif=exif)
    else:  # one colour of the file is said to be see-through
        see_through = Image.new("L" if kind == "PNG in grey" else "P", (60, 40), 0)
        if see_through.mode == "P":
            see_through.putpalette([0, 0, 0, 2, 2, 2])
        see_through.paste(1, ink)
        file = saved_as("PNG", see_through, transparency=0, exif=exif)

    with Image.open(BytesIO(as_photo(file))) as kept:
        assert kept.size == (40, 60)
        assert kept.getpixel((10, 30)) == pytest.approx((255, 255, 255), abs=6)
        assert kept.getpixel((37, 30)) == pytest.approx((0, 0, 0), abs=6)


def test_a_photo_in_16_bit_grey_keeps_its_greys() -> None:
    grey = Image.new("I;16", (60, 40), 200 * 257)
    grey.paste(50 * 257, (0, 0, 60, 10))

    with Image.open(BytesIO(as_photo(saved_as("PNG", grey)))) as kept:
        assert kept.getpixel((30, 30)) == pytest.approx((200, 200, 200), abs=6)
        assert kept.getpixel((30, 3)) == pytest.approx((50, 50, 50), abs=6)


def test_photos_are_decoded_one_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    at_work, most = [0], [0]
    turn = ImageOps.exif_transpose

    def slowly(image: Image.Image) -> Image.Image:
        at_work[0] += 1
        most[0] = max(most[0], at_work[0])
        time.sleep(0.05)
        at_work[0] -= 1
        return turn(image)

    monkeypatch.setattr(ImageOps, "exif_transpose", slowly)

    with ThreadPoolExecutor(4) as visitors:
        list(visitors.map(as_photo, [PHOTO] * 4))

    assert most == [1]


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


def test_a_reading_that_fails_after_midnight_gives_its_place_back_to_the_day_before(
    provider: FakeProvider, set_clock: Callable[[datetime], None]
) -> None:
    before, after = NOON.replace(hour=23, minute=59), NOON + timedelta(hours=12)
    set_clock(after)
    read_upload(OTHER, PHOTO)
    set_clock(before)
    provider.meanwhile = lambda: set_clock(after)
    provider.lost_calls = [httpx.ConnectError("no route")]

    assert refusal_of(VISITOR, PHOTO) == NO_ANSWER

    assert left() == 19  # the other visitor's
    set_clock(before)
    assert left() == 20


def test_a_second_tap_whose_first_reading_dies_meanwhile_gets_the_words_of_a_failed_one(
    monkeypatch: pytest.MonkeyPatch, set_clock: Callable[[datetime], None]
) -> None:
    set_clock(NOON)
    storage.claim_upload(VISITOR, hashlib.sha256(PHOTO).hexdigest(), b"photo")
    looks = iter([NOON + timedelta(minutes=4, seconds=59), NOON + timedelta(minutes=5)])

    class LastSeconds(datetime):
        """The first look still finds the reading alive, the second does not."""

        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls.fromisoformat(next(looks).isoformat())

    monkeypatch.setattr(storage, "datetime", LastSeconds)

    assert refusal_of(VISITOR, PHOTO) == NO_ANSWER


def test_a_reading_that_ends_after_it_was_sent_again_leaves_the_new_one_alone(
    provider: FakeProvider, set_clock: Callable[[datetime], None]
) -> None:
    set_clock(NOON)
    newer: list[storage.Upload] = []

    def send_again() -> None:
        provider.meanwhile = nothing
        set_clock(NOON + timedelta(minutes=5))
        newer.append(read_upload(VISITOR, PHOTO))
        provider.lost_calls = [httpx.ConnectError("no route")]  # for the first one

    provider.meanwhile = send_again

    assert refusal_of(VISITOR, PHOTO) == NO_ANSWER

    assert (storage.list_uploads(VISITOR), left()) == (newer, 18)


def test_uploads_are_listed_newest_first(set_clock: Callable[[datetime], None]) -> None:
    sent = []
    for minute in range(5):
        set_clock(NOON + timedelta(minutes=minute))
        sent.append(read_upload(VISITOR, png(9 + minute, 9)))

    assert storage.list_uploads(VISITOR) == sent[::-1]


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


TOO_LARGE = "This file is over 2 MB. Crop the photo to the receipt, or save it smaller, and try again."
NOT_A_PHOTO = (
    "Tally cannot read this file as a photo. Use a JPEG, PNG or WebP. "
    "An iPhone's HEIC photo has to be saved as JPEG first."
)


def in_pieces(file: bytes) -> Iterator[bytes]:
    """Sent like this, the request has no Content-Length."""
    for start in range(0, len(file), 100_000):
        yield file[start : start + 100_000]


@pytest.mark.parametrize("sent_as", [bytes, in_pieces])
def test_a_file_over_2_mb_is_refused(
    client: TestClient, provider: FakeProvider, sent_as: Callable[[bytes], Any]
) -> None:
    padded = PHOTO + bytes(2 * 1024 * 1024 - len(PHOTO))  # a PNG ends itself: what follows is not read

    answer = client.post("/api/uploads", content=sent_as(padded + b"\0"))

    assert (answer.status_code, answer.json()) == (413, {"detail": TOO_LARGE})
    assert (provider.calls, client.get("/api/uploads").json()["uploads"]) == ([], [])
    assert client.post("/api/uploads", content=sent_as(padded)).status_code == 200  # exactly 2 MB


@pytest.mark.parametrize(
    "file",
    [
        b"",
        b"just text, whatever the file is called",
        b"%PDF-1.7\n",
        b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic",
        saved_as("GIF", Image.new("RGB", (40, 60))),
        *(saved_as(kind, Image.effect_noise((40, 60), 60))[:-900] for kind in ("JPEG", "PNG", "WEBP")),
    ],
    ids=["empty", "text", "pdf", "heic", "gif", "cut-off jpeg", "cut-off png", "cut-off webp"],
)
def test_a_file_that_is_not_a_photo_is_refused(client: TestClient, provider: FakeProvider, file: bytes) -> None:
    answer = client.post("/api/uploads", content=file, headers={"Content-Type": "image/jpeg"})

    assert (answer.status_code, answer.json()) == (415, {"detail": NOT_A_PHOTO})
    mine = client.get("/api/uploads").json()
    assert (provider.calls, mine["uploads"], mine["left_today"]) == ([], [], 20)


def test_an_upload_is_listed_and_opened_like_a_sample(
    client: TestClient, set_clock: Callable[[datetime], None]
) -> None:
    set_clock(NOON)
    sent = client.post("/api/uploads", content=PHOTO)

    assert sent.status_code == 200
    summary = sent.json()
    receipt_id = summary["receipt_id"]
    assert summary == {
        "receipt_id": receipt_id,
        "at": "2026-12-24T12:00:00Z",
        "calls": 3,
        "outcome": "review queue",
        "total": 23_000,
    }
    assert client.get("/api/uploads").json() == {
        "uploads": [summary],
        "cap": 20,
        "left_today": 19,
        "opens_at": "2026-12-25T00:00:00Z",
    }
    receipt = client.get(f"/api/uploads/{receipt_id}").json()
    assert receipt == {
        "receipt_id": receipt_id,
        "fields": json.loads(fields()),
        "confidence": {**dict.fromkeys(receipt["confidence"], 1.0), "line_items": 0.75, "total": 0.75},
        "doubtful": {"line_items": ["disagreement"], "total": ["disagreement"]},
        "outcome": "review queue",
        "score": 0.75,
        "threshold": 1.0,
    }
    image = client.get(f"/api/uploads/{receipt_id}/image")
    assert image.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(image.content)) as photo:
        assert (photo.format, photo.size) == ("JPEG", (40, 60))


def test_one_still_being_read_answers_202(client: TestClient, provider: FakeProvider) -> None:
    answers: list[Any] = []

    def tap_again() -> None:
        answers.append(client.post("/api/uploads", content=PHOTO))
        provider.meanwhile = nothing

    provider.meanwhile = tap_again
    first = client.post("/api/uploads", content=PHOTO).json()

    [second] = answers
    assert second.status_code == 202
    assert second.json() == {**first, "calls": 1, "outcome": None, "total": None}


def test_an_upload_shows_only_for_the_visitor_who_sent_it(client: TestClient) -> None:
    sent = client.post("/api/uploads", content=PHOTO).json()
    decision = {"decision": "approve", "fields": json.loads(fields())}

    def answers_for(browser: TestClient, receipt_id: str) -> list[tuple[int, str]]:
        answers = [
            browser.get(f"/api/uploads/{receipt_id}"),
            browser.get(f"/api/uploads/{receipt_id}/image"),
            browser.get(f"/api/review/{receipt_id}"),
            browser.post(f"/api/review/{receipt_id}/decision", json=decision),
            browser.post(f"/api/review/{receipt_id}/undo"),
            browser.get(f"/api/samples/{receipt_id}"),
            browser.get(f"/api/samples/{receipt_id}/image"),
        ]
        return [(answer.status_code, answer.text.replace(receipt_id, "ID")) for answer in answers]

    no_cookie = TestClient(app, base_url="https://testserver")
    for stranger in (new_visitor(), no_cookie):
        found = answers_for(stranger, sent["receipt_id"])
        assert {status for status, _ in found} == {404}
        assert found == answers_for(stranger, "up-0123456789ab")  # one that never was
        for path in ("/api/review", "/api/review/audit", "/api/samples"):
            assert stranger.get(path).json() == []
        assert stranger.get("/api/uploads").json()["uploads"] == []

    statuses = [status for status, _ in answers_for(client, sent["receipt_id"])]
    assert statuses == [200, 200, 200, 204, 204, 404, 404]  # it is there, but never among the samples


@pytest.mark.usefixtures("samples")
def test_an_upload_in_the_review_queue_can_be_approved_rejected_and_undone(client: TestClient) -> None:
    receipt_id = client.post("/api/uploads", content=PHOTO).json()["receipt_id"]
    path = f"/api/review/{receipt_id}"
    waiting = {"receipt_id": receipt_id, "total": 23_000, "doubtful_fields": 2, "decision": None}
    queue = client.get("/api/review").json()
    assert (queue[0], [row["receipt_id"] for row in queue]) == (waiting, [receipt_id, "dev-001"])
    receipt = client.get(path).json()
    assert (receipt["doubtful_items"], receipt["boxes"], receipt["decision"]) == ([0], [], None)

    edited = {**receipt["fields"], "total": 24_000}
    assert client.post(f"{path}/decision", json={"decision": "approve", "fields": edited}).status_code == 204
    assert client.get("/api/review").json()[0] == {**waiting, "total": 24_000, "decision": "approve"}
    assert client.post(f"{path}/undo").status_code == 204
    assert client.post(f"{path}/decision", json={"decision": "reject", "fields": edited}).status_code == 204

    events = client.get("/api/review/audit").json()
    assert [(event["receipt_id"], event["action"]) for event in events] == [
        (receipt_id, "reject"),
        (receipt_id, "undo"),
        (receipt_id, "approve"),
    ]
    assert events[0]["changes"] == [{"field": "total", "old": 23_000, "new": 24_000}]
    assert [row["receipt_id"] for row in new_visitor().get("/api/review").json()] == ["dev-001"]


def test_an_approved_upload_has_a_receipt_and_is_not_in_the_queue(client: TestClient, provider: FakeProvider) -> None:
    provider.answers[FLASH_LITE_READER] = fields()

    receipt_id = client.post("/api/uploads", content=PHOTO).json()["receipt_id"]

    assert client.get(f"/api/uploads/{receipt_id}").json()["outcome"] == "auto-approve"
    assert client.get("/api/review").json() == []
    assert client.get(f"/api/review/{receipt_id}").status_code == 404


def test_upload_answers_are_never_cached(
    client: TestClient, provider: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent = client.post("/api/uploads", content=PHOTO)
    receipt_id = sent.json()["receipt_id"]
    answers = [
        sent,
        client.get("/api/uploads"),
        client.get(f"/api/uploads/{receipt_id}"),
        client.get(f"/api/uploads/{receipt_id}/image"),
        client.get("/api/uploads/up-0"),
        client.get("/api/uploads/up-0/image"),
        client.get("/api/cleanup"),
        client.post("/api/uploads", content=bytes(2 * 1024 * 1024 + 1)),
        client.post("/api/uploads", content=b"text"),
    ]
    provider.credit = threading.Semaphore(0)
    answers.append(client.post("/api/uploads", content=png(9, 9)))
    monkeypatch.setattr(storage, "UPLOADS_A_DAY", 1)
    answers.append(client.post("/api/uploads", content=png(8, 9)))
    monkeypatch.delenv("DATABASE_URL")  # a mistake of ours
    answers.append(client.get("/api/uploads"))

    assert [answer.status_code for answer in answers] == [200, 200, 200, 200, 404, 404, 204, 413, 415, 503, 429, 500]
    assert {answer.headers.get("cache-control") for answer in answers} == {"private, no-store"}
    assert answers[-1].json() == {"detail": "Something went wrong at Tally. Try again later."}


def test_the_upload_page_makes_the_sandbox_before_anything_is_sent() -> None:
    browser = TestClient(app, base_url="https://testserver")

    answer = browser.get("/api/uploads")

    visitor = browser.cookies["tally_visitor"]
    assert answer.headers["set-cookie"] == (
        f"tally_visitor={visitor}; HttpOnly; Max-Age=604800; Path=/api; SameSite=lax; Secure"
    )
    browser.get("/api/uploads")
    browser.post("/api/uploads", content=PHOTO)
    assert browser.cookies["tally_visitor"] == visitor


def test_a_database_error_never_prints_a_receipt(client: TestClient, tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "tally.db")) as database, database:
        database.execute(
            "CREATE TRIGGER full BEFORE UPDATE OF verdict ON uploads BEGIN SELECT RAISE(ABORT, 'full'); END"
        )

    with pytest.raises(DBAPIError) as error:
        read_upload(VISITOR, PHOTO)

    printed = "".join(traceback.format_exception(error.value))
    assert "UPDATE uploads SET verdict" in printed
    assert "Kopi Susu" not in printed
    assert (storage.list_uploads(VISITOR), left()) == ([], 19)  # it was paid


def approve(browser: TestClient, receipt_id: str) -> None:
    decision = {"decision": "approve", "fields": json.loads(fields())}
    assert browser.post(f"/api/review/{receipt_id}/decision", json=decision).status_code == 204


def test_uploads_older_than_7_days_are_deleted(
    client: TestClient, set_clock: Callable[[datetime], None], tmp_path: Path
) -> None:
    held = ("uploads", "reviews", "audit_events")
    set_clock(NOON)
    receipt_id = client.post("/api/uploads", content=PHOTO).json()["receipt_id"]
    set_clock(NOON + timedelta(days=6))
    approve(client, receipt_id)
    before = rows(tmp_path / "tally.db", *held)

    set_clock(NOON + timedelta(days=7, minutes=-1))
    assert client.get("/api/cleanup").status_code == 204
    assert rows(tmp_path / "tally.db", *held) == before
    assert client.get(f"/api/uploads/{receipt_id}/image").status_code == 200

    set_clock(NOON + timedelta(days=7))
    # Nothing shows it any more, also before the clean-up has run.
    for path in ("/api/review", "/api/review/audit"):
        assert client.get(path).json() == []
    assert client.get("/api/uploads").json()["uploads"] == []
    for path in (f"/api/uploads/{receipt_id}", f"/api/uploads/{receipt_id}/image", f"/api/review/{receipt_id}"):
        assert client.get(path).status_code == 404
    assert rows(tmp_path / "tally.db", *held) == before

    for _ in range(2):  # the second one has nothing to do
        assert client.get("/api/cleanup").status_code == 204
        assert rows(tmp_path / "tally.db", *held) == {table: [] for table in held}


def test_the_clean_up_deletes_readings_that_died_and_no_other(
    set_clock: Callable[[datetime], None], tmp_path: Path
) -> None:
    def photos_kept() -> int:
        storage.delete_expired()
        return len(rows(tmp_path / "tally.db", "uploads")["uploads"])

    set_clock(NOON)
    read_upload(OTHER, PHOTO)
    storage.claim_upload(VISITOR, "hash", b"photo")  # and the function is killed here
    set_clock(NOON + timedelta(minutes=4, seconds=59))
    assert photos_kept() == 2  # it may still be read

    set_clock(NOON + timedelta(minutes=5))
    assert photos_kept() == 1


@pytest.mark.usefixtures("samples")
def test_old_reviews_and_audit_events_are_deleted(
    client: TestClient, set_clock: Callable[[datetime], None], tmp_path: Path
) -> None:
    once, again = client, new_visitor()

    def kept() -> list[tuple[str | None, int]]:
        """Each visitor's decision on the sample and how many events they have, after the clean-up."""
        assert client.get("/api/cleanup").status_code == 204
        return [
            (browser.get("/api/review").json()[0]["decision"], len(browser.get("/api/review/audit").json()))
            for browser in (once, again)
        ]

    set_clock(NOON)
    approve(once, "dev-001")
    approve(again, "dev-001")
    set_clock(NOON + timedelta(days=5))
    assert again.post("/api/review/dev-001/undo").status_code == 204
    approve(again, "dev-001")

    set_clock(NOON + timedelta(days=7, minutes=-1))
    assert kept() == [("approve", 1), ("approve", 3)]
    set_clock(NOON + timedelta(days=7, seconds=1))
    assert kept() == [(None, 0), ("approve", 2)]
    set_clock(NOON + timedelta(days=12, minutes=-1))
    assert kept() == [(None, 0), ("approve", 2)]
    set_clock(NOON + timedelta(days=12, seconds=1))
    assert kept() == [(None, 0), (None, 0)]
    assert rows(tmp_path / "tally.db", "reviews") == {"reviews": []}


@pytest.mark.usefixtures("samples")
def test_the_clean_up_never_touches_samples_reports_or_boxes(
    client: TestClient,
    set_clock: Callable[[datetime], None],
    saved_run: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    save_the_report(saved_run, monkeypatch)
    storage.save_boxes("dev-001", [FieldBox(field="total", item=None, left=0.1, top=0.2, width=0.3, height=0.4)])
    client.post("/api/uploads", content=PHOTO)
    approve(client, "dev-001")
    tables = ("receipts", "verdicts", "reports", "boxes")
    before = rows(tmp_path / "tally.db", *tables)
    assert [len(before[table]) for table in tables] == [2, 2, 1, 1]

    set_clock(datetime.now(UTC) + timedelta(days=3650))
    assert client.get("/api/cleanup").status_code == 204

    assert rows(tmp_path / "tally.db", *tables) == before
    assert rows(tmp_path / "tally.db", "uploads", "reviews") == {"uploads": [], "reviews": []}


def test_the_clean_up_leaves_other_visitors_uploads(client: TestClient, set_clock: Callable[[datetime], None]) -> None:
    other = new_visitor()
    set_clock(NOON)
    client.post("/api/uploads", content=PHOTO)
    set_clock(NOON + timedelta(days=1))
    kept = other.post("/api/uploads", content=PHOTO).json()
    approve(other, kept["receipt_id"])

    set_clock(NOON + timedelta(days=7))
    assert client.get("/api/cleanup").status_code == 204

    assert other.get("/api/uploads").json()["uploads"] == [kept]
    assert other.get(f"/api/review/{kept['receipt_id']}").json()["decision"] == "approve"
    assert len(other.get("/api/review/audit").json()) == 1
