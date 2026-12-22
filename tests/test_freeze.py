import pytest

from tally import reader
from tally.freeze import setup_hash

# The setup the full dev run uses. A new value here means a new full dev run, so it needs his ok (T2).
FROZEN_SETUP_HASH = "73688ca9519b3873bdb70847950318039764b41aa372433a7fb3ea2c9e0b007c"


def test_a_changed_prompt_changes_the_setup_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    frozen = setup_hash()
    monkeypatch.setattr(reader, "READER_PROMPT", reader.READER_PROMPT + "Read the date too.")

    assert setup_hash() != frozen


def test_setup_is_still_the_frozen_one() -> None:
    assert setup_hash() == FROZEN_SETUP_HASH
