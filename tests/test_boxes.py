import json
from io import BytesIO

import pytest
from conftest import FakeProvider, png, real_verdict
from PIL import Image

from tally import storage
from tally.boxes import find_boxes, save_queue_boxes
from tally.reader import FLASH_LITE_READER

TALL_PHOTO = png(100, 200)


def answer_with(provider: FakeProvider, *boxes: tuple[int, list[int] | None]) -> None:
    found = [{"number": number, "printed": "a line", "box_2d": box} for number, box in boxes]
    provider.answers[FLASH_LITE_READER] = json.dumps({"boxes": found})


@pytest.mark.parametrize(
    ("size", "box_2d"),
    [
        ((100, 200), [500, 100, 600, 400]),  # tall: the model's 1000 is 200 pixels both ways
        ((200, 100), [250, 200, 300, 800]),  # wide
    ],
)
def test_boxes_are_fractions_of_the_photo(provider: FakeProvider, size: tuple[int, int], box_2d: list[int]) -> None:
    answer_with(provider, (1, box_2d))

    [box] = find_boxes(png(*size), real_verdict("dev-028"))

    assert (box.field, box.item) == ("line_items", 1)
    assert (box.left, box.top, box.width, box.height) == pytest.approx((0.2, 0.5, 0.6, 0.1))
    with Image.open(BytesIO(provider.images[0])) as sent:
        assert sent.size == (200, 200)


def test_a_box_rounded_up_past_the_edge_ends_on_the_edge(provider: FakeProvider) -> None:
    # A photo two thirds as wide as its canvas ends at 666.7 of 1000, which the model can only give as 667.
    answer_with(provider, (1, [500, 100, 600, 667]))

    [box] = find_boxes(png(200, 300), real_verdict("dev-028"))

    assert box.left + box.width == pytest.approx(1)
    assert box.left + box.width <= 1


def test_only_doubtful_fields_with_a_value_are_asked_for(provider: FakeProvider) -> None:
    answer_with(provider)

    find_boxes(TALL_PHOTO, real_verdict("dev-008"))  # its discount is doubtful too, but blank
    find_boxes(TALL_PHOTO, real_verdict("dev-095"))  # doubtful service charge and discount, both blank

    asked = [[line for line in prompt.splitlines() if line[:1].isdigit()] for prompt in provider.prompts]
    assert asked == [
        ['1. Item "AMOUNT", -7,800', '2. Item "MIKA KECIL", 0'],
        ["1. Subtotal, 27,272", "2. Tax, 2,700", "3. Total to pay, 30,000"],
    ]
    assert provider.calls == [FLASH_LITE_READER] * 2


def test_nothing_to_ask_for_makes_no_call(provider: FakeProvider) -> None:
    only_a_blank = real_verdict("dev-095").model_copy(update={"doubtful": {"discount": ["failed sum"]}})

    assert find_boxes(TALL_PHOTO, only_a_blank) == []
    assert provider.calls == []


@pytest.mark.parametrize(
    "nonsense",
    [
        (2, None),
        (2, []),
        (2, [500, 100, 600]),
        (2, [500, 100, 500, 400]),  # no height
        (2, [500, 400, 600, 100]),  # right before left
        (2, [500, 100, 600, 501]),  # ends on the canvas beside the photo
        (2, [900, 100, 1001, 400]),
        (2, [-1, 100, 600, 400]),
        (2, [500, -1, 600, 400]),
        (4, [500, 100, 600, 400]),  # only 3 were asked for
        (0, [500, 100, 600, 400]),
    ],
)
def test_a_box_that_makes_no_sense_is_dropped(provider: FakeProvider, nonsense: tuple[int, list[int] | None]) -> None:
    answer_with(provider, (1, [0, 0, 1000, 500]), nonsense)

    boxes = find_boxes(TALL_PHOTO, real_verdict("dev-095"))

    assert [box.field for box in boxes] == ["subtotal"]  # the good one, as large as the photo, stays


@pytest.mark.usefixtures("samples")
def test_the_queue_is_boxed_and_no_other_sample(provider: FakeProvider, capsys: pytest.CaptureFixture[str]) -> None:
    answer_with(provider, (1, [100, 100, 200, 400]))

    save_queue_boxes()

    assert [box.field for box in storage.load_boxes("dev-001")] == ["line_items"]
    assert capsys.readouterr().out == "dev-001: boxes saved: 1\n"  # dev-000 is auto-approved


@pytest.mark.usefixtures("samples")
def test_an_off_shape_answer_saves_no_boxes(provider: FakeProvider) -> None:
    provider.answers[FLASH_LITE_READER] = "I can not find these."

    save_queue_boxes()

    assert len(provider.calls) == 1
    assert storage.load_boxes("dev-001") == []
