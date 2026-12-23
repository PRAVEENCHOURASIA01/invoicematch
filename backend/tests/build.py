from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoicematch.engine.models import (
    Documents,
    Filing,
    Invoice,
    InvoiceLine,
    OrderLine,
    ReceiptLine,
    TaxHeads,
)
from invoicematch.engine.money import ZERO, percent_of, to_paise
from invoicematch.engine.reconcile import reconcile
from invoicematch.rules_file import load_rules

ROOT = Path(__file__).parents[2]
RULES = load_rules(ROOT / "config" / "rules.toml")
SUPPLIER = "27ZZZAA0000A1Z5"
OTHER_SUPPLIER = "29ZZZBB0000B1Z5"
MAHARASHTRA = "27"
JUNE_10 = date(2026, 6, 10)
JUNE_END = date(2026, 6, 30)


def money(value) -> Decimal:
    return Decimal(str(value))


def order_line(number="PO-1", item="A", quantity=100, price=250, rate=18, supplier=SUPPLIER) -> OrderLine:
    row_id = f"order:{supplier}:{number}:{item}:{price}"
    return OrderLine(row_id, number, supplier, item, money(quantity), money(price), money(rate))


def receipt_line(number="PO-1", item="A", quantity=100, receipt=1) -> ReceiptLine:
    return ReceiptLine(f"receipt:{receipt}:{number}:{item}", number, item, money(quantity))


def charge(taxable: Decimal, rate: Decimal, same_state: bool) -> TaxHeads:
    if same_state:
        half = to_paise(percent_of(taxable, rate / 2))
        return TaxHeads(ZERO, half, half)
    return TaxHeads(to_paise(percent_of(taxable, rate)), ZERO, ZERO)


def invoice_line(item="A", quantity=100, price=250, rate=18, same_state=True) -> InvoiceLine:
    taxable = to_paise(money(quantity) * money(price))
    tax = charge(taxable, money(rate), same_state)
    return InvoiceLine("", item, money(quantity), money(price), taxable, money(rate), tax)


def invoice(
    entry="V-1", number="INV/001", lines=None, quoted="PO-1", day=JUNE_10, supplier=SUPPLIER, total=None
) -> Invoice:
    lines = lines or [invoice_line()]
    lines = tuple(replace(line, row_id=f"invoice:{entry}:{place}") for place, line in enumerate(lines))
    calculated = sum((line.taxable + line.tax.total for line in lines), ZERO)
    stated = calculated if total is None else money(total)
    return Invoice(entry, supplier, number, day, quoted, MAHARASHTRA, stated, lines)


def filing_of(document: Invoice, **changes) -> Filing:
    lines = document.lines
    filing = Filing(
        row_id=f"filing:{document.entry_number}",
        supplier_gstin=document.supplier_gstin,
        number=document.number,
        issued_on=document.issued_on,
        taxable=sum((line.taxable for line in lines), ZERO),
        tax=TaxHeads(
            sum((line.tax.igst for line in lines), ZERO),
            sum((line.tax.cgst for line in lines), ZERO),
            sum((line.tax.sgst for line in lines), ZERO),
        ),
    )
    return replace(filing, **changes)


def run(invoices, orders=None, receipts=None, filings=None, covers_until=JUNE_END, rules=RULES):
    documents = Documents(
        order_lines=tuple([order_line()] if orders is None else orders),
        receipt_lines=tuple([receipt_line()] if receipts is None else receipts),
        invoices=tuple(invoices),
        filings=tuple([filing_of(document) for document in invoices] if filings is None else filings),
        gstr2b_covers_until=covers_until,
    )
    return {result.entry_number: result for result in reconcile(documents, rules)}


def run_one(document=None, **inputs):
    document = document or invoice()
    return run([document], **inputs)[document.entry_number]


def types_of(result) -> list[str]:
    return [finding.type.value for finding in result.findings]


def rules_of(result) -> list[str]:
    return [finding.rule for finding in result.findings]
