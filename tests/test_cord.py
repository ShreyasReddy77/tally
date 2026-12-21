import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from tally import cord
from tally.cord import load_split
from tally.receipt import LineItem, ReceiptFields


def write_cord_parquet(path: Path, labels: list[dict[str, object]]) -> None:
    """A tiny file in CORD v2's own layout: an image struct and the label as a JSON string."""
    pq.write_table(
        pa.table(
            {
                "image": [{"bytes": b"\x89PNG fake", "path": None} for _ in labels],
                "ground_truth": [json.dumps({"gt_parse": label, "meta": {}}) for label in labels],
            }
        ),
        path,
    )


def test_loader_gives_dev_labels_in_int_rupiah(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cord, "CORD_DIR", tmp_path)
    # Label strings as they appear in CORD v2 dev: separators, "Rp", cents, minus signs, a lone item as a dict.
    write_cord_parquet(
        tmp_path / "dev.parquet",
        [
            {
                "menu": [
                    {"nm": "REAL GANACHE", "cnt": "1", "price": "16,500"},
                    {"nm": ["-", "Gyro Platter"], "cnt": "2 x", "price": "Rp. 99.000"},
                    {"nm": "Air Mineral", "price": "Rp 5272.73"},
                    {"nm": "Discount BCA 15%", "cnt": "1", "price": "-Rp 34,363"},
                ],
                "sub_total": {"subtotal_price": "123 500", "tax_price": "12,350", "discount_price": "-5,000"},
                "total": {"total_price": "130.850", "cashprice": "150.000"},
            },
            {"menu": {"nm": "Kopi Susu", "cnt": "1x", "price": "23.000"}, "total": {"total_price": "23.000"}},
        ],
    )

    receipts = load_split("dev")

    assert [receipt.id for receipt in receipts] == ["dev-000", "dev-001"]
    assert receipts[0].image == b"\x89PNG fake"
    assert receipts[0].label == ReceiptFields(
        line_items=[
            LineItem(name="REAL GANACHE", quantity=1, price=16_500),
            LineItem(name="- Gyro Platter", quantity=2, price=99_000),
            LineItem(name="Air Mineral", quantity=None, price=5_273),
            LineItem(name="Discount BCA 15%", quantity=1, price=-34_363),
        ],
        subtotal=123_500,
        tax=12_350,
        service_charge=None,
        discount=5_000,
        total=130_850,
    )
    assert receipts[1].label.line_items == [LineItem(name="Kopi Susu", quantity=1, price=23_000)]


def test_loader_refuses_test_split_before_freeze() -> None:
    with pytest.raises(ValueError, match="sealed"):
        load_split("test")
