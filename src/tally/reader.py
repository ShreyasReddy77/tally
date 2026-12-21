"""A reader: one model reading a receipt image into ReceiptFields through the gateway, with the reader prompt."""

from tally import llm
from tally.receipt import ReceiptFields

FLASH_LITE_READER = "gemini-3.5-flash-lite"
DEEPSEEK_READER = "deepseek-ai/deepseek-v4.1-flash-1017"  # a different model family, so its mistakes differ
READERS = (FLASH_LITE_READER, DEEPSEEK_READER)  # reader 1 first: its value is kept where the two agree
# The most accurate of the three, but free for only 20 requests a day (T7), so it reads only to vote where the
# readers disagree, with the same prompt.
GEMINI_VOTER = "gemini-3.8-flash"

READER_PROMPT = """\
This is a photo of a shop or restaurant receipt from Indonesia. Read it into the given JSON shape.

Amounts are Rupiah. Give each one as a whole number with no separators: "16,500", "16.500" and "Rp 16.500" are \
all 16500. Round cents to the nearest Rupiah: "8000.00" is 8000 and "5272.73" is 5273. A discount line \
among the items keeps its minus sign. Use null for any amount that is not printed.

- line_items: every item bought, in printed order. name exactly as printed; quantity as printed (null if no \
quantity is printed); price is the amount printed on that item's line. Add-ons printed under an item (toppings, \
sizes, notes) are not items of their own.
- subtotal, tax, service_charge, discount: as printed. discount is a positive number.
- total: the amount the customer has to pay, not the cash handed over and not the change.
"""


def read_receipt(model: str, image: bytes) -> ReceiptFields:
    return llm.ask(model, READER_PROMPT, image, ReceiptFields)
