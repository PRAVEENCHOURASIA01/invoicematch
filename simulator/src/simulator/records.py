from dataclasses import dataclass
from datetime import date
from decimal import Decimal

CLEARED = "cleared"
NEEDS_REVIEW = "needs_review"
WAITING = "waiting_for_gstr2b"

PRICE = "price_mismatch"
QUANTITY = "quantity_mismatch"
TAX = "tax_mismatch"
DUPLICATE = "duplicate_invoice"
MISSING_ORDER = "missing_purchase_order"
MISSING_RECEIPT = "missing_goods_receipt"
MISSING_GSTR2B = "missing_from_gstr2b"
AMBIGUOUS = "ambiguous_match"

EXCEPTION_TYPES = (
    PRICE,
    QUANTITY,
    TAX,
    DUPLICATE,
    MISSING_ORDER,
    MISSING_RECEIPT,
    MISSING_GSTR2B,
    AMBIGUOUS,
)


@dataclass(frozen=True)
class Supplier:
    gstin: str
    name: str
    state: str
    series: str
    pattern: str


@dataclass(frozen=True)
class Item:
    code: str
    description: str
    hsn: str
    unit: str
    rate: Decimal
    low: Decimal
    high: Decimal
    quantity: int


@dataclass(frozen=True)
class OrderLine:
    item: Item
    quantity: Decimal
    unit_price: Decimal


@dataclass(frozen=True)
class Order:
    number: str
    placed_on: date
    supplier: Supplier
    lines: tuple[OrderLine, ...]


@dataclass(frozen=True)
class ReceiptLine:
    item: Item
    quantity: Decimal


@dataclass(frozen=True)
class Receipt:
    number: str
    received_on: date
    order: Order
    lines: tuple[ReceiptLine, ...]


@dataclass(frozen=True)
class InvoiceLine:
    item: Item
    quantity: Decimal
    unit_price: Decimal
    rate: Decimal
    taxable: Decimal
    igst: Decimal
    cgst: Decimal
    sgst: Decimal


@dataclass(frozen=True)
class Invoice:
    supplier: Supplier
    number: str
    issued_on: date
    booked_on: date
    quoted_order: str
    place_of_supply: str
    lines: tuple[InvoiceLine, ...]
    total: Decimal
    official_number: str
    entry_number: str = ""


@dataclass(frozen=True)
class Filing:
    supplier: Supplier
    number: str
    issued_on: date
    filed_on: date
    place_of_supply: str
    taxable: Decimal
    igst: Decimal
    cgst: Decimal
    sgst: Decimal
    cess: Decimal
    total: Decimal
    credit_available: bool = True
    credit_reason: str = ""


@dataclass(frozen=True)
class Answer:
    outcome: str
    exceptions: tuple[str, ...]
    order_number: str | None
    overpayment: Decimal
    credit_at_risk: Decimal


@dataclass(frozen=True)
class Booking:
    invoice: Invoice
    answer: Answer


@dataclass(frozen=True)
class Case:
    orders: tuple[Order, ...] = ()
    receipts: tuple[Receipt, ...] = ()
    bookings: tuple[Booking, ...] = ()
    filings: tuple[Filing, ...] = ()


@dataclass(frozen=True)
class AnsweredInvoice:
    story: str
    invoice: Invoice
    answer: Answer
    filed_number: str | None


@dataclass(frozen=True)
class Dataset:
    seed: int
    period_start: date
    orders: tuple[Order, ...]
    receipts: tuple[Receipt, ...]
    invoices: tuple[AnsweredInvoice, ...]
    filings: tuple[Filing, ...]
