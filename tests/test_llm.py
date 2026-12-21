import json

import pytest
from conftest import FakeProvider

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
