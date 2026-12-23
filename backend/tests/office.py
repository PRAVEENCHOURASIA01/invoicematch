import csv
import io

from invoicematch.ingest.schema import SCHEMA

SUPPLIER = "27ZZZAA0000A1Z5"
DATA = {
    "purchase_order": {
        "po_number": "PO-1",
        "supplier_gstin": SUPPLIER,
        "item_code": "A",
        "quantity": "100",
        "unit_price": "250",
        "gst_rate": "18",
    },
    "goods_receipt": {"grn_number": "GRN-1", "po_number": "PO-1", "item_code": "A", "quantity": "100"},
    "invoice": {
        "entry_number": "V-1",
        "supplier_gstin": SUPPLIER,
        "supplier_name": "Demo Supplier",
        "invoice_number": "INV/001",
        "invoice_date": "10/06/2026",
        "po_number": "PO-1",
        "place_of_supply": "27",
        "item_code": "A",
        "quantity": "100",
        "unit_price": "250",
        "taxable_value": "25000.00",
        "gst_rate": "18",
        "igst": "0",
        "cgst": "2250.00",
        "sgst": "2250.00",
        "invoice_total": "29500.00",
    },
    "gstr2b": {
        "return_period": "06/2026",
        "supplier_gstin": SUPPLIER,
        "invoice_number": "INV/001",
        "invoice_date": "10/06/2026",
        "taxable_value": "25000.00",
        "igst": "0",
        "cgst": "2250.00",
        "sgst": "2250.00",
        "reverse_charge": "N",
        "itc_available": "Y",
    },
}
OVERPRICED = {
    "unit_price": "260",
    "taxable_value": "26000.00",
    "cgst": "2340.00",
    "sgst": "2340.00",
    "invoice_total": "30680.00",
}


def row(kind: str, **changes) -> dict[str, str]:
    return DATA[kind] | changes


def to_csv(rows: list[dict[str, str]]) -> bytes:
    output = io.StringIO()
    writer = csv.DictWriter(output, list(dict.fromkeys(name for found in rows for name in found)))
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode()


def send(client, kind: str, content: bytes, name: str | None = None, source: str = "Demo ERP"):
    files = {"file": (name or f"{kind}.csv", content)}
    return client.post("/api/uploads", files=files, data={"kind": kind, "source_name": source})


def mapping_for(kind: str, headers: list[str], **changes) -> dict:
    fields = {header: header if header in SCHEMA[kind] else None for header in headers}
    return {"fields": fields, "date_format": "DD/MM/YYYY", "number_format": "plain"} | changes


def load(client, kind: str, *rows: dict[str, str]) -> dict:
    sent = send(client, kind, to_csv(list(rows or [row(kind)])))
    assert sent.status_code == 201, sent.text
    upload = sent.json()
    path = f"/api/uploads/{upload['id']}/mapping"
    mapped = client.put(path, json=mapping_for(kind, upload["headers"]))
    assert mapped.status_code == 200, mapped.text
    return mapped.json()


def load_all(client, **rows) -> dict[str, dict]:
    return {kind: load(client, kind, *rows.get(kind, ())) for kind in DATA}


def check(client) -> dict[str, dict]:
    response = client.post("/api/runs")
    assert response.status_code == 201, response.text
    return {result["entry_number"]: result for result in client.get("/api/results?limit=200").json()}
