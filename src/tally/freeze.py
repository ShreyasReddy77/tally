"""The freeze: one hash over everything that can change an answer or a verdict, and the marker that opens the test split.

Hashed: the three models' request bodies (model ids, prompt, answer shape, limits, image quality), the field names, and
the source of the comparison, the validation rules and the receipt check. Even a comment edited there changes the hash.
"""

import hashlib
import inspect
import json
from io import BytesIO

from PIL import Image

from tally import PROJECT_DIR, check, llm, matching, reader, rules
from tally.receipt import FIELD_NAMES, ReceiptFields

FREEZE_MARKER = PROJECT_DIR / "freeze.txt"  # holds the setup hash the test split may be read with


def setup_hash() -> str:
    """The hash of today's setup, the same on Windows and Linux."""
    photo = BytesIO()
    Image.new("RGB", (8, 8), "white").save(photo, "PNG")
    requests = [
        llm.request_body(model, reader.READER_PROMPT, photo.getvalue(), ReceiptFields)
        for model in (*reader.READERS, reader.GEMINI_VOTER)
    ]
    # getsource reads the file as text, so CRLF and LF checkouts hash the same.
    sources = [inspect.getsource(module) for module in (check, rules, matching)]
    return hashlib.sha256(json.dumps([requests, FIELD_NAMES, sources]).encode("utf-8")).hexdigest()


def refuse_unless_frozen() -> None:
    """Raise unless the freeze marker names today's setup: the test split is read once, with the frozen one (T1-T2)."""
    if not FREEZE_MARKER.exists() or FREEZE_MARKER.read_text(encoding="utf-8").strip() != setup_hash():
        raise ValueError(
            f"The test split is sealed until the freeze (CODING_STANDARDS T1-T2): {FREEZE_MARKER.name} must hold the "
            "hash of today's setup."
        )
