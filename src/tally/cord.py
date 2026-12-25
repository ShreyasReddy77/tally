"""CORD v2 loader: downloads the pinned parquet for a split and turns its labels into ReceiptFields in whole Rupiah."""

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pyarrow.parquet as pq

from tally import DATA_DIR
from tally.freeze import refuse_unless_frozen
from tally.receipt import LineItem, Receipt, ReceiptFields, Split

CORD_DIR = DATA_DIR / "cord"
REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"
SPLIT_FILES: dict[Split, str] = {
    "dev": "data/validation-00000-of-00001-cc3c5779fe22e8ca.parquet",
    "test": "data/test-00000-of-00001-9c204eb3f4e11791.parquet",
}
DOWNLOAD_TIMEOUT_SECONDS = 600

# "8000.00", "1.00x": thousands groups have 3 digits, so 1 or 2 after the last mark are cents. "Rp.0" has none.
_CENTS = re.compile(r"(?<=\d)[.,](\d{1,2})(?=\D*$)")
_RATE = re.compile(r".*%(?=.*\d)")  # "Pb1 10% 7,000": the tax's name and rate are printed before the amount


def load_split(split: Split) -> list[Receipt]:
    """Every receipt of the split with its label, in file order; ids are "dev-000" and so on."""
    if split == "test":
        refuse_unless_frozen()
    path = CORD_DIR / f"{split}.parquet"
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
    subtotals = _numbers(sub_total, "subtotal_price")
    return ReceiptFields(
        line_items=[_line_item(item) for item in ([menu] if isinstance(menu, dict) else menu)],
        subtotal=subtotals[0] if subtotals else None,  # a later one already has the tax or the discount in it
        tax=_last(_numbers(sub_total, "tax_price")),
        service_charge=_last(_numbers(sub_total, "service_price")),
        discount=_positive(_last(_numbers(sub_total, "discount_price"))),
        total=_last(_numbers(parse.get("total", {}), "total_price")),
    )


def _line_item(item: dict[str, Any]) -> LineItem:
    name = item.get("nm", "")  # a few labels leave the name out
    return LineItem(
        name=" ".join(name) if isinstance(name, list) else name,  # a few labels split one name into pieces
        quantity=_last(_numbers(item, "cnt")),
        price=_last(_numbers(item, "price")),
    )


def _numbers(section: dict[str, Any] | list[dict[str, Any]], key: str) -> list[int]:
    """Every number the label gives for one field: a few labels have a value, or the whole section, more than once."""
    values = [block.get(key) for block in (section if isinstance(section, list) else [section])]
    texts = [text for value in values for text in (value if isinstance(value, list) else [value])]
    return [number for text in texts if (number := _number(text)) is not None]


def _last(numbers: list[int]) -> int | None:
    """The last number that is not 0: a total is printed again after rounding, and a 0 beside an amount says nothing."""
    return next((number for number in reversed(numbers) if number), 0 if numbers else None)


def _number(text: str | None) -> int | None:
    """The whole number in a label string: "Rp. 99.000" -> 99000, "-Rp 34,363" -> -34363, "2 x" -> 2.

    Cents round to the nearest Rupiah: "5272.73" -> 5273.
    """
    if text is None:
        return None
    text = _RATE.sub("", text)
    cents = _CENTS.search(text)
    digits = re.sub(r"\D", "", text[: cents.start()] if cents else text)
    if not digits:
        return None
    rounded = int(digits) + (1 if cents and cents.group(1) >= "5" else 0)
    return -rounded if text.lstrip().startswith("-") else rounded


def _positive(amount: int | None) -> int | None:
    """Labels print a discount either way ("-5,000" or "5,000"); Tally keeps it positive and subtracts it."""
    return None if amount is None else abs(amount)
