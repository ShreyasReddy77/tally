import pytest

from tally import reader
from tally.freeze import setup_hash


def test_a_changed_prompt_changes_the_setup_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    frozen = setup_hash()
    monkeypatch.setattr(reader, "READER_PROMPT", reader.READER_PROMPT + "Read the date too.")

    assert setup_hash() != frozen
