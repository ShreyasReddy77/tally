import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pytest
from conftest import FakeProvider, save_the_report
from fastapi.testclient import TestClient
from PIL import Image

from tally import storage
from tally.api import app

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("samples")


@pytest.fixture(autouse=True)
def report(saved_run: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    save_the_report(saved_run, monkeypatch)


def test_sample_list_gives_each_sample_with_its_outcome_and_total() -> None:
    answer = client.get("/api/samples")

    assert answer.status_code == 200
    assert answer.json() == [
        {"receipt_id": "dev-000", "outcome": "auto-approve", "total": 23_000, "doubtful_fields": 0},
        {"receipt_id": "dev-001", "outcome": "review queue", "total": 32_000, "doubtful_fields": 2},
    ]


def test_sample_receipt_gives_fields_confidences_reasons_and_outcome() -> None:
    answer = client.get("/api/samples/dev-001")

    assert answer.status_code == 200
    assert answer.json() == {
        "receipt_id": "dev-001",
        "fields": {
            "line_items": [{"name": "Kopi Hitam", "quantity": 2, "price": 25_000}],
            "subtotal": None,
            "tax": None,
            "service_charge": None,
            "discount": None,
            "total": 32_000,
        },
        "confidence": {
            "line_items": 0.25,
            "subtotal": 1.0,
            "tax": 1.0,
            "service_charge": 1.0,
            "discount": 1.0,
            "total": 0.5,
        },
        "doubtful": {"line_items": ["disagreement", "failed sum"], "total": ["failed sum"]},
        "outcome": "review queue",
        "score": 0.25,
        "threshold": 1.0,
        "mismatched_fields": ["line_items", "total"],
    }


def test_sample_photo_is_the_stored_jpeg() -> None:
    answer = client.get("/api/samples/dev-001/image")

    assert answer.status_code == 200
    assert answer.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(answer.content)) as photo:
        assert (photo.format, photo.size) == ("JPEG", (9, 8))  # the photo of dev-001, not of its neighbour


@pytest.mark.parametrize("path", ["/api/samples/dev-999", "/api/samples/dev-999/image"])
def test_unknown_sample_is_a_404_with_a_message(path: str) -> None:
    answer = client.get(path)

    assert answer.status_code == 404
    assert answer.json() == {"detail": "There is no sample receipt dev-999."}
    assert "cache-control" not in answer.headers


@pytest.mark.parametrize("path", ["/api/samples", "/api/samples/dev-000", "/api/samples/dev-000/image", "/api/reports"])
def test_good_answers_are_cached_so_most_visitors_never_wake_the_database(path: str) -> None:
    assert client.get(path).headers["cache-control"] == "public, max-age=300, s-maxage=86400"


def test_unseeded_database_gives_an_empty_list_that_is_not_cached(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'unseeded.db').as_posix()}")

    answer = client.get("/api/samples")

    assert (answer.status_code, answer.json()) == (200, [])
    assert "cache-control" not in answer.headers  # else the site stays empty for a day after the seed


def test_reports_give_the_numbers_of_the_saved_run(saved_run: Path) -> None:
    answer = client.get("/api/reports")

    assert answer.status_code == 200
    assert answer.json() == [
        {
            "split": "dev",
            "command": f"uv run python -m tally.score dev {saved_run.as_posix()}",
            "target": 0.97,
            "threshold": 1.0,
            "receipts": 3,
            "auto_approved": 2,
            "auto_approved_different": 1,
            "auto_approved_fully_correct": 2,
            "auto_approved_strictly_correct": 2,
            "accept_all": 2,
            "one_reader_no_checks": 2,
            "second_reader_no_checks": 3,
            "curve": [
                {"threshold": 1.0, "auto_approved": 2, "fully_correct": 2},
                {"threshold": 0.25, "auto_approved": 3, "fully_correct": 2},
            ],
        }
    ]


def test_the_test_report_comes_first_once_it_is_saved() -> None:
    [dev] = storage.list_reports()
    storage.save_report(dev.model_copy(update={"split": "test"}))

    assert [report["split"] for report in client.get("/api/reports").json()] == ["test", "dev"]


def test_no_saved_report_is_an_empty_list_that_is_not_cached(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'unsaved.db').as_posix()}")

    answer = client.get("/api/reports")

    assert (answer.status_code, answer.json()) == (200, [])
    assert "cache-control" not in answer.headers  # else the site says "No result yet" for a day after the save


def test_samples_are_served_with_no_model_call(provider: FakeProvider) -> None:
    for path in (
        "/api/samples",
        "/api/samples/dev-001",
        "/api/samples/dev-001/image",
        "/api/reports",
        "/api/review",
        "/api/review/audit",
        "/api/review/dev-001",
    ):
        assert client.get(path).status_code == 200

    assert provider.calls == []


def test_missing_database_url_stops_the_api_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"), TestClient(app):
        pass


def test_api_starts_without_the_model_gateway_or_pyarrow() -> None:
    script = "import sys, tally.api; print(*sys.modules)"
    loaded = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True).stdout.split()

    assert "tally.api" in loaded
    assert not {"tally.llm", "tally.cord", "pyarrow"} & set(loaded)
