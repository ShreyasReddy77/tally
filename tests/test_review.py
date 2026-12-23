from pathlib import Path

import pytest
from conftest import real_verdict

from tally import storage
from tally.receipt import FieldBox
from tally.review import changes, doubtful_items
from tally.seed import seed

VISITOR = "a" * 32
BOX = FieldBox(field="line_items", item=0, left=0.25, top=0.5, width=0.5, height=0.125)

pytestmark = pytest.mark.usefixtures("samples")


@pytest.mark.parametrize(
    ("receipt_id", "items"),
    [
        ("dev-008", [1, 2]),  # "AMOUNT" and "MIKA KECIL": not in every reading
        ("dev-028", [1]),  # "donnut" in two readings, "donut" in the third
        ("dev-021", []),  # its amounts are doubtful, its items are not
    ],
)
def test_doubtful_items_are_the_ones_the_readers_differ_on(receipt_id: str, items: list[int]) -> None:
    assert doubtful_items(real_verdict(receipt_id)) == items


def test_every_item_is_doubtful_when_none_stands_out() -> None:
    verdict = real_verdict("dev-028")
    same = dict.fromkeys(verdict.readings, verdict.fields)
    failed_sum = verdict.model_copy(update={"readings": same, "doubtful": {"line_items": ["failed sum"]}})

    assert doubtful_items(failed_sum) == [0, 1]


def test_seeding_again_drops_the_old_boxes_and_keeps_reviews(saved_run: Path) -> None:
    sample = storage.load_sample("dev-001")
    assert sample is not None
    read = sample.verdict.fields
    corrected = read.model_copy(update={"total": 25_000})
    for receipt_id in ("dev-000", "dev-001"):
        storage.save_boxes(receipt_id, [BOX])
    assert storage.decide(VISITOR, "dev-001", "approve", corrected, changes(read, corrected))

    seed(["dev-001"], saved_run)

    assert storage.load_boxes("dev-001") == []
    assert storage.load_boxes("dev-000") == [BOX]  # only the receipt that was seeded again
    review = storage.load_reviews(VISITOR)["dev-001"]
    assert (review.decision, review.fields.total) == ("approve", 25_000)
    assert len(storage.list_audit_events(VISITOR)) == 1
