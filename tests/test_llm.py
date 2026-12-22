import json
import os
import time
from io import BytesIO

import httpx
import pytest
from conftest import FakeProvider, png
from PIL import Image

from tally import llm
from tally.reader import GEMINI_VOTER
from tally.receipt import ReceiptFields

IMAGE = png(8, 8)
ANSWER: dict[str, object] = {
    "line_items": [],
    "subtotal": None,
    "tax": None,
    "service_charge": None,
    "discount": None,
    "total": 23_000,
}


def test_rerun_makes_no_provider_call(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)

    first = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)
    second = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 1
    assert first == second
    assert first.total == 23_000


def test_model_off_the_allowed_list_is_refused(provider: FakeProvider) -> None:
    with pytest.raises(ValueError, match="allowed list"):
        llm.ask("google/gemini-3.1-pro-preview", "Read this receipt.", IMAGE, ReceiptFields)

    assert provider.calls == []


def test_busy_provider_is_retried_then_answers(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    provider.busy_answers = 3

    answer = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 4
    assert answer.total == 23_000


def test_provider_busy_past_every_retry_stops_the_run(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    provider.busy_answers = 4

    with pytest.raises(httpx.HTTPStatusError):
        llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)


def test_timed_out_call_is_retried_then_answers(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    provider.timeouts = 2

    answer = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 3
    assert answer.total == 23_000


def test_a_large_png_is_sent_as_a_full_size_jpeg_the_provider_accepts(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    noise = BytesIO()  # noise does not compress, so this PNG is about 10.8 MB
    Image.frombytes("RGB", (1500, 2400), os.urandom(1500 * 2400 * 3)).save(noise, "PNG")

    llm.ask(GEMINI_VOTER, "Read this receipt.", noise.getvalue(), ReceiptFields)

    sent = Image.open(BytesIO(provider.images[0]))
    assert (sent.format, sent.size) == ("JPEG", (1500, 2400))
    assert len(provider.images[0]) * 4 / 3 < 5 * 1024 * 1024


def test_calls_are_paced(provider: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    monkeypatch.setattr(llm, "SECONDS_BETWEEN_CALLS", 0.2)

    started = time.monotonic()
    for prompt in ("first", "second", "third"):
        llm.ask(GEMINI_VOTER, prompt, IMAGE, ReceiptFields)

    assert time.monotonic() - started >= 0.4
