from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from invoicematch.engine.models import (
    Documents,
    Filing,
    Invoice,
    InvoiceLine,
    OrderLine,
    ReceiptLine,
    TaxHeads,
)
from invoicematch.engine.money import ZERO
from invoicematch.ingest.validate import Record

Rows = list[tuple[str, Record]]


def tax_heads(record: Record) -> TaxHeads:
    return TaxHeads(record["igst"], record["cgst"], record["sgst"], record.get("cess", ZERO))


def order_line(row_id: str, record: Record) -> OrderLine:
    return OrderLine(
        row_id=row_id,
        order_number=record["po_number"],
        supplier_gstin=record["supplier_gstin"],
        item_code=record["item_code"],
        quantity=record["quantity"],
        unit_price=record["unit_price"],
        rate=record["gst_rate"],
    )


def receipt_line(row_id: str, record: Record) -> ReceiptLine:
    return ReceiptLine(row_id, record["po_number"], record["item_code"], record["quantity"])


def invoice_line(row_id: str, record: Record) -> InvoiceLine:
    return InvoiceLine(
        row_id=row_id,
        item_code=record["item_code"],
        quantity=record["quantity"],
        unit_price=record["unit_price"],
        taxable=record["taxable_value"],
        rate=record["gst_rate"],
        tax=tax_heads(record),
    )


def invoice(lines: Rows, rejected: bool) -> Invoice:
    first = lines[0][1]
    return Invoice(
        entry_number=first["entry_number"],
        supplier_gstin=first["supplier_gstin"],
        number=first["invoice_number"],
        issued_on=first["invoice_date"],
        quoted_order=first["po_number"],
        place_of_supply=first["place_of_supply"],
        total=first["invoice_total"],
        lines=tuple(invoice_line(row_id, record) for row_id, record in lines),
        rejected=rejected,
    )


def filing(row_id: str, record: Record) -> Filing:
    return Filing(
        row_id=row_id,
        supplier_gstin=record["supplier_gstin"],
        number=record["invoice_number"],
        issued_on=record["invoice_date"],
        taxable=record["taxable_value"],
        tax=tax_heads(record),
        credit_available=record["itc_available"],
        credit_reason=record.get("itc_reason", ""),
        reverse_charge=record["reverse_charge"],
    )


def month_end(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def to_documents(rows: dict[str, Rows], rejected: Iterable[str] = ()) -> Documents:
    by_entry = defaultdict(list)
    for row_id, record in rows["invoice"]:
        by_entry[record["entry_number"]].append((row_id, record))
    refused = set(rejected)
    return Documents(
        order_lines=tuple(order_line(*row) for row in rows["purchase_order"]),
        receipt_lines=tuple(receipt_line(*row) for row in rows["goods_receipt"]),
        invoices=tuple(invoice(lines, entry in refused) for entry, lines in by_entry.items()),
        filings=tuple(filing(*row) for row in rows["gstr2b"]),
        gstr2b_covers_until=max(
            (month_end(record["return_period"]) for _, record in rows["gstr2b"]), default=None
        ),
    )
