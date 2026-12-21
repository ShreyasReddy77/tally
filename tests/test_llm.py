import json
from pathlib import Path

import httpx
import pytest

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


@pytest.fixture
def provider_calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[httpx.Request]:
    """Fakes the model provider at the HTTP edge with an OpenAI-style chat answer and records each call."""
    calls: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(ANSWER)},
                    }
                ],
                "usage": {"prompt_tokens": 1200, "completion_tokens": 40, "total_tokens": 1240},
            },
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm, "http", httpx.Client(transport=httpx.MockTransport(answer)))
    return calls


def test_rerun_makes_no_provider_call(provider_calls: list[httpx.Request]) -> None:
    first = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)
    second = llm.ask("gemini-3.8-flash", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert len(provider_calls) == 1
    assert first == second
    assert first.total == 23_000


def test_model_off_free_list_is_refused(provider_calls: list[httpx.Request]) -> None:
    with pytest.raises(ValueError, match="free list"):
        llm.ask("gemini-3.1-pro-preview", "Read this receipt.", b"\x89PNG fake", ReceiptFields)

    assert provider_calls == []
