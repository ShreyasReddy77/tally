"""The receipt check, the one way in for the eval and the API: image in, verdict out.

Hides the two readers, Flash-Lite's vote where they disagree, the validation rules and the confidence table.
"""

from pydantic import ValidationError

from tally.reader import FLASH_LITE, GEMINI_READER, NEMOTRON_READER, READERS, read_receipt
from tally.receipt import FIELD_NAMES, DoubtReason, FieldName, Outcome, ReceiptFields, Verdict
from tally.rules import broken_rules
from tally.scoring import mismatches

THRESHOLD = 1.0  # until the full dev run picks it by the written rule (#4)
# (the readers agreed, the sums pass) -> confidence. No majority or malformed is 0. Plan: learn/plans/slice-02.md.
CONFIDENCE = {(True, True): 1.0, (False, True): 0.75, (True, False): 0.5, (False, False): 0.25}


def check_receipt(image: bytes) -> Verdict:
    """Read the receipt with both readers, vote where they disagree, run the rules and decide the outcome."""
    readings = {model: _read(model, image) for model in READERS}
    disagreeing = _disagreeing(readings[GEMINI_READER], readings[NEMOTRON_READER])
    if disagreeing:
        readings[FLASH_LITE] = _read(FLASH_LITE, image)

    answers = [reading for reading in readings.values() if reading is not None]
    values: dict[FieldName, object] = {}
    no_majority: set[FieldName] = set()
    for name in FIELD_NAMES:
        # The first answer another one agrees with: reader 1 where both readers agree, else the vote's majority.
        majority = next((a for a in answers if any(_same(name, a, b) for b in answers if b is not a)), None)
        if majority is None:
            no_majority.add(name)
            # No two answers agree: keep the first reader that answered; no answer at all leaves the field empty.
            majority = answers[0] if answers else None
        values[name] = getattr(majority, name) if majority else ([] if name == "line_items" else None)
    fields = ReceiptFields.model_validate(values)

    doubtful = broken_rules(fields)
    for name in disagreeing:
        doubtful[name] = ["disagreement", *doubtful.get(name, [])]
    confidence = {
        name: _confidence(name in disagreeing, name in no_majority, doubtful.get(name, [])) for name in FIELD_NAMES
    }
    outcome: Outcome = "auto-approve" if min(confidence.values()) >= THRESHOLD else "review queue"
    return Verdict(readings=readings, fields=fields, confidence=confidence, doubtful=doubtful, outcome=outcome)


def _read(model: str, image: bytes) -> ReceiptFields | None:
    try:
        return read_receipt(model, image)
    except ValidationError:
        return None  # an off-shape answer is a reading that failed, so its receipt goes to review, not a crash


def _disagreeing(first: ReceiptFields | None, second: ReceiptFields | None) -> set[FieldName]:
    if first is None or second is None:
        return set(FIELD_NAMES)
    return {mismatch.field for mismatch in mismatches(first, second)}


def _same(name: FieldName, first: ReceiptFields, second: ReceiptFields) -> bool:
    return all(mismatch.field != name for mismatch in mismatches(first, second))


def _confidence(disagreed: bool, no_majority: bool, reasons: list[DoubtReason]) -> float:
    if no_majority or "malformed" in reasons:
        return 0.0
    return CONFIDENCE[(not disagreed, "failed sum" not in reasons)]
