from pathlib import Path

import pytest
from conftest import write_cord_parquet

from tally import cord
from tally.cord import load_split
from tally.receipt import LineItem, ReceiptFields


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


def test_loader_reads_the_label_shapes_that_dev_does_not_have(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cord, "CORD_DIR", tmp_path)
    # Shapes from the labels of CORD v2 train: no name, a value printed twice, one digit of cents, a percentage.
    write_cord_parquet(
        tmp_path / "dev.parquet",
        [
            {
                "menu": [
                    {"cnt": ["TRIPPLE CHEESE", "1"], "price": "39,200.0"},
                    {"nm": "Teh", "cnt": "1.00x", "price": "Rp.0"},
                ],
                "sub_total": {
                    "subtotal_price": ["73,638", "81,002"],
                    "tax_price": ["9,817.8", "0"],
                    "service_price": "Pb1 10% 7,000",
                    "discount_price": ["0", "0"],
                },
                "total": {"total_price": ["55,834", "55,800"]},
            },
            {
                "menu": [],
                "sub_total": [
                    {"subtotal_price": "18,182", "discount_price": "-2.727", "tax_price": ["10.000%", "1,546"]},
                    {"subtotal_price": "15,455"},
                ],
            },
        ],
    )

    first, second = (receipt.label for receipt in load_split("dev"))

    assert first == ReceiptFields(
        line_items=[LineItem(name="", quantity=1, price=39_200), LineItem(name="Teh", quantity=1, price=0)],
        subtotal=73_638,
        tax=9_818,
        service_charge=7_000,
        discount=0,
        total=55_800,
    )
    assert second == ReceiptFields(
        line_items=[], subtotal=18_182, tax=1_546, service_charge=None, discount=2_727, total=None
    )
