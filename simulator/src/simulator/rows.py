from datetime import date
from decimal import Decimal

from simulator.money import to_paise
from simulator.records import Dataset

Value = str | int | bool | date | Decimal
Row = dict[str, Value]

SCHEMA: dict[str, dict[str, str]] = {
    "purchase_order": {
        "po_number": "text",
        "po_date": "date",
        "supplier_gstin": "text",
        "supplier_name": "text",
        "line_number": "integer",
        "item_code": "text",
        "description": "text",
        "hsn": "text",
        "quantity": "quantity",
        "unit_price": "money",
        "gst_rate": "rate",
    },
    "goods_receipt": {
        "grn_number": "text",
        "received_on": "date",
        "po_number": "text",
        "supplier_name": "text",
        "item_code": "text",
        "description": "text",
        "quantity": "quantity",
    },
    "invoice": {
        "entry_number": "text",
        "supplier_gstin": "text",
        "supplier_name": "text",
        "invoice_number": "text",
        "invoice_date": "date",
        "po_number": "text",
        "place_of_supply": "state",
        "item_code": "text",
        "description": "text",
        "hsn": "text",
        "quantity": "quantity",
        "unit_price": "money",
        "taxable_value": "money",
        "gst_rate": "rate",
        "igst": "money",
        "cgst": "money",
        "sgst": "money",
        "invoice_total": "money",
    },
    "gstr2b": {
        "return_period": "period",
        "supplier_gstin": "text",
        "supplier_name": "text",
        "document_type": "text",
        "invoice_number": "text",
        "invoice_date": "date",
        "place_of_supply": "state",
        "reverse_charge": "flag",
        "taxable_value": "money",
        "igst": "money",
        "cgst": "money",
        "sgst": "money",
        "cess": "money",
        "invoice_total": "money",
        "filed_on": "date",
        "itc_available": "flag",
        "itc_reason": "text",
    },
}

UNMAPPED: dict[str, str] = {
    "unit": "text",
    "line_value": "money",
    "booked_on": "date",
}


def purchase_order_rows(dataset: Dataset) -> list[Row]:
    return [
        {
            "po_number": order.number,
            "po_date": order.placed_on,
            "supplier_gstin": order.supplier.gstin,
            "supplier_name": order.supplier.name,
            "line_number": position,
            "item_code": line.item.code,
            "description": line.item.description,
            "hsn": line.item.hsn,
            "quantity": line.quantity,
            "unit_price": line.unit_price,
            "gst_rate": line.item.rate,
            "unit": line.item.unit,
            "line_value": to_paise(line.quantity * line.unit_price),
        }
        for order in dataset.orders
        for position, line in enumerate(order.lines, start=1)
    ]


def goods_receipt_rows(dataset: Dataset) -> list[Row]:
    return [
        {
            "grn_number": receipt.number,
            "received_on": receipt.received_on,
            "po_number": receipt.order.number,
            "supplier_name": receipt.order.supplier.name,
            "item_code": line.item.code,
            "description": line.item.description,
            "quantity": line.quantity,
            "unit": line.item.unit,
        }
        for receipt in dataset.receipts
        for line in receipt.lines
    ]


def invoice_rows(dataset: Dataset) -> list[Row]:
    return [
        {
            "entry_number": invoice.entry_number,
            "supplier_gstin": invoice.supplier.gstin,
            "supplier_name": invoice.supplier.name,
            "invoice_number": invoice.number,
            "invoice_date": invoice.issued_on,
            "po_number": invoice.quoted_order,
            "place_of_supply": invoice.place_of_supply,
            "item_code": line.item.code,
            "description": line.item.description,
            "hsn": line.item.hsn,
            "quantity": line.quantity,
            "unit_price": line.unit_price,
            "taxable_value": line.taxable,
            "gst_rate": line.rate,
            "igst": line.igst,
            "cgst": line.cgst,
            "sgst": line.sgst,
            "invoice_total": invoice.total,
            "unit": line.item.unit,
            "booked_on": invoice.booked_on,
        }
        for invoice in (entry.invoice for entry in dataset.invoices)
        for line in invoice.lines
    ]


def gstr2b_rows(dataset: Dataset) -> list[Row]:
    return [
        {
            "return_period": dataset.period_start,
            "supplier_gstin": filing.supplier.gstin,
            "supplier_name": filing.supplier.name,
            "document_type": "Invoice",
            "invoice_number": filing.number,
            "invoice_date": filing.issued_on,
            "place_of_supply": filing.place_of_supply,
            "reverse_charge": False,
            "taxable_value": filing.taxable,
            "igst": filing.igst,
            "cgst": filing.cgst,
            "sgst": filing.sgst,
            "cess": filing.cess,
            "invoice_total": filing.total,
            "filed_on": filing.filed_on,
            "itc_available": filing.credit_available,
            "itc_reason": filing.credit_reason,
        }
        for filing in dataset.filings
    ]


ROW_BUILDERS = {
    "purchase_order": purchase_order_rows,
    "goods_receipt": goods_receipt_rows,
    "invoice": invoice_rows,
    "gstr2b": gstr2b_rows,
}


def value_type(kind: str, source: str) -> str:
    return SCHEMA[kind].get(source) or UNMAPPED[source]
