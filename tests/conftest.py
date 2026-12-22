import base64
import json
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from threading import Semaphore

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from PIL import Image

from tally import llm, tracing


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
    images: list[bytes] = field(default_factory=list)  # the image sent with each call, in order
    no_content: bool = False  # answers with a message that has no `content` key at all
    busy_answers: int = 0  # how many calls answer 503 "busy" before the provider answers normally
    lost_calls: list[httpx.TransportError] = field(default_factory=list)  # raised one per call before it answers
    credit: Semaphore = field(default_factory=lambda: Semaphore(100))  # calls the credit still pays for, then 402
    answered: list[tuple[str, bytes]] = field(default_factory=list)  # (model, image) of each call answered and paid


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeProvider:
    """Fakes every model provider at the HTTP edge with an OpenAI-style chat answer, chosen by the model asked."""
    fake = FakeProvider()

    def answer(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        model = body["model"]
        fake.calls.append(model)
        image_url = body["messages"][0]["content"][1]["image_url"]["url"]
        image = base64.b64decode(image_url.partition(",")[2])
        fake.images.append(image)
        if fake.lost_calls:
            raise fake.lost_calls.pop()
        if fake.busy_answers:
            fake.busy_answers -= 1
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        if not fake.credit.acquire(blocking=False):
            return httpx.Response(402, json={"error": {"message": "insufficient balance"}})
        fake.answered.append((model, image))
        message = {"role": "assistant"} if fake.no_content else {"role": "assistant", "content": fake.answers[model]}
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
