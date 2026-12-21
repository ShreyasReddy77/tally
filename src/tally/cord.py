"""CORD v2 loader: downloads the pinned parquet for a split and turns its labels into ReceiptFields in whole Rupiah."""

import json
import re
from pathlib import Path
from typing import Any, Literal

import httpx
import pyarrow.parquet as pq

from tally.receipt import LineItem, Receipt, ReceiptFields

type Split = Literal["dev", "test"]

CORD_DIR = Path(__file__).resolve().parents[2] / "data" / "cord"
REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"
# Only dev is listed: the test file is never downloaded before the freeze (T1).
SPLIT_FILES = {"dev": "data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet"}
DOWNLOAD_TIMEOUT_SECONDS = 600

_CENTS = re.compile(r"[.,]\d{2}$")  # "8000.00": thousands groups have 3 digits, so 2 after the mark are cents


def load_split(split: Split, data_dir: Path = CORD_DIR) -> list[Receipt]:
    """Every receipt of the split with its label, in file order; ids are "dev-000" and so on."""
    if split not in SPLIT_FILES:
        raise ValueError(f"The {split} split is sealed until the freeze (CODING_STANDARDS T1-T2).")
    path = data_dir / f"{split}.parquet"
    if not path.exists():
        _download(SPLIT_FILES[split], path)
    rows = pq.read_table(path, columns=["image", "ground_truth"]).to_pylist()
    return [
        Receipt(id=f"{split}-{index:03d}", image=row["image"]["bytes"], label=_label(row["ground_truth"]))
        for index, row in enumerate(rows)
    ]


def _download(file: str, path: Path) -> None:
    url = f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{REVISION}/{file}"
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        with partial.open("wb") as out:
            for chunk in response.iter_bytes():
                out.write(chunk)
    partial.replace(path)  # only a complete download gets the real name


def _label(ground_truth: str) -> ReceiptFields:
    parse = json.loads(ground_truth)["gt_parse"]
    menu = parse.get("menu", [])
    sub_total = parse.get("sub_total", {})
    return ReceiptFields(
        line_items=[_line_item(item) for item in ([menu] if isinstance(menu, dict) else menu)],
        subtotal=_number(sub_total.get("subtotal_price")),
        tax=_number(sub_total.get("tax_price")),
        service_charge=_number(sub_total.get("service_price")),
        discount=_number(sub_total.get("discount_price")),
        total=_number(parse.get("total", {}).get("total_price")),
    )


def _line_item(item: dict[str, Any]) -> LineItem:
    name = item["nm"]
    return LineItem(
        name=" ".join(name) if isinstance(name, list) else name,  # a few labels split one name into pieces
        quantity=_number(item.get("cnt")),
        price=_number(item.get("price")),
    )


def _number(text: str | None) -> int | None:
    """The whole number in a label string: "Rp. 99.000" -> 99000, "8000.00" -> 8000, "2 x" -> 2, "-5,000" -> 5000.

    A discount's minus sign is dropped: the validation rules subtract the discount themselves.
    """
    if text is None:
        return None
    digits = re.sub(r"\D", "", _CENTS.sub("", text))
    return int(digits) if digits else None
