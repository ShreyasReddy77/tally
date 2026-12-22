import base64
import hashlib
import json
import os
from io import BytesIO
from types import SimpleNamespace

import httpx
import pytest
from conftest import FakeLangfuse, FakeProvider, png
from PIL import Image
from pydantic import ValidationError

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


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError])
def test_timed_out_or_dropped_call_is_retried_then_answers(
    provider: FakeProvider, error: type[httpx.TransportError]
) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    provider.lost_calls = [error("no answer"), error("no answer")]

    answer = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 3
    assert answer.total == 23_000


def test_a_mistake_of_ours_is_not_retried(provider: FakeProvider) -> None:
    provider.lost_calls = [httpx.LocalProtocolError("illegal header value")]

    with pytest.raises(httpx.LocalProtocolError):
        llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 1


def test_a_reply_without_content_is_paid_for_once(provider: FakeProvider) -> None:
    provider.no_content = True

    for _ in range(2):
        with pytest.raises(ValidationError):
            llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert len(provider.calls) == 1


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
    waits: list[float] = []  # a fake clock that only waiting moves: the real one ticks too coarsely on Windows
    clock = SimpleNamespace(monotonic=lambda: sum(waits), sleep=waits.append)
    monkeypatch.setattr(llm, "time", clock)

    for prompt in ("first", "second", "third"):
        llm.ask(GEMINI_VOTER, prompt, IMAGE, ReceiptFields)

    assert waits == pytest.approx([0.0, 0.2, 0.2])


def test_call_log_says_why_each_answer_ended(provider: FakeProvider) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)

    llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    [line] = (llm.CACHE_DIR / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["finish_reason"] == "stop"


def test_each_model_call_is_traced_without_the_image(provider: FakeProvider, langfuse: FakeLangfuse) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)

    llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)
    llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)  # from the cache: no call, no trace

    assert len(langfuse.traces) == 1
    [span] = json.loads(langfuse.traces[0])["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert span["traceId"] == hashlib.sha256(IMAGE).hexdigest()[:32]
    assert int(span["endTimeUnixNano"]) >= int(span["startTimeUnixNano"])
    attributes = {attribute["key"]: attribute["value"]["stringValue"] for attribute in span["attributes"]}
    assert attributes["langfuse.observation.model.name"] == GEMINI_VOTER
    assert json.loads(attributes["langfuse.observation.output"]) == ANSWER
    # 9,088 in all - 1,345 in = 7,743 out, thinking included.
    assert json.loads(attributes["langfuse.observation.usage_details"]) == {"input": 1345, "output": 7743}
    assert attributes["langfuse.observation.metadata.cost_inr"] == "3.22"
    for image in (IMAGE, provider.images[0]):
        assert base64.b64encode(image).decode("ascii") not in langfuse.traces[0]


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ConnectTimeout("no answer in time")])
def test_failed_trace_neither_stops_nor_repeats_the_call(
    provider: FakeProvider,
    langfuse: FakeLangfuse,
    capsys: pytest.CaptureFixture[str],
    failure: httpx.Response | httpx.HTTPError,
) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    langfuse.failure = failure

    first = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)
    second = llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields)

    assert first == second
    assert len(provider.calls) == 1
    assert "trace lost" in capsys.readouterr().err


def test_no_langfuse_keys_means_no_trace(
    provider: FakeProvider, langfuse: FakeLangfuse, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider.answers[GEMINI_VOTER] = json.dumps(ANSWER)
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY")

    assert llm.ask(GEMINI_VOTER, "Read this receipt.", IMAGE, ReceiptFields).total == 23_000
    assert langfuse.traces == []
