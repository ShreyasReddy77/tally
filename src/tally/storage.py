"""Hides the database: Neon in production, a SQLite file on the laptop and in tests. `DATABASE_URL` says which."""

import os
from datetime import UTC, datetime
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
    create_engine,
    delete,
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


class Review(BaseModel):
    """One visitor's own copy of a sample receipt: the fields as they last saved them, and what they decided."""

    receipt_id: str
    fields: ReceiptFields
    decision: Decision | None  # None after an undo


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
    """What this visitor did, newest first."""
    query = select(_audit_events).where(_audit_events.c.visitor == visitor).order_by(_audit_events.c.id.desc())
    with _engine().connect() as connection:
        return [AuditEvent(**row) for row in connection.execute(query).mappings()]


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


def database_url() -> str:
    """Raises when it is not set: the API asks for it at startup, before the first visitor does."""
    url = os.environ.get(URL_ENV)
    if not url:
        raise RuntimeError(f"{URL_ENV} is not set; README.md says how to seed and serve the samples.")
    return url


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
    engine = create_engine(url, poolclass=NullPool)
    # shortcut: tables are only created, never changed, until #9 changes one and brings the first migration
    _metadata.create_all(engine)
    return engine
