from io import BytesIO

import pytest
from PIL import Image

from tally.duplicates import points_apart, same_items, similar_photos
from tally.receipt import LineItem, ReceiptFields


def reading(*items: tuple[str, int | None, int | None], total: int | None = 23_000) -> ReceiptFields:
    return ReceiptFields(
        line_items=[LineItem(name=name, quantity=quantity, price=price) for name, quantity, price in items],
        subtotal=None,
        tax=None,
        service_charge=None,
        discount=None,
        total=total,
    )


WATER, RICE = ("MINERAL 600 ML", 1, 8_000), ("Nasi Goreng", 1, 15_000)


@pytest.mark.parametrize(
    ("other", "same"),
    [
        (reading(("1 MINERAL 600 ML", 1, 8_000), RICE), True),
        (reading(("MINERAL 600 ML", None, 8_000), RICE), True),
        (reading(("mineral-600-ml", 1, 8_000), ("NASI GORENG", 1, 15_000)), True),
        (reading(RICE, WATER), True),
        (reading(WATER, RICE, ("no ice", None, None), ("extra", 1, 0)), True),
        (reading(WATER, ("Nasi Goreng", 1, 15_500)), False),
        (reading(WATER), False),
        (reading(WATER, RICE, RICE), False),
        (reading(("Es Teh Manis", 1, 8_000), ("Ayam Bakar", 1, 15_000)), False),
    ],
    ids=[
        "a number",
        "no quantity",
        "small letters",
        "order",
        "no price",
        "other price",
        "one missing",
        "one twice",
        "other names",
    ],
)
def test_small_reading_differences_are_the_same_items(other: ReceiptFields, same: bool) -> None:
    assert same_items(reading(WATER, RICE), other) is same


@pytest.mark.parametrize(("name", "same"), [("abcxy", True), ("abxyz", False)])  # 6 and 4 of 10 letters are shared
def test_names_have_to_be_60_percent_alike(name: str, same: bool) -> None:
    assert same_items(reading(("abcde", 1, 500)), reading((name, 1, 500))) is same


def stripes(rising: int) -> bytes:
    """A photo as small as the image hash, brighter to the right at so many of its 256 points and darker at the rest."""
    grey = []
    for row in range(16):
        steps = min(max(rising - 16 * row, 0), 16)
        line = [100]
        for column in range(16):
            line.append(line[-1] + (5 if column < steps else -5))
        grey += line
    photo = BytesIO()
    Image.frombytes("L", (17, 16), bytes(grey)).save(photo, "PNG")
    return photo.getvalue()


def test_photos_are_similar_at_76_of_256_points_and_no_more() -> None:
    assert points_apart(stripes(0), stripes(256)) == 256
    assert similar_photos(points_apart(stripes(0), stripes(76)))
    assert not similar_photos(points_apart(stripes(0), stripes(77)))
