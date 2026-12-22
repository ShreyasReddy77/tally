from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from tally import PROJECT_DIR, storage
from tally.receipt import EvalRecord
from tally.seed import SAMPLE_IDS, seed


def test_seed_saves_chosen_dev_receipts_with_photo_and_verdict(saved_run: Path) -> None:
    seed(["dev-001", "dev-000"], saved_run)

    first, second = storage.list_samples()
    records = [EvalRecord.model_validate_json(line) for line in saved_run.read_text(encoding="utf-8").splitlines()]
    assert (first.receipt_id, first.verdict, first.mismatched_fields) == ("dev-000", records[0].verdict, [])
    assert (second.receipt_id, second.verdict) == ("dev-001", records[1].verdict)
    assert second.mismatched_fields == ["line_items", "total"]  # each once, though one item is both missed and extra
    photo = storage.load_image("dev-001")
    assert photo is not None
    with Image.open(BytesIO(photo)) as image:
        assert (image.format, image.size) == ("JPEG", (9, 8))
    assert storage.load_sample("dev-002") is None  # in the run, but not chosen
    assert storage.load_image("dev-002") is None


def test_seeding_twice_keeps_one_copy(saved_run: Path) -> None:
    seed(["dev-000", "dev-001"], saved_run)
    seed(["dev-000"], saved_run)

    assert [sample.receipt_id for sample in storage.list_samples()] == ["dev-000", "dev-001"]


def test_missing_database_url_is_named_in_the_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        storage.list_samples()


def test_every_sample_is_in_the_saved_dev_run() -> None:
    lines = (PROJECT_DIR / "runs" / "dev-100.jsonl").read_text(encoding="utf-8").splitlines()
    records = [EvalRecord.model_validate_json(line) for line in lines]
    outcomes = [record.verdict.outcome for record in records if record.receipt_id in SAMPLE_IDS]

    assert len(outcomes) == 8
    assert set(outcomes) == {"auto-approve", "review queue"}
