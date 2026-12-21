"""The receipt check, the one way in for the eval and the API: image in, verdict out.

Hides the two readers, Gemini 3.8 Flash's vote where they disagree, the validation rules and the confidence table.
"""

from pydantic import ValidationError

from tally.reader import DEEPSEEK_READER, FLASH_LITE_READER, GEMINI_VOTER, READERS, read_receipt
from tally.receipt import FIELD_NAMES, DoubtReason, FieldName, Outcome, ReceiptFields, Verdict
from tally.rules import broken_rules
from tally.scoring import mismatches

THRESHOLD = 1.0  # shortcut: fixed for the pilot, pick it by the written rule after the full dev run (#4)
# (the readers agreed, the sums pass) -> confidence. No majority or malformed is 0. Plan: learn/plans/slice-02.md.
CONFIDENCE = {(True, True): 1.0, (False, True): 0.75, (True, False): 0.5, (False, False): 0.25}


def check_receipt(image: bytes) -> Verdict:
    """Read the receipt with both readers, vote where they disagree, run the rules and decide the outcome."""
    readings = {model: _read(model, image) for model in READERS}
    disagreeing = _disagreeing(readings[FLASH_LITE_READER], readings[DEEPSEEK_READER])
    if disagreeing:
        readings[GEMINI_VOTER] = _read(GEMINI_VOTER, image)

    usable = [reading for reading in readings.values() if reading is not None]
    values: dict[FieldName, object] = {}
    no_majority: set[FieldName] = set()
    for name in FIELD_NAMES:
        majority = _majority(name, usable)
        if majority is None:
            no_majority.add(name)
            # No two readings agree: keep the first usable one; none at all leaves the field empty.
            majority = usable[0] if usable else None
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


def _majority(name: FieldName, readings: list[ReceiptFields]) -> ReceiptFields | None:
    """The first reading another one agrees with on this field: reader 1 where both readers agree, else the vote's."""
    for reading in readings:
        if any(_agree_on(name, reading, other) for other in readings if other is not reading):
            return reading
    return None


def _agree_on(name: FieldName, first: ReceiptFields, second: ReceiptFields) -> bool:
    return all(mismatch.field != name for mismatch in mismatches(first, second))


def _confidence(disagreed: bool, no_majority: bool, reasons: list[DoubtReason]) -> float:
    if no_majority or "malformed" in reasons:
        return 0.0
    return CONFIDENCE[(not disagreed, "failed sum" not in reasons)]
