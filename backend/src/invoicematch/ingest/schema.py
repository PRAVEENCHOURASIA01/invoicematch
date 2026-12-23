from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    kind: str
    label: str
    required: bool = True


KINDS = ("purchase_order", "goods_receipt", "invoice", "gstr2b")

SCHEMA: dict[str, dict[str, Field]] = {
    "purchase_order": {
        "po_number": Field("text", "Purchase order number"),
        "po_date": Field("date", "Order date", required=False),
        "supplier_gstin": Field("gstin", "Supplier GSTIN"),
        "supplier_name": Field("text", "Supplier name", required=False),
        "line_number": Field("text", "Line number", required=False),
        "item_code": Field("text", "Item code"),
        "description": Field("text", "Item description", required=False),
        "hsn": Field("text", "HSN code", required=False),
        "quantity": Field("quantity", "Quantity ordered"),
        "unit_price": Field("price", "Agreed unit price"),
        "gst_rate": Field("rate", "GST rate"),
    },
    "goods_receipt": {
        "grn_number": Field("text", "Goods receipt number"),
        "received_on": Field("date", "Date received", required=False),
        "po_number": Field("text", "Purchase order number"),
        "supplier_name": Field("text", "Supplier name", required=False),
        "item_code": Field("text", "Item code"),
        "description": Field("text", "Item description", required=False),
        "quantity": Field("quantity", "Quantity received"),
    },
    "invoice": {
        "entry_number": Field("text", "Booking entry number"),
        "supplier_gstin": Field("gstin", "Supplier GSTIN"),
        "supplier_name": Field("text", "Supplier name", required=False),
        "invoice_number": Field("text", "Supplier invoice number"),
        "invoice_date": Field("date", "Invoice date"),
        "po_number": Field("optional_text", "Purchase order number"),
        "place_of_supply": Field("state", "Place of supply"),
        "item_code": Field("text", "Item code"),
        "description": Field("text", "Item description", required=False),
        "hsn": Field("text", "HSN code", required=False),
        "quantity": Field("quantity", "Quantity invoiced"),
        "unit_price": Field("price", "Invoiced unit price"),
        "taxable_value": Field("money", "Taxable value"),
        "gst_rate": Field("rate", "GST rate"),
        "igst": Field("money", "IGST"),
        "cgst": Field("money", "CGST"),
        "sgst": Field("money", "SGST"),
        "cess": Field("money", "Cess", required=False),
        "invoice_total": Field("money", "Invoice total"),
    },
    "gstr2b": {
        "return_period": Field("period", "Return period"),
        "supplier_gstin": Field("gstin", "Supplier GSTIN"),
        "supplier_name": Field("text", "Supplier name", required=False),
        "document_type": Field("text", "Document type", required=False),
        "invoice_number": Field("text", "Invoice number"),
        "invoice_date": Field("date", "Invoice date"),
        "place_of_supply": Field("state", "Place of supply", required=False),
        "reverse_charge": Field("flag", "Reverse charge"),
        "taxable_value": Field("money", "Taxable value"),
        "igst": Field("money", "IGST"),
        "cgst": Field("money", "CGST"),
        "sgst": Field("money", "SGST"),
        "cess": Field("money", "Cess", required=False),
        "invoice_total": Field("money", "Invoice total", required=False),
        "filed_on": Field("date", "Filing date", required=False),
        "itc_available": Field("flag", "Credit available"),
        "itc_reason": Field("optional_text", "Reason for no credit", required=False),
    },
}
