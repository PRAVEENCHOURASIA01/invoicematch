from calendar import monthrange
from collections import defaultdict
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

from evaluation.files import Row


def order_line(row: Row) -> OrderLine:
    return OrderLine(
        row_id=row["row_id"],
        order_number=row["po_number"],
        supplier_gstin=row["supplier_gstin"],
        item_code=row["item_code"],
        quantity=row["quantity"],
        unit_price=row["unit_price"],
        rate=row["gst_rate"],
    )


def receipt_line(row: Row) -> ReceiptLine:
    return ReceiptLine(row["row_id"], row["po_number"], row["item_code"], row["quantity"])


def invoice_line(row: Row) -> InvoiceLine:
    return InvoiceLine(
        row_id=row["row_id"],
        item_code=row["item_code"],
        quantity=row["quantity"],
        unit_price=row["unit_price"],
        taxable=row["taxable_value"],
        rate=row["gst_rate"],
        tax=TaxHeads(row["igst"], row["cgst"], row["sgst"]),
    )


def invoice(rows: list[Row]) -> Invoice:
    first = rows[0]
    return Invoice(
        entry_number=first["entry_number"],
        supplier_gstin=first["supplier_gstin"],
        number=first["invoice_number"],
        issued_on=first["invoice_date"],
        quoted_order=first["po_number"],
        place_of_supply=first["place_of_supply"],
        total=first["invoice_total"],
        lines=tuple(invoice_line(row) for row in rows),
    )


def filing(row: Row) -> Filing:
    return Filing(
        row_id=row["row_id"],
        supplier_gstin=row["supplier_gstin"],
        number=row["invoice_number"],
        issued_on=row["invoice_date"],
        taxable=row["taxable_value"],
        tax=TaxHeads(row["igst"], row["cgst"], row["sgst"], row["cess"]),
        credit_available=row["itc_available"],
        credit_reason=row["itc_reason"],
        reverse_charge=row["reverse_charge"],
    )


def month_end(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def to_documents(files: dict[str, list[Row]]) -> Documents:
    by_entry = defaultdict(list)
    for row in files["invoice"]:
        by_entry[row["entry_number"]].append(row)
    return Documents(
        order_lines=tuple(map(order_line, files["purchase_order"])),
        receipt_lines=tuple(map(receipt_line, files["goods_receipt"])),
        invoices=tuple(map(invoice, by_entry.values())),
        filings=tuple(map(filing, files["gstr2b"])),
        gstr2b_covers_until=max(month_end(row["return_period"]) for row in files["gstr2b"]),
    )
