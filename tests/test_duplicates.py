import random
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path

import pytest
from conftest import FakeProvider, new_visitor, real_verdict, rows
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import DBAPIError

from tally import storage
from tally.duplicates import points_apart, same_items, similar_photos
from tally.reader import FLASH_LITE_READER, HAIKU_READER
from tally.receipt import LineItem, ReceiptFields
from tally.upload import read_upload

VISITOR = "a" * 32
NOON = datetime(2026, 12, 25, 12, tzinfo=UTC)


def reading(*items: tuple[str, int | None, int | None], total: int | None = 23_000) -> ReceiptFields:
    return ReceiptFields(
        line_items=[LineItem(name=name, quantity=quantity, price=price) for name, quantity, price in items],
        subtotal=None,
        tax=None,
        service_charge=None,
        discount=None,
        total=total,
    )


WATER, RICE = ("MINERAL 600 ML", 1, 8_000), ("Nasi Goreng", 1, 15_000)


@pytest.mark.parametrize(
    ("other", "same"),
    [
        (reading(("1 MINERAL 600 ML", 1, 8_000), RICE), True),
        (reading(("MINERAL 600 ML", None, 8_000), RICE), True),
        (reading(("mineral-600-ml", 1, 8_000), ("NASI GORENG", 1, 15_000)), True),
        (reading(RICE, WATER), True),
        (reading(WATER, RICE, ("no ice", None, None), ("extra", 1, 0)), True),
        (reading(WATER, ("Nasi Goreng", 1, 15_500)), False),
        (reading(WATER), False),
        (reading(WATER, RICE, RICE), False),
        (reading(("Es Teh Manis", 1, 8_000), ("Ayam Bakar", 1, 15_000)), False),
    ],
    ids=[
        "a number",
        "no quantity",
        "small letters",
        "order",
        "no price",
        "other price",
        "one missing",
        "one twice",
        "other names",
    ],
)
def test_small_reading_differences_are_the_same_items(other: ReceiptFields, same: bool) -> None:
    assert same_items(reading(WATER, RICE), other) is same


@pytest.mark.parametrize(("name", "same"), [("abcxy", True), ("abxyz", False)])  # 6 and 4 of 10 letters are shared
def test_names_have_to_be_60_percent_alike(name: str, same: bool) -> None:
    assert same_items(reading(("abcde", 1, 500)), reading((name, 1, 500))) is same


def stripes(rising: int) -> bytes:
    """A photo as small as the image hash, brighter to the right at so many of its 256 points and darker at the rest."""
    grey = []
    for row in range(16):
        steps = min(max(rising - 16 * row, 0), 16)
        line = [100]
        for column in range(16):
            line.append(line[-1] + (5 if column < steps else -5))
        grey += line
    photo = BytesIO()
    Image.frombytes("L", (17, 16), bytes(grey)).save(photo, "PNG")
    return photo.getvalue()


def test_photos_are_similar_at_76_of_256_points_and_no_more() -> None:
    assert points_apart(stripes(0), stripes(256)) == 256
    assert similar_photos(points_apart(stripes(0), stripes(76)))
    assert not similar_photos(points_apart(stripes(0), stripes(77)))


def drawn(seed: int) -> Image.Image:
    """A photo with a pattern of its own: blank ones are all alike to the image hash."""
    blocks = random.Random(seed).randbytes(10 * 14)
    return Image.frombytes("L", (10, 14), blocks).resize((500, 700), Image.Resampling.BICUBIC).convert("RGB")


def file_of(photo: Image.Image, quality: int = 90) -> bytes:
    file = BytesIO()
    photo.save(file, "JPEG", quality=quality)
    return file.getvalue()


PHOTO = file_of(drawn(1))
ALTERED = file_of(drawn(1).resize((300, 420)), quality=60)
THIRD = file_of(drawn(1).resize((250, 350)), quality=50)
OTHER_PHOTO = file_of(drawn(2))


@pytest.fixture
def they_read(provider: FakeProvider, database: None) -> Callable[[ReceiptFields], None]:
    """Both readers read this from now on, so its receipt is approved when its sums pass."""

    def read(fields: ReceiptFields) -> None:
        provider.answers = dict.fromkeys((FLASH_LITE_READER, HAIKU_READER), fields.model_dump_json())

    read(reading(WATER, RICE))
    return read


def send(browser: TestClient, photo: bytes) -> str:
    sent = browser.post("/api/uploads", content=photo)
    assert sent.status_code == 200
    receipt_id: str = sent.json()["receipt_id"]
    return receipt_id


@pytest.mark.usefixtures("they_read")
def test_an_altered_copy_of_an_earlier_upload_is_flagged() -> None:
    browser = new_visitor()

    first, second = send(browser, PHOTO), send(browser, ALTERED)

    uploads = browser.get("/api/uploads").json()["uploads"]
    named = {upload["receipt_id"]: upload["near_duplicate_of"] for upload in uploads}
    assert named == {second: first, first: None}
    assert browser.get(f"/api/uploads/{first}").json()["near_duplicate_of"] is None
    assert browser.get(f"/api/uploads/{second}").json()["near_duplicate_of"] == first
    [waiting] = browser.get("/api/review").json()
    assert (waiting["receipt_id"], waiting["near_duplicate_of"], waiting["doubtful_fields"]) == (second, first, 0)
    assert browser.get(f"/api/review/{second}").json()["near_duplicate_of"] == first


@pytest.mark.usefixtures("they_read")
def test_a_near_duplicate_is_never_auto_approved() -> None:
    browser = new_visitor()
    first = send(browser, PHOTO)
    sent = browser.post("/api/uploads", content=ALTERED).json()
    path = f"/api/review/{sent['receipt_id']}"

    receipt = browser.get(f"/api/uploads/{sent['receipt_id']}").json()
    assert (receipt["score"], receipt["doubtful"], receipt["outcome"]) == (1.0, {}, "review queue")
    assert [sent["outcome"], *(row["outcome"] for row in browser.get("/api/uploads").json()["uploads"])] == [
        "review queue",
        "review queue",
        "auto-approve",
    ]
    assert browser.get(f"/api/review/{first}").status_code == 404
    screen = browser.get(path).json()
    assert (screen["doubtful"], screen["doubtful_items"], screen["decision"]) == ({}, [], None)
    for decision in ("approve", "reject"):
        body = {"decision": decision, "fields": screen["fields"]}
        assert browser.post(f"{path}/decision", json=body).status_code == 204
        assert browser.get("/api/review").json()[0]["decision"] == decision
        assert browser.post(f"{path}/undo").status_code == 204
    assert browser.get("/api/review").json()[0]["decision"] is None


def test_a_receipt_with_the_same_total_and_other_items_is_not_flagged(
    they_read: Callable[[ReceiptFields], None],
) -> None:
    browser = new_visitor()
    they_read(reading(("Kopi Susu", 1, 23_000)))
    send(browser, PHOTO)
    they_read(reading(("Es Teh Manis", 1, 23_000)))

    receipt = browser.get(f"/api/uploads/{send(browser, ALTERED)}").json()

    assert (receipt["near_duplicate_of"], receipt["outcome"]) == (None, "auto-approve")
    assert browser.get("/api/review").json() == []


@pytest.mark.usefixtures("they_read")
def test_another_visitors_receipt_is_never_named() -> None:
    first = send(new_visitor(), PHOTO)
    browser = new_visitor()

    second = browser.post("/api/uploads", content=ALTERED)

    receipt_id = second.json()["receipt_id"]
    answers = [second, *(browser.get(path) for path in ("/api/uploads", f"/api/uploads/{receipt_id}", "/api/review"))]
    assert [answer.status_code for answer in answers] == [200] * 4
    assert not any(first in answer.text for answer in answers)
    assert (second.json()["near_duplicate_of"], second.json()["outcome"]) == (None, "auto-approve")


@pytest.mark.usefixtures("database")
def test_the_site_gets_the_saved_counts_and_only_those_are_cached() -> None:
    browser = new_visitor()
    before = browser.get("/api/duplicates")
    assert (before.status_code, before.headers.get("cache-control")) == (404, None)

    report = storage.DuplicateReport(
        command="uv run python -m tally.measure_duplicates",
        copies=storage.DuplicateCounts(pairs=4, by_total=4, by_items=3, by_photo=3, flagged=2),
        same_total=storage.DuplicateCounts(pairs=5, by_total=5, by_items=1, by_photo=0, flagged=0),
        repeats=storage.DuplicateCounts(pairs=2, by_total=2, by_items=1, by_photo=2, flagged=1),
    )
    storage.save_duplicate_report(report.model_copy(update={"copies": report.repeats}))
    storage.save_duplicate_report(report)

    after = browser.get("/api/duplicates")
    assert after.json() == report.model_dump()
    assert after.headers["cache-control"] == "public, max-age=300, s-maxage=86400"


@pytest.mark.parametrize(
    ("before", "after", "photo"),
    [
        (reading(WATER, RICE), reading(WATER, RICE, total=24_000), ALTERED),
        (reading(WATER, RICE, total=None), reading(WATER, RICE, total=None), ALTERED),
        (reading(WATER, RICE), reading(("Es Teh Manis", 1, 8_000), ("Ayam Bakar", 1, 15_000)), ALTERED),
        (reading(WATER, RICE), reading(WATER, RICE), OTHER_PHOTO),
    ],
    ids=["other total", "no total on both", "other items", "another photo"],
)
def test_all_three_have_to_match(
    before: ReceiptFields, after: ReceiptFields, photo: bytes, they_read: Callable[[ReceiptFields], None]
) -> None:
    they_read(before)
    read_upload(VISITOR, PHOTO)
    they_read(after)

    assert read_upload(VISITOR, photo).near_duplicate_of is None


@pytest.mark.usefixtures("they_read")
def test_a_third_copy_names_the_first(set_clock: Callable[[datetime], None]) -> None:
    uploads = []
    for minute, photo in enumerate((PHOTO, ALTERED, THIRD)):
        set_clock(NOON + timedelta(minutes=minute))
        uploads.append(read_upload(VISITOR, photo))

    assert uploads[2].near_duplicate_of == uploads[0].receipt_id


@pytest.mark.usefixtures("they_read")
def test_an_expired_upload_is_no_earlier_receipt(set_clock: Callable[[datetime], None]) -> None:
    set_clock(NOON)
    first = read_upload(VISITOR, PHOTO)
    set_clock(NOON + timedelta(days=6))
    second = read_upload(VISITOR, ALTERED)

    set_clock(NOON + timedelta(days=7))
    third = read_upload(VISITOR, THIRD)
    storage.delete_expired()

    assert third.near_duplicate_of == second.receipt_id
    # The second keeps its flag, though the receipt it names is gone.
    assert storage.list_uploads(VISITOR) == [third, second]
    assert second.near_duplicate_of == first.receipt_id


def test_an_upload_from_before_the_flag_opens_and_is_compared(
    they_read: Callable[[ReceiptFields], None], tmp_path: Path
) -> None:
    old = read_upload(VISITOR, PHOTO)
    with closing(sqlite3.connect(tmp_path / "tally.db")) as connection, connection:
        connection.execute("DROP TABLE near_duplicates")  # as the live database is before this ticket
    storage._open.cache_clear()  # and the API starts anew

    assert storage.load_upload(VISITOR, old.receipt_id) == old
    assert read_upload(VISITOR, ALTERED).near_duplicate_of == old.receipt_id


@pytest.mark.usefixtures("they_read")
def test_the_clean_up_deletes_the_flag_with_its_upload(set_clock: Callable[[datetime], None], tmp_path: Path) -> None:
    def flags() -> list[tuple[str, str]]:
        storage.delete_expired()
        return rows(tmp_path / "tally.db", "near_duplicates")["near_duplicates"]

    set_clock(NOON)
    first, second = read_upload(VISITOR, PHOTO), read_upload(VISITOR, ALTERED)
    set_clock(NOON + timedelta(days=7, minutes=-1))
    assert flags() == [(second.receipt_id, first.receipt_id)]

    set_clock(NOON + timedelta(days=7))
    assert flags() == []


@pytest.mark.usefixtures("they_read")
def test_a_reading_that_ends_after_its_upload_is_gone_saves_no_flag(
    provider: FakeProvider, set_clock: Callable[[datetime], None], tmp_path: Path
) -> None:
    newer: list[storage.Upload] = []

    def send_again() -> None:
        provider.meanwhile = lambda: None
        set_clock(NOON + timedelta(minutes=5))  # the first reading counts as dead now, but it still ends
        newer.append(read_upload(VISITOR, PHOTO))

    set_clock(NOON)
    provider.meanwhile = send_again

    assert read_upload(VISITOR, PHOTO) == newer[0]

    assert newer[0].near_duplicate_of is None
    assert rows(tmp_path / "tally.db", "near_duplicates") == {"near_duplicates": []}


@pytest.mark.usefixtures("database")
def test_the_verdict_and_the_flag_are_saved_together_and_dropped_together(tmp_path: Path) -> None:
    receipt_id = storage.claim_upload(VISITOR, "hash", PHOTO)
    assert receipt_id is not None
    with closing(sqlite3.connect(tmp_path / "tally.db")) as connection, connection:
        connection.execute(
            "CREATE TRIGGER full BEFORE INSERT ON near_duplicates BEGIN SELECT RAISE(ABORT, 'full'); END"
        )

    with pytest.raises(DBAPIError):
        storage.finish_upload(receipt_id, real_verdict("dev-000"), near_duplicate_of="up-1")

    [upload] = storage.list_uploads(VISITOR)
    assert (upload.verdict, upload.near_duplicate_of) == (None, None)

    with closing(sqlite3.connect(tmp_path / "tally.db")) as connection, connection:
        connection.execute("DROP TRIGGER full")
    storage.finish_upload(receipt_id, real_verdict("dev-000"), near_duplicate_of="up-1")
    storage.drop_upload(receipt_id, give_back=False)  # as when the answer to the save was lost on its way
    assert rows(tmp_path / "tally.db", "near_duplicates") == {"near_duplicates": []}
