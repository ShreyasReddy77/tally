import json
import os
from io import BytesIO

import httpx
import pytest
from conftest import FakeProvider
from PIL import Image

from tally import llm
from tally.receipt import ReceiptFields

ANSWER: dict[str, object] = {
    "line_items": [],
    "subtotal": None,
    "tax": None,
    "service_charge": None,
    "discount": None,
    "total": 23_000,
}


def test_rerun_makes_no_provider_call(provider: FakeProvider) -> None:
    provider.answers["gemini-3.8-flash"] = json.dumps(ANSWER)

    first = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)
    second = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert len(provider.calls) == 1
    assert first == second
    assert first.total == 23_000


def test_model_off_free_list_is_refused(provider: FakeProvider) -> None:
    with pytest.raises(ValueError, match="free list"):
        llm.ask("gemini-3.1-pro-preview", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert provider.calls == []


def test_busy_provider_is_retried_then_answers(provider: FakeProvider) -> None:
    provider.answers["gemini-3.8-flash"] = json.dumps(ANSWER)
    provider.busy_answers = 3

    answer = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert len(provider.calls) == 4
    assert answer.total == 23_000


def test_provider_busy_past_every_retry_stops_the_run(provider: FakeProvider) -> None:
    provider.answers["gemini-3.8-flash"] = json.dumps(ANSWER)
    provider.busy_answers = 4

    with pytest.raises(httpx.HTTPStatusError):
        llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)


def test_timed_out_call_is_retried_then_answers(provider: FakeProvider) -> None:
    provider.answers["gemini-3.8-flash"] = json.dumps(ANSWER)
    provider.timeouts = 2

    answer = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert len(provider.calls) == 3
    assert answer.total == 23_000


def test_only_an_image_over_the_size_limit_is_shrunk(provider: FakeProvider) -> None:
    provider.answers["gemini-3.8-flash"] = json.dumps(ANSWER)
    noise = BytesIO()  # noise does not compress, so this PNG is about 10.8 MB
    Image.frombytes("RGB", (1500, 2400), os.urandom(1500 * 2400 * 3)).save(noise, "PNG")
    oversized = noise.getvalue()
    assert len(oversized) > llm.MAX_IMAGE_BYTES

    llm.ask("gemini-3.8-flash", "Read this receipt.", oversized, ReceiptFields)
    llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    shrunk, untouched = provider.images
    assert len(shrunk) <= llm.MAX_IMAGE_BYTES
    assert Image.open(BytesIO(shrunk)).size == (1125, 1800)
    assert untouched == b"\x89PNG fake"
