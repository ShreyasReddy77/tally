import base64
import json
import random
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, tzinfo
from io import BytesIO
from pathlib import Path
from threading import Semaphore
from typing import Any, Self

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tally import PROJECT_DIR, cord, llm, score, storage, tracing
from tally.api import app
from tally.freeze import setup_hash
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.receipt import FIELD_NAMES, EvalRecord, LineItem, ReceiptFields, Verdict
from tally.seed import seed


def png(width: int, height: int) -> bytes:
    """A blank receipt photo, since the gateway opens every image to send it as JPEG."""
    photo = BytesIO()
    Image.new("RGB", (width, height), "white").save(photo, "PNG")
    return photo.getvalue()


def write_cord_parquet(path: Path, labels: list[dict[str, object]], images: list[bytes] | None = None) -> None:
    """A tiny file in CORD v2's own layout: an image struct and the label as a JSON string."""
    pq.write_table(
        pa.table(
            {
                "image": [{"bytes": image, "path": None} for image in images or [b"\x89PNG fake"] * len(labels)],
                "ground_truth": [json.dumps({"gt_parse": label, "meta": {}}) for label in labels],
            }
        ),
        path,
    )


@dataclass
class FakeProvider:
    answers: dict[str, str] = field(default_factory=dict)  # model id -> the message content it answers with
    calls: list[str] = field(default_factory=list)  # model id of each call, in order
    prompts: list[str] = field(default_factory=list)  # the text sent with each call, in order
    images: list[bytes] = field(default_factory=list)  # the image sent with each call, in order
    no_content: bool = False  # answers with a message that has no `content` key at all
    no_usage: bool = False  # answers without the `usage` that every answer has
    busy_answers: int = 0  # how many calls answer `busy_status` before the provider answers normally
    busy_status: int = 503
    lost_calls: list[httpx.TransportError] = field(default_factory=list)  # raised one per call before it answers
    credit: Semaphore = field(default_factory=lambda: Semaphore(100))  # calls the credit still pays for, then 402
    timeouts: list[float] = field(default_factory=list)  # how long each call may wait for its answer
    meanwhile: Callable[[], object] = lambda: None  # runs while a call is out, before it is answered
    answered: list[tuple[str, bytes]] = field(default_factory=list)  # (model, image) of each call answered and paid


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeProvider:
    """Fakes every model provider at the HTTP edge with an OpenAI-style chat answer, chosen by the model asked."""
    fake = FakeProvider()

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        model = body["model"]
        fake.calls.append(model)
        prompt, photo = body["messages"][0]["content"]
        fake.prompts.append(prompt["text"])
        image = base64.b64decode(photo["image_url"]["url"].partition(",")[2])
        fake.images.append(image)
        fake.timeouts.append(request.extensions["timeout"]["read"])
        fake.meanwhile()
        if fake.lost_calls:
            raise fake.lost_calls.pop()
        if fake.busy_answers:
            fake.busy_answers -= 1
            return httpx.Response(fake.busy_status, json={"error": {"message": "high demand"}})
        if not fake.credit.acquire(blocking=False):
            return httpx.Response(402, json={"error": {"message": "insufficient balance"}})
        fake.answered.append((model, image))
        message = {"role": "assistant"} if fake.no_content else {"role": "assistant", "content": fake.answers[model]}
        if fake.no_usage:
            return httpx.Response(200, json={"choices": [{"index": 0, "message": message}]})
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": message,
                    }
                ],
                # As aicredits.in reports it: hidden thinking shows only in the total, the cost is in Rupees.
                "usage": {"prompt_tokens": 1345, "completion_tokens": 63, "total_tokens": 9088, "cost": 3.22},
            },
        )

    monkeypatch.setenv("AICREDITS_API_KEY", "test-key")
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)  # no test sends a real trace
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm, "http", httpx.Client(transport=httpx.MockTransport(answer)))
    monkeypatch.setattr(llm, "RETRY_WAITS_SECONDS", (0, 0, 0))
    monkeypatch.setattr(llm, "VISITOR_RETRY_WAIT_SECONDS", 0)
    monkeypatch.setattr(llm, "SECONDS_BETWEEN_CALLS", 0.0)
    monkeypatch.setattr(llm, "_next_call", 0.0)  # no pacing wait carried over from another test
    return fake


@dataclass
class FakeLangfuse:
    traces: list[str] = field(default_factory=list)  # the body of each trace sent
    failure: httpx.Response | httpx.HTTPError | None = None  # what it answers instead of taking the trace


@pytest.fixture
def langfuse(provider: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> FakeLangfuse:
    """Fakes Langfuse at the HTTP edge, with keys set, next to the fake model provider."""
    fake = FakeLangfuse()

    def take(request: httpx.Request) -> httpx.Response:
        fake.traces.append(request.content.decode("utf-8"))
        if isinstance(fake.failure, httpx.HTTPError):
            raise fake.failure
        return fake.failure or httpx.Response(200, json={})

    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "test-public")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-secret")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://langfuse.test")
    monkeypatch.setattr(tracing, "http", httpx.Client(transport=httpx.MockTransport(take)))
    return fake


@pytest.fixture
def saved_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A saved run over three dev receipts, their CORD file, and DATABASE_URL naming an empty SQLite file.

    dev-000 is approved and right. dev-001 is in review: its sums fail, and its total and an item differ from the label.
    """
    coffee = {"nm": "Kopi Susu", "cnt": "1", "price": "23.000"}
    label: dict[str, object] = {"menu": coffee, "total": {"total_price": "23.000"}}
    monkeypatch.setattr(cord, "CORD_DIR", tmp_path)
    write_cord_parquet(tmp_path / "dev.parquet", [label] * 3, [png(width, 8) for width in (8, 9, 10)])

    right = ReceiptFields(
        line_items=[LineItem(name="Kopi Susu", quantity=1, price=23_000)],
        subtotal=None,
        tax=None,
        service_charge=None,
        discount=None,
        total=23_000,
    )
    approved = Verdict(
        readings={FLASH_LITE_READER: right, HAIKU_READER: right},
        fields=right,
        confidence=dict.fromkeys(FIELD_NAMES, 1.0),
        doubtful={},
        outcome="auto-approve",
    )
    wrong = right.model_copy(
        update={"line_items": [LineItem(name="Kopi Hitam", quantity=2, price=25_000)], "total": 32_000}
    )
    in_review = Verdict(
        readings={FLASH_LITE_READER: wrong, HAIKU_READER: right, GEMINI_VOTER: None},
        fields=wrong,
        confidence={**approved.confidence, "line_items": 0.25, "total": 0.5},
        doubtful={"line_items": ["disagreement", "failed sum"], "total": ["failed sum"]},
        outcome="review queue",
    )
    run = tmp_path / "dev-3.jsonl"
    records = zip(("dev-000", "dev-001", "dev-002"), (approved, in_review, approved), strict=True)
    run.write_text(
        "".join(
            EvalRecord(receipt_id=id_, verdict=verdict, setup_hash=setup_hash()).model_dump_json() + "\n"
            for id_, verdict in records
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'tally.db').as_posix()}")
    return run


@pytest.fixture
def samples(saved_run: Path) -> None:
    """The approved receipt and the one in review, seeded in the database."""
    seed(["dev-000", "dev-001"], saved_run)


def real_verdict(receipt_id: str) -> Verdict:
    """The verdict a real dev receipt got in the published run."""
    lines = (PROJECT_DIR / "runs" / "dev-100.jsonl").read_text(encoding="utf-8").splitlines()
    records = {record.receipt_id: record for record in map(EvalRecord.model_validate_json, lines)}
    return records[receipt_id].verdict


def save_the_report(run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["tally.score", "dev", str(run), "--save"])
    score.main()


@pytest.fixture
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


def new_visitor() -> TestClient:
    """A browser that opened the upload page. Over https, else the client would not send the Secure cookie back."""
    browser = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    assert browser.get("/api/uploads").status_code == 200
    return browser


def rows(database: Path, *tables: str) -> dict[str, list[Any]]:
    """Every row of these tables, to compare them before and after. The API has no way to show boxes of any receipt."""
    with closing(sqlite3.connect(database)) as connection:
        return {table: connection.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall() for table in tables}


def reading(*items: tuple[str, int | None, int | None], total: int | None = 23_000) -> ReceiptFields:
    """A reading of these line items (name, quantity, price) and the total, with nothing else printed."""
    return ReceiptFields(
        line_items=[LineItem(name=name, quantity=quantity, price=price) for name, quantity, price in items],
        subtotal=None,
        tax=None,
        service_charge=None,
        discount=None,
        total=total,
    )


def drawn(seed: int) -> Image.Image:
    """A photo with a pattern of its own: blank ones are all alike to the image hash."""
    blocks = random.Random(seed).randbytes(10 * 14)
    return Image.frombytes("L", (10, 14), blocks).resize((500, 700), Image.Resampling.BICUBIC).convert("RGB")
