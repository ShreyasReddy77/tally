import json
from types import SimpleNamespace

import httpx
import pytest
from conftest import FakeLangfuse, FakeProvider, png

from tally import llm
from tally.check import check_receipt
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER

PHOTO = png(40, 60)


def fields(total: int = 23_000) -> str:
    """A reader's answer whose sums add up."""
    item = {"name": "Kopi Susu", "quantity": 1, "price": total}
    blank = dict.fromkeys(("subtotal", "tax", "service_charge", "discount"))
    return json.dumps({"line_items": [item], **blank, "total": total})


@pytest.fixture(autouse=True)
def readers(provider: FakeProvider) -> None:
    """The readers differ and the vote sides with the second, so a receipt takes three calls and waits in the queue."""
    provider.answers = {FLASH_LITE_READER: fields(25_000), HAIKU_READER: fields(), GEMINI_VOTER: fields()}


def nothing() -> None:
    pass


def test_a_visitors_check_gives_up_in_time(provider: FakeProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    seconds = [0.0]  # a clock that only waiting moves
    waits: list[float] = []

    def wait(length: float) -> None:
        waits.append(length)
        seconds.append(length)

    monkeypatch.setattr(llm, "time", SimpleNamespace(monotonic=lambda: sum(seconds), sleep=wait))
    monkeypatch.setattr(llm, "VISITOR_RETRY_WAIT_SECONDS", 3)
    provider.meanwhile = lambda: seconds.append(48)  # each call takes 48 seconds
    provider.busy_answers = 1

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    # Busy until 48, asked again at 51, answered at 99. The second reader has 1 second left, the vote is never asked.
    assert provider.calls == [FLASH_LITE_READER, FLASH_LITE_READER, HAIKU_READER]
    assert provider.timeouts == [100, 49, 1]
    assert max(waits) == 3


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.RemoteProtocolError, httpx.ConnectError])
def test_a_visitors_call_that_may_have_been_paid_is_not_sent_again(
    provider: FakeProvider, error: type[httpx.TransportError]
) -> None:
    provider.lost_calls = [error("no answer")]

    with pytest.raises(llm.NoAnswer), llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    assert len(provider.calls) == 1


def test_an_upload_leaves_no_trace_and_no_cache_file(
    provider: FakeProvider, langfuse: FakeLangfuse, capsys: pytest.CaptureFixture[str]
) -> None:
    with llm.for_a_visitor(nothing):
        check_receipt(PHOTO)

    assert langfuse.traces == []
    assert not llm.CACHE_DIR.exists()
    first, *others = capsys.readouterr().err.splitlines()
    assert first == f"upload: {FLASH_LITE_READER}, 9088 tokens, Rs 3.22, 0.0 s"
    assert len(others) == 2
