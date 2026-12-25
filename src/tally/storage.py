"""Hides the database: Neon in production, a SQLite file on the laptop and in tests. `DATABASE_URL` says which."""

import os
import secrets
from contextlib import suppress
from datetime import UTC, datetime, time, timedelta
from functools import cache

from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    Column,
    ColumnElement,
    Connection,
    Engine,
    ForeignKey,
    Integer,
    LargeBinary,
    MetaData,
    NullPool,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    delete,
    exists,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

from tally.receipt import (
    AuditAction,
    AuditEvent,
    Change,
    Decision,
    FieldBox,
    FieldName,
    ReceiptFields,
    RunCounts,
    Split,
    Verdict,
)

URL_ENV = "DATABASE_URL"  # name of the .env variable holding the database's address
UPLOADS_A_DAY = 20  # for the whole site, by UTC date
KEPT_FOR = timedelta(days=7)
# Vercel stops a function after 300 seconds, so a reading without a verdict by then was killed half way.
READING_ENDS_WITHIN = timedelta(minutes=5)

_metadata = MetaData()
_receipts = Table(
    "receipts",
    _metadata,
    Column("id", String, primary_key=True),
    Column("image", LargeBinary, nullable=False),  # JPEG
)
_verdicts = Table(
    "verdicts",
    _metadata,
    Column("receipt_id", ForeignKey(_receipts.c.id), primary_key=True),
    Column("verdict", JSON, nullable=False),  # the whole saved Verdict, readings included
    Column("mismatched_fields", JSON, nullable=False),
)
_reports = Table(
    "reports",
    _metadata,
    Column("split", String, primary_key=True),
    Column("report", JSON, nullable=False),  # the whole SavedReport
)
# No foreign key to receipts in these three: a new seed deletes the receipt first, and Postgres would refuse that.
_boxes = Table(
    "boxes",
    _metadata,
    Column("receipt_id", String, primary_key=True),
    Column("boxes", JSON, nullable=False),  # a list of FieldBox; empty when none was found
)
_reviews = Table(
    "reviews",
    _metadata,
    Column("visitor", String, primary_key=True),
    Column("receipt_id", String, primary_key=True),
    Column("fields", JSON, nullable=False),
    Column("decision", String),  # null after an undo
)
_audit_events = Table(
    "audit_events",
    _metadata,
    Column("id", Integer, primary_key=True),
    Column("visitor", String, nullable=False),
    Column("receipt_id", String, nullable=False),
    Column("action", String, nullable=False),
    Column("changes", JSON, nullable=False),
    Column("at", String, nullable=False),  # ISO text: SQLite would forget the time zone
)
# Apart from the samples, which are public and cached: one forgotten filter there would show a private photo.
_uploads = Table(
    "uploads",
    _metadata,
    Column("id", String, primary_key=True),
    Column("visitor", String, nullable=False),
    Column("content_hash", String, nullable=False),  # SHA-256 of the file as it was sent
    Column("image", LargeBinary, nullable=False),  # JPEG
    Column("verdict", JSON),  # null while it is read
    Column("calls", Integer, nullable=False),  # model calls started
    Column("at", String, nullable=False),  # ISO text, UTC
    UniqueConstraint("visitor", "content_hash"),
)
# No foreign key: both ids may be gone. An upload without a row is not flagged.
_near_duplicates = Table(
    "near_duplicates",
    _metadata,
    Column("receipt_id", String, primary_key=True),
    Column("earlier_id", String, nullable=False),
)
# Not in `reports`: the live API reads every row there as a split's report.
_duplicate_reports = Table(
    "duplicate_reports",
    _metadata,
    Column("command", String, primary_key=True),
    Column("report", JSON, nullable=False),  # the whole DuplicateReport
)
_upload_days = Table(
    "upload_days",
    _metadata,
    Column("day", String, primary_key=True),  # UTC date
    Column("used", Integer, nullable=False),
)


class Sample(BaseModel):
    """One sample receipt without its photo: the saved verdict, and the fields it got wrong against CORD's label."""

    receipt_id: str
    verdict: Verdict
    mismatched_fields: list[FieldName]


class SavedReport(RunCounts):
    """The result a visitor sees for one split, with the command that prints the same numbers."""

    split: Split
    command: str
    target: float  # share of the auto-approved that must be fully correct
    threshold: float  # the receipt score the run was auto-approved at


class DuplicateCounts(BaseModel):
    """One set of receipt pairs: how many each condition of the near-duplicate check would flag alone, and all three."""

    pairs: int
    by_total: int
    by_items: int
    by_photo: int
    flagged: int  # by all three, as an upload is


class DuplicateReport(BaseModel):
    """The measured near-duplicate check, with the command that prints the same numbers.

    Recall is `flagged` of the copies. Precision is that same number out of all flags, of copies and of same-total pairs.
    """

    command: str
    copies: DuplicateCounts  # a dev receipt and its altered copy
    same_total: DuplicateCounts  # two different dev receipts with the same total
    repeats: DuplicateCounts  # two photos of one receipt that CORD itself holds


class Review(BaseModel):
    """One visitor's own copy of a receipt in the review queue: the fields as they last saved them, and what they decided."""

    receipt_id: str
    fields: ReceiptFields
    decision: Decision | None  # None after an undo


class Upload(BaseModel):
    """One visitor's own receipt, without its photo."""

    receipt_id: str
    at: datetime  # UTC
    calls: int  # model calls started
    verdict: Verdict | None  # None while it is read
    near_duplicate_of: str | None  # the earlier receipt it repeats, which may be past its 7 days by now


class UploadsLeft(BaseModel):
    """The daily cap and what is left of it."""

    cap: int  # uploads a day, for the whole site
    left_today: int
    opens_at: datetime  # the next UTC midnight, when the count starts again


class DailyCapReachedError(Exception):
    """All uploads of today are used."""


def save_sample(sample: Sample, image: bytes) -> None:
    """Save the sample and its JPEG, replacing only the same receipt: other rows are never touched.

    Its boxes go: they point at the line items of the verdict before. The visitors' reviews stay.
    """
    with _engine().begin() as connection:
        # The verdict points at the receipt, so it goes first and comes back last.
        connection.execute(delete(_verdicts).where(_verdicts.c.receipt_id == sample.receipt_id))
        connection.execute(delete(_receipts).where(_receipts.c.id == sample.receipt_id))
        connection.execute(delete(_boxes).where(_boxes.c.receipt_id == sample.receipt_id))
        connection.execute(insert(_receipts).values(id=sample.receipt_id, image=image))
        connection.execute(insert(_verdicts).values(sample.model_dump(mode="json")))


def list_samples() -> list[Sample]:
    """Every sample, by receipt id. Empty before the first seed."""
    with _engine().connect() as connection:
        return [
            Sample(**row) for row in connection.execute(select(_verdicts).order_by(_verdicts.c.receipt_id)).mappings()
        ]


def load_sample(receipt_id: str) -> Sample | None:
    with _engine().connect() as connection:
        row = connection.execute(select(_verdicts).where(_verdicts.c.receipt_id == receipt_id)).mappings().first()
    return Sample(**row) if row else None


def load_image(receipt_id: str) -> bytes | None:
    """The sample's photo, a JPEG."""
    with _engine().connect() as connection:
        return connection.execute(select(_receipts.c.image).where(_receipts.c.id == receipt_id)).scalar()


def save_boxes(receipt_id: str, boxes: list[FieldBox]) -> None:
    """Save where the sample's doubtful fields are printed, replacing only the same receipt's boxes."""
    with _engine().begin() as connection:
        connection.execute(delete(_boxes).where(_boxes.c.receipt_id == receipt_id))
        connection.execute(insert(_boxes).values(receipt_id=receipt_id, boxes=[box.model_dump() for box in boxes]))


def load_boxes(receipt_id: str) -> list[FieldBox]:
    """The sample's boxes. Empty when none was found, and before anybody looked."""
    with _engine().connect() as connection:
        boxes = connection.execute(select(_boxes.c.boxes).where(_boxes.c.receipt_id == receipt_id)).scalar()
    return [FieldBox(**box) for box in boxes or []]


def load_reviews(visitor: str) -> dict[str, Review]:
    """The visitor's own copies by receipt id. A receipt they never decided on has none."""
    with _engine().connect() as connection:
        rows = connection.execute(select(_reviews).where(_reviews.c.visitor == visitor)).mappings()
        return {row["receipt_id"]: Review(**row) for row in rows}


def decide(visitor: str, receipt_id: str, decision: Decision, fields: ReceiptFields, changes: list[Change]) -> bool:
    """Save the visitor's decision and fields with an audit event. False, and nothing saved, when already decided."""
    review = {"fields": fields.model_dump(), "decision": decision}
    try:
        with _engine().begin() as connection:
            undone = _one_review(visitor, receipt_id) & _reviews.c.decision.is_(None)
            if not connection.execute(update(_reviews).where(undone).values(review)).rowcount:
                connection.execute(insert(_reviews).values(visitor=visitor, receipt_id=receipt_id, **review))
            _add_audit_event(connection, visitor, receipt_id, decision, changes)
    except IntegrityError:  # the review's key is taken: decided before, or in another tab at this very moment
        return False
    return True


def undo(visitor: str, receipt_id: str) -> bool:
    """Take the visitor's decision back, with an audit event; the fields stay. False when there is nothing to undo."""
    with _engine().begin() as connection:
        decided = _one_review(visitor, receipt_id) & _reviews.c.decision.is_not(None)
        if not connection.execute(update(_reviews).where(decided).values(decision=None)).rowcount:
            return False
        _add_audit_event(connection, visitor, receipt_id, "undo", [])
    return True


def list_audit_events(visitor: str) -> list[AuditEvent]:
    """What this visitor did, newest first, without what they did to an upload that is past its 7 days."""
    expired = select(_uploads.c.id).where(_is_expired())
    mine = (_audit_events.c.visitor == visitor) & _audit_events.c.receipt_id.not_in(expired)
    query = select(_audit_events).where(mine).order_by(_audit_events.c.id.desc())
    with _engine().connect() as connection:
        return [AuditEvent(**row) for row in connection.execute(query).mappings()]


def claim_upload(visitor: str, content_hash: str, image: bytes) -> str | None:
    """Save the photo as being read and take one of today's uploads, both or neither. Gives the new receipt id.

    None, and nothing spent, when this visitor sent the same file before, also at this very moment. Raises
    DailyCapReachedError. The database settles both races: the unique key, and the row lock of the day's count.
    """
    now = datetime.now(UTC)
    day = now.date().isoformat()
    with suppress(IntegrityError), _engine().begin() as connection:  # the day's row is there already
        connection.execute(insert(_upload_days).values(day=day, used=0))
    receipt_id = f"up-{secrets.token_hex(6)}"
    same = (_uploads.c.visitor == visitor) & (_uploads.c.content_hash == content_hash)
    try:
        with _engine().begin() as connection:
            _delete_uploads(connection, same & ~_is_live(now))
            connection.execute(
                insert(_uploads).values(
                    id=receipt_id, visitor=visitor, content_hash=content_hash, image=image, calls=0, at=now.isoformat()
                )
            )
            free = (_upload_days.c.day == day) & (_upload_days.c.used < UPLOADS_A_DAY)
            if not connection.execute(update(_upload_days).where(free).values(used=_upload_days.c.used + 1)).rowcount:
                raise DailyCapReachedError
    except IntegrityError:
        return None
    return receipt_id


def count_call(receipt_id: str) -> None:
    """One more model call has started for this upload."""
    with _engine().begin() as connection:
        connection.execute(update(_uploads).where(_uploads.c.id == receipt_id).values(calls=_uploads.c.calls + 1))


def finish_upload(receipt_id: str, verdict: Verdict, near_duplicate_of: str | None) -> None:
    """Save the verdict and the flag, both or neither. Nothing when the upload is gone: its reading took too long."""
    save_verdict = update(_uploads).where(_uploads.c.id == receipt_id).values(verdict=verdict.model_dump(mode="json"))
    with _engine().begin() as connection:
        if connection.execute(save_verdict).rowcount and near_duplicate_of:
            connection.execute(insert(_near_duplicates).values(receipt_id=receipt_id, earlier_id=near_duplicate_of))


def drop_upload(receipt_id: str, *, give_back: bool) -> None:
    """Remove an upload whose reading failed. `give_back` returns its place in the cap of the day it was claimed.

    One that is gone already took so long that it counted as dead: its place stays used.
    """
    this = _uploads.c.id == receipt_id
    with _engine().begin() as connection:
        claimed_at = connection.execute(select(_uploads.c.at).where(this)).scalar_one_or_none()
        _delete_uploads(connection, this)
        if claimed_at and give_back:
            day = datetime.fromisoformat(claimed_at).date().isoformat()
            used = _upload_days.c.used - 1
            connection.execute(update(_upload_days).where(_upload_days.c.day == day).values(used=used))


def list_uploads(visitor: str) -> list[Upload]:
    """The visitor's uploads, newest first, the ones still being read too."""
    return _load_uploads(_uploads.c.visitor == visitor)


def load_upload(visitor: str, receipt_id: str) -> Upload | None:
    """The upload, only for the visitor who sent it."""
    return next(iter(_load_uploads((_uploads.c.visitor == visitor) & (_uploads.c.id == receipt_id))), None)


def find_upload(visitor: str, content_hash: str) -> Upload | None:
    """What this visitor's same file became when they sent it before."""
    return next(iter(_load_uploads((_uploads.c.visitor == visitor) & (_uploads.c.content_hash == content_hash))), None)


def load_upload_image(visitor: str, receipt_id: str) -> bytes | None:
    """The upload's photo, a JPEG, only for the visitor who sent it."""
    mine = (_uploads.c.visitor == visitor) & (_uploads.c.id == receipt_id) & _is_live(datetime.now(UTC))
    with _engine().connect() as connection:
        return connection.execute(select(_uploads.c.image).where(mine)).scalar()


def uploads_left() -> UploadsLeft:
    today = datetime.now(UTC).date()
    with _engine().connect() as connection:
        used = connection.execute(select(_upload_days.c.used).where(_upload_days.c.day == today.isoformat())).scalar()
    opens_at = datetime.combine(today + timedelta(days=1), time(), UTC)
    return UploadsLeft(cap=UPLOADS_A_DAY, left_today=UPLOADS_A_DAY - (used or 0), opens_at=opens_at)


def delete_expired() -> None:
    """Delete what is older than 7 days: uploads with all that belongs to them, audit events, and reviews left with none.
    Readings that died go too, whatever their age.

    It takes no argument and names four tables, so nothing can point it at the samples, their boxes or the reports.
    """
    left_alone = ~exists().where(
        _audit_events.c.visitor == _reviews.c.visitor, _audit_events.c.receipt_id == _reviews.c.receipt_id
    )
    with _engine().begin() as connection:
        _delete_uploads(connection, ~_is_live(datetime.now(UTC)))
        connection.execute(delete(_audit_events).where(_audit_events.c.at <= _seven_days_ago()))
        # A review has no time of its own, but each decision and undo writes an event with it: the last one is its age.
        # Locked first, for Postgres: a decision saved at this very moment is then seen by the delete and not lost.
        connection.execute(select(_reviews.c.visitor).where(left_alone).with_for_update())
        connection.execute(delete(_reviews).where(left_alone))


def save_report(report: SavedReport) -> None:
    """Save the report, replacing only the one of the same split."""
    with _engine().begin() as connection:
        connection.execute(delete(_reports).where(_reports.c.split == report.split))
        connection.execute(insert(_reports).values(split=report.split, report=report.model_dump(mode="json")))


def list_reports() -> list[SavedReport]:
    """The saved reports, test before dev: the first one is the headline. Empty before the first save."""
    with _engine().connect() as connection:
        # Going down the alphabet, "test" comes before "dev".
        rows = connection.execute(select(_reports.c.report).order_by(_reports.c.split.desc())).scalars()
        return [SavedReport(**report) for report in rows]


def save_duplicate_report(report: DuplicateReport) -> None:
    """Save the measurement, replacing the one before."""
    with _engine().begin() as connection:
        connection.execute(delete(_duplicate_reports))
        connection.execute(
            insert(_duplicate_reports).values(command=report.command, report=report.model_dump(mode="json"))
        )


def load_duplicate_report() -> DuplicateReport | None:
    """None before the first save."""
    with _engine().connect() as connection:
        report = connection.execute(select(_duplicate_reports.c.report)).scalar()
    return DuplicateReport(**report) if report else None


def database_url() -> str:
    """Raises when it is not set: the API asks for it at startup, before the first visitor does."""
    url = os.environ.get(URL_ENV)
    if not url:
        raise RuntimeError(f"{URL_ENV} is not set; README.md says how to seed and serve the samples.")
    return url


def _seven_days_ago() -> str:
    return (datetime.now(UTC) - KEPT_FOR).isoformat()


def _is_expired() -> ColumnElement[bool]:
    return _uploads.c.at <= _seven_days_ago()


def _is_live(now: datetime) -> ColumnElement[bool]:
    """Not past its 7 days, and read or still being read. Any other upload counts as gone before it is deleted."""
    being_read = _uploads.c.at > (now - READING_ENDS_WITHIN).isoformat()
    return (_uploads.c.at > (now - KEPT_FOR).isoformat()) & (_uploads.c.verdict.is_not(None) | being_read)


def _load_uploads(which: ColumnElement[bool]) -> list[Upload]:
    query = (
        select(
            _uploads.c.id.label("receipt_id"),
            _uploads.c.at,
            _uploads.c.calls,
            _uploads.c.verdict,
            _near_duplicates.c.earlier_id.label("near_duplicate_of"),
        )
        .select_from(_uploads.outerjoin(_near_duplicates, _near_duplicates.c.receipt_id == _uploads.c.id))
        .where(which & _is_live(datetime.now(UTC)))
        .order_by(_uploads.c.at.desc())
    )
    with _engine().connect() as connection:
        return [Upload(**row) for row in connection.execute(query).mappings()]


def _delete_uploads(connection: Connection, which: ColumnElement[bool]) -> None:
    """Delete these uploads, their flags and their audit events, which hold the same amounts. Their reviews go in the
    clean-up."""
    ids = select(_uploads.c.id).where(which)
    connection.execute(delete(_audit_events).where(_audit_events.c.receipt_id.in_(ids)))
    connection.execute(delete(_near_duplicates).where(_near_duplicates.c.receipt_id.in_(ids)))
    connection.execute(delete(_uploads).where(which))


def _one_review(visitor: str, receipt_id: str) -> ColumnElement[bool]:
    return (_reviews.c.visitor == visitor) & (_reviews.c.receipt_id == receipt_id)


def _add_audit_event(
    connection: Connection, visitor: str, receipt_id: str, action: AuditAction, changes: list[Change]
) -> None:
    event = AuditEvent(receipt_id=receipt_id, action=action, changes=changes, at=datetime.now(UTC))
    connection.execute(insert(_audit_events).values(visitor=visitor, **event.model_dump(mode="json")))


def _engine() -> Engine:
    return _open(database_url())


@cache
def _open(url: str) -> Engine:
    """One engine per address, its missing tables created, so a database nobody seeded is empty and not an error."""
    # No pool of our own: Neon pools already, and Windows can't delete a SQLite file that a pool holds open.
    # Hidden parameters: an error would print the values of its statement, a receipt's fields and photo among them.
    engine = create_engine(url, poolclass=NullPool, hide_parameters=True)
    # shortcut: tables are only created, never changed, until a ticket changes one and brings the first migration
    _metadata.create_all(engine)
    return engine
