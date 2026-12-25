"""The races that only Postgres shows: SQLite lets one writer in at a time. Skipped without a throwaway Postgres.

TEST_POSTGRES_URL names it, never DATABASE_URL. Each test works in a schema of its own and takes away only that. In PowerShell:

    docker run --rm -d --name tally-test-postgres -p 55432:5432 -e POSTGRES_PASSWORD=test postgres:16
    $env:TEST_POSTGRES_URL = "postgresql+psycopg://postgres:test@localhost:55432/postgres"
    uv run pytest -q tests/test_postgres.py
    docker stop tally-test-postgres
"""

import os
import secrets
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from conftest import real_verdict
from sqlalchemy import Connection, NullPool, create_engine, make_url, text

from tally import storage

POSTGRES = os.environ.get("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not POSTGRES, reason="TEST_POSTGRES_URL is not set")
VISITOR = "a" * 32


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[Connection]:
    """A connection of the test's own to the empty schema that `storage` works in."""
    schema = f"test_{secrets.token_hex(6)}"
    url = make_url(POSTGRES or "").update_query_dict({"options": f"-csearch_path={schema}"})
    with create_engine(url, poolclass=NullPool, isolation_level="AUTOCOMMIT").connect() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
        monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
        storage.uploads_left()  # makes the tables
        yield connection
        connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))


def wait_until_blocked(database: Connection, sessions: int) -> None:
    """Until so many sessions of the whole server wait for a lock that another one holds."""
    blocked = text(
        "SELECT count(DISTINCT pid) FROM pg_locks JOIN pg_stat_activity USING (pid) WHERE NOT granted"
        " AND state = 'active' AND query ~ 'audit_events|uploads|near_duplicates'"
    )
    for _ in range(200):
        if database.execute(blocked).scalar() == sessions:
            return
        time.sleep(0.05)
    raise AssertionError(f"{sessions} sessions never waited at the same time")


def hold(database: Connection, moment: str) -> None:
    """Stop every session at this moment, a trigger's, until the test gives the advisory lock back."""
    database.execute(
        text(
            "CREATE FUNCTION wait_here() RETURNS trigger LANGUAGE plpgsql AS"
            " 'BEGIN PERFORM pg_advisory_xact_lock(9); RETURN NEW; END';"
            f"CREATE TRIGGER wait_here {moment} FOR EACH ROW EXECUTE FUNCTION wait_here()"
        )
    )
    database.execute(text("SELECT pg_advisory_lock(9)"))


def test_a_decision_saved_while_the_clean_up_runs_is_kept(database: Connection) -> None:
    fields = real_verdict("dev-014").fields
    storage.decide(VISITOR, "dev-014", "reject", fields, [])
    storage.undo(VISITOR, "dev-014")
    database.execute(text("UPDATE audit_events SET at = '2020-01-01'"))  # so the clean-up is to delete the review
    # Stops the next decision between its two halves, the review and its audit event, until this test lets it go on.
    hold(database, "BEFORE INSERT ON audit_events")

    with ThreadPoolExecutor(2) as threads:
        try:
            decision = threads.submit(storage.decide, VISITOR, "dev-014", "approve", fields, [])
            wait_until_blocked(database, 1)
            clean_up = threads.submit(storage.delete_expired)
            wait_until_blocked(database, 2)
        finally:
            database.execute(text("SELECT pg_advisory_unlock(9)"))

    assert decision.result() is True
    clean_up.result()
    assert storage.load_reviews(VISITOR)["dev-014"].decision == "approve"
    assert [event.action for event in storage.list_audit_events(VISITOR)] == ["approve"]


@pytest.mark.usefixtures("database")
def test_simultaneous_claims_never_pass_the_cap() -> None:
    def claim(number: int) -> bool:
        try:
            return storage.claim_upload(f"{number:032x}", "hash", b"photo") is not None
        except storage.DailyCapReachedError:
            return False

    with ThreadPoolExecutor(40) as visitors:
        claims = list(visitors.map(claim, range(40)))

    assert claims.count(True) == 20
    assert storage.uploads_left().left_today == 0


@pytest.mark.parametrize("first", ["the reading", "the clean-up"])
def test_a_flag_is_kept_with_its_upload_or_not_at_all(database: Connection, first: str) -> None:
    receipt_id = storage.claim_upload(VISITOR, "hash", b"photo")
    assert receipt_id is not None
    database.execute(
        text("UPDATE uploads SET at = :at"), {"at": (datetime.now(UTC) - timedelta(minutes=6)).isoformat()}
    )
    # The reading counts as dead, so the clean-up is to delete it, but it ends at the same moment. Each is stopped with
    # half of its work done.
    hold(database, "BEFORE INSERT ON near_duplicates" if first == "the reading" else "AFTER DELETE ON uploads")

    order: list[Callable[[], None]] = [
        lambda: storage.finish_upload(receipt_id, real_verdict("dev-014"), near_duplicate_of="up-1"),
        storage.delete_expired,
    ]
    with ThreadPoolExecutor(2) as threads:
        ends = []
        try:
            for blocked, work in enumerate(order if first == "the reading" else reversed(order), 1):
                ends.append(threads.submit(work))
                wait_until_blocked(database, blocked)
        finally:
            database.execute(text("SELECT pg_advisory_unlock(9)"))
    for end in ends:
        end.result()

    kept = [(upload.receipt_id, upload.near_duplicate_of) for upload in storage.list_uploads(VISITOR)]
    flags = database.execute(text("SELECT receipt_id, earlier_id FROM near_duplicates")).all()
    assert kept == flags == ([(receipt_id, "up-1")] if first == "the reading" else [])
