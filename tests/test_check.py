import pytest
from conftest import FakeProvider, png

from tally.check import check_receipt
from tally.reader import FLASH_LITE_READER, GEMINI_VOTER, HAIKU_READER
from tally.receipt import LineItem, ReceiptFields

TART = LineItem(name="EGG TART", quantity=1, price=13_000)
TOAST = LineItem(name="PIZZA TOAST", quantity=1, price=16_000)
# Adds up: 13,000 + 16,000 = 29,000 subtotal; + 2,900 tax = 31,900 total.
GOOD = ReceiptFields(
    line_items=[TART, TOAST], subtotal=29_000, tax=2_900, service_charge=None, discount=None, total=31_900
)
IMAGE = png(8, 8)


def answer(fields: ReceiptFields) -> str:
    return fields.model_dump_json()


def test_agreeing_readers_with_sums_that_add_up_are_auto_approved(provider: FakeProvider) -> None:
    provider.answers = {FLASH_LITE_READER: answer(GOOD), HAIKU_READER: answer(GOOD)}

    verdict = check_receipt(IMAGE)

    assert verdict.fields == GOOD
    assert set(verdict.confidence.values()) == {1.0}
    assert verdict.doubtful == {}
    assert verdict.outcome == "auto-approve"
    assert GEMINI_VOTER not in provider.calls


def test_disagreement_is_doubtful_and_the_vote_breaks_it(provider: FakeProvider) -> None:
    misread_total = GOOD.model_copy(update={"total": 31_000})
    provider.answers = {
        FLASH_LITE_READER: answer(GOOD),
        HAIKU_READER: answer(misread_total),
        GEMINI_VOTER: answer(GOOD),
    }

    verdict = check_receipt(IMAGE)

    assert provider.calls.count(GEMINI_VOTER) == 1
    assert verdict.fields.total == 31_900
    assert verdict.doubtful == {"total": ["disagreement"]}
    assert verdict.confidence["total"] == 0.75
    assert verdict.confidence["tax"] == 1.0
    assert verdict.outcome == "review queue"


def test_zero_and_blank_are_no_disagreement_so_no_vote(provider: FakeProvider) -> None:
    zeros = GOOD.model_copy(update={"service_charge": 0, "discount": 0})
    provider.answers = {FLASH_LITE_READER: answer(GOOD), HAIKU_READER: answer(zeros)}

    verdict = check_receipt(IMAGE)

    assert GEMINI_VOTER not in provider.calls
    assert verdict.doubtful == {}
    assert verdict.outcome == "auto-approve"


def test_no_majority_keeps_reader_1s_value_at_zero_confidence(provider: FakeProvider) -> None:
    provider.answers = {
        FLASH_LITE_READER: answer(GOOD),
        HAIKU_READER: answer(GOOD.model_copy(update={"total": 31_000})),
        GEMINI_VOTER: answer(GOOD.model_copy(update={"total": 39_100})),
    }

    verdict = check_receipt(IMAGE)

    assert verdict.fields.total == 31_900
    assert verdict.confidence["total"] == 0.0
    assert verdict.doubtful["total"] == ["disagreement"]


def test_failed_sum_makes_its_fields_doubtful(provider: FakeProvider) -> None:
    # Both readers agree on a tart at 12,000, so the items sum to 28,000 against a printed subtotal of 29,000.
    cheap_tart = GOOD.model_copy(update={"line_items": [TART.model_copy(update={"price": 12_000}), TOAST]})
    provider.answers = {FLASH_LITE_READER: answer(cheap_tart), HAIKU_READER: answer(cheap_tart)}

    verdict = check_receipt(IMAGE)

    assert verdict.doubtful == {"line_items": ["failed sum"], "subtotal": ["failed sum"]}
    assert verdict.confidence["subtotal"] == 0.5
    assert verdict.confidence["total"] == 1.0
    assert verdict.outcome == "review queue"


def test_malformed_amount_is_doubtful(provider: FakeProvider) -> None:
    negative_tax = GOOD.model_copy(update={"tax": -2_900})
    provider.answers = {FLASH_LITE_READER: answer(negative_tax), HAIKU_READER: answer(negative_tax)}

    verdict = check_receipt(IMAGE)

    assert "malformed" in verdict.doubtful["tax"]
    assert verdict.confidence["tax"] == 0.0
    assert verdict.outcome == "review queue"


def test_reader_answer_off_shape_sends_receipt_to_review(provider: FakeProvider) -> None:
    provider.answers = {
        FLASH_LITE_READER: answer(GOOD),
        HAIKU_READER: "Sorry, I can't read this image.",
        GEMINI_VOTER: answer(GOOD),
    }

    verdict = check_receipt(IMAGE)

    assert verdict.readings[HAIKU_READER] is None
    assert verdict.fields == GOOD
    assert set(verdict.confidence.values()) == {0.75}
    assert verdict.outcome == "review queue"


def test_total_that_does_not_add_up_makes_the_summary_doubtful(provider: FakeProvider) -> None:
    # 29,000 subtotal + 2,900 tax is 31,900, but both readers read a total of 39,100.
    wrong_total = GOOD.model_copy(update={"total": 39_100})
    provider.answers = {FLASH_LITE_READER: answer(wrong_total), HAIKU_READER: answer(wrong_total)}

    verdict = check_receipt(IMAGE)

    summary = ["subtotal", "tax", "service_charge", "discount", "total"]
    assert verdict.doubtful == {name: ["failed sum"] for name in summary}
    assert verdict.confidence["line_items"] == 1.0


def test_items_sum_stands_in_for_a_missing_subtotal(provider: FakeProvider) -> None:
    no_subtotal = GOOD.model_copy(update={"subtotal": None})
    provider.answers = {FLASH_LITE_READER: answer(no_subtotal), HAIKU_READER: answer(no_subtotal)}

    assert check_receipt(IMAGE).outcome == "auto-approve"


@pytest.mark.parametrize("total", [0, None])
def test_zero_or_missing_total_is_malformed(provider: FakeProvider, total: int | None) -> None:
    empty = ReceiptFields(line_items=[], subtotal=None, tax=0, service_charge=None, discount=None, total=total)
    provider.answers = {FLASH_LITE_READER: answer(empty), HAIKU_READER: answer(empty)}

    verdict = check_receipt(IMAGE)

    assert verdict.doubtful["total"] == ["malformed"]
    assert verdict.outcome == "review queue"
