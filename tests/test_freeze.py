import pytest

from tally import reader
from tally.freeze import FREEZE_MARKER, setup_hash

# The setup the full dev run uses. A new value here means a new full dev run, so it needs his ok (T2).
FROZEN_SETUP_HASH = "570a40177b7c270d65e13b76a56f550eb5f6db0a50ba695cc8f550a0a5efb96c"


def test_a_changed_prompt_changes_the_setup_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    frozen = setup_hash()
    monkeypatch.setattr(reader, "READER_PROMPT", reader.READER_PROMPT + "Read the date too.")

    assert setup_hash() != frozen


def test_setup_is_still_the_frozen_one() -> None:
    assert setup_hash() == FROZEN_SETUP_HASH


def test_the_freeze_marker_names_the_frozen_setup() -> None:
    assert FREEZE_MARKER.read_text(encoding="utf-8") == FROZEN_SETUP_HASH + "\n"
