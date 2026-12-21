import sys
from pathlib import Path

import pytest

from tally import run


def test_run_refuses_to_overwrite_saved_records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = tmp_path / "dev-30.jsonl"
    saved.write_text('{"receipt_id": "dev-000"}\n', encoding="utf-8")
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["tally.run", "dev", "--limit", "30"])

    with pytest.raises(SystemExit, match="never overwritten"):
        run.main()

    assert saved.read_text(encoding="utf-8") == '{"receipt_id": "dev-000"}\n'
