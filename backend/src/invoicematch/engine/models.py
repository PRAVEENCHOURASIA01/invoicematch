from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum

Fact = str | int | date | Decimal | tuple[str, ...]


class Outcome(StrEnum):
    CLEARED = "cleared"
    NEEDS_REVIEW = "needs_review"
    WAITING = "waiting_for_gstr2b"


class ExceptionType(StrEnum):
    PRICE = "price_mismatch"
    QUANTITY = "quantity_mismatch"
    TAX = "tax_mismatch"
    DUPLICATE = "duplicate_invoice"
    MISSING_ORDER = "missing_purchase_order"
    MISSING_RECEIPT = "missing_goods_receipt"
    MISSING_GSTR2B = "missing_from_gstr2b"
    AMBIGUOUS = "ambiguous_match"


class MatchLevel(StrEnum):
    EXACT = "exact"
    NORMALISED = "normalised"
    SHORTENED = "shortened"
    INFERRED = "inferred"
    NONE = "none"


@dataclass(frozen=True)
class Rules:
    allowed_rates: frozenset[Decimal]
    tax_per_head: Decimal
    price_percent: Decimal
    price_total_per_invoice: Decimal
    quantity: Decimal
    invoice_total: Decimal
    accept_shortened_number: bool
    accept_match_without_number: bool


@dataclass(frozen=True)
class TaxHeads:
    igst: Decimal
    cgst: Decimal
    sgst: Decimal
    cess: Decimal = Decimal(0)

    @property
    def total(self) -> Decimal:
        return self.igst + self.cgst + self.sgst + self.cess


@dataclass(frozen=True)
class OrderLine:
    row_id: str
    order_number: str
    supplier_gstin: str
    item_code: str
    quantity: Decimal
    unit_price: Decimal
    rate: Decimal


@dataclass(frozen=True)
class ReceiptLine:
    row_id: str
    order_number: str
    item_code: str
    quantity: Decimal


@dataclass(frozen=True)
class InvoiceLine:
    row_id: str
    item_code: str
    quantity: Decimal
    unit_price: Decimal
    taxable: Decimal
    rate: Decimal
    tax: TaxHeads


@dataclass(frozen=True)
class Invoice:
    entry_number: str
    supplier_gstin: str
    number: str
    issued_on: date
    quoted_order: str
    place_of_supply: str
    total: Decimal
    lines: tuple[InvoiceLine, ...]
    rejected: bool = False


@dataclass(frozen=True)
class Filing:
    row_id: str
    supplier_gstin: str
    number: str
    issued_on: date
    taxable: Decimal
    tax: TaxHeads
    credit_available: bool = True
    credit_reason: str = ""
    reverse_charge: bool = False


@dataclass(frozen=True)
class Documents:
    order_lines: tuple[OrderLine, ...]
    receipt_lines: tuple[ReceiptLine, ...]
    invoices: tuple[Invoice, ...]
    filings: tuple[Filing, ...]
    gstr2b_covers_until: date | None


@dataclass(frozen=True)
class Finding:
    type: ExceptionType
    rule: str
    facts: Mapping[str, Fact]
    overpayment: Decimal = Decimal(0)
    credit: Decimal = Decimal(0)
    row_ids: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class Result:
    entry_number: str
    outcome: Outcome
    order_level: MatchLevel
    order_number: str | None
    filing_level: MatchLevel
    filed_number: str | None
    findings: tuple[Finding, ...]
    overpayment_at_risk: Decimal
    credit_at_risk: Decimal
    row_ids: tuple[str, ...]
