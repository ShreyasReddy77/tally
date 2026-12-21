import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest

from tally import llm


@dataclass
class FakeProvider:
    answers: dict[str, str] = field(default_factory=dict)  # model id -> the message content it answers with
    calls: list[str] = field(default_factory=list)  # model id of each call, in order


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeProvider:
    """Fakes every model provider at the HTTP edge with an OpenAI-style chat answer, chosen by the model asked."""
    fake = FakeProvider()

    def answer(request: httpx.Request) -> httpx.Response:
        model = json.loads(request.content)["model"]
        fake.calls.append(model)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": fake.answers[model]},
                    }
                ],
                "usage": {"prompt_tokens": 1200, "completion_tokens": 40, "total_tokens": 1240},
            },
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm, "http", httpx.Client(transport=httpx.MockTransport(answer)))
    monkeypatch.setattr(llm, "_last_call", {})  # no pacing wait carried over from another test
    return fake
