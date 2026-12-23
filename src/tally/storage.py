"""Hides the database: Neon in production, a SQLite file on the laptop and in tests. `DATABASE_URL` says which."""

import os
from functools import cache

from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    Column,
    Engine,
    ForeignKey,
    LargeBinary,
    MetaData,
    NullPool,
    String,
    Table,
    create_engine,
    delete,
    insert,
    select,
)

from tally.receipt import FieldName, RunCounts, Split, Verdict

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


def save_sample(sample: Sample, image: bytes) -> None:
    """Save the sample and its JPEG, replacing only the same receipt: other rows are never touched."""
    with _engine().begin() as connection:
        # The verdict points at the receipt, so it goes first and comes back last.
        connection.execute(delete(_verdicts).where(_verdicts.c.receipt_id == sample.receipt_id))
        connection.execute(delete(_receipts).where(_receipts.c.id == sample.receipt_id))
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
