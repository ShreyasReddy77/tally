"""The receipt shapes every part shares: the fields a reader reads and a label holds, and a receipt with its image."""

from pydantic import BaseModel


class LineItem(BaseModel):
    name: str
    quantity: int | None
    price: int | None  # whole Rupiah, as printed on the line (usually quantity x unit price)


class ReceiptFields(BaseModel):
    """The scored fields of one receipt, as a reader read them or as the label gives them. Money is whole Rupiah."""

    line_items: list[LineItem]
    subtotal: int | None
    tax: int | None
    service_charge: int | None
    discount: int | None
    total: int | None


class Receipt(BaseModel):
    id: str
    image: bytes  # PNG, as CORD v2 ships it
    label: ReceiptFields
