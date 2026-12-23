import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from invoicematch.engine.models import Rules
from invoicematch.engine.money import ZERO, percent_of
from invoicematch.engine.numbers import normalise
from invoicematch.ingest.files import Sheet, SheetRow
from invoicematch.ingest.mapping import Mapping
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.values import BadValue, ValueReader

Record = dict[str, object]
GST_INVOICE_NUMBER = re.compile(r"[A-Za-z0-9/-]{1,16}")
INVOICE_TYPES = ("invoice", "tax invoice", "inv")
SAME_ON_EVERY_LINE = (
    "supplier_gstin",
    "invoice_number",
    "invoice_date",
    "po_number",
    "place_of_supply",
    "invoice_total",
)


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    field: str | None = None
    blocks: bool = True


@dataclass
class CheckedRow:
    number: int
    record: Record
    issues: list[Issue] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not any(issue.blocks for issue in self.issues)


def document_key(kind: str, record: Record) -> tuple:
    if kind == "purchase_order":
        return record["po_number"], record["supplier_gstin"]
    if kind == "goods_receipt":
        return (record["grn_number"],)
    if kind == "invoice":
        return (record["entry_number"],)
    return record["supplier_gstin"], normalise(record["invoice_number"]), record["invoice_date"]


def check_sheet(
    kind: str,
    sheet: Sheet,
    mapping: Mapping,
    states: dict[str, str],
    rules: Rules,
    already_loaded: Iterable[tuple] = (),
) -> list[CheckedRow]:
    reader = ValueReader(mapping.date_format, mapping.number_format, states)
    rows = [check_row(kind, sheet.headers, row, mapping, reader) for row in sheet.rows]
    refuse_already_loaded(kind, rows, set(already_loaded))
    if kind == "goods_receipt":
        set_aside_uncertain_receipts(rows)
    if kind == "invoice":
        check_invoices(rows, rules)
    return rows


def check_row(
    kind: str, headers: tuple[str, ...], row: SheetRow, mapping: Mapping, reader: ValueReader
) -> CheckedRow:
    checked = CheckedRow(row.number, {})
    for header, cell in zip(headers, row.cells, strict=True):
        name = mapping.fields.get(header)
        if not name:
            continue
        wanted = SCHEMA[kind][name]
        if not wanted.required and not cell.text:
            continue
        try:
            checked.record[name] = reader.read(cell, wanted.kind)
        except BadValue as error:
            checked.issues.append(bad_value(name, wanted.label, cell.text, error))
    checked.issues += check_quantity(kind, checked.record)
    checked.issues += check_document_type(checked.record)
    if "invoice_number" in checked.record:
        checked.issues += check_invoice_number(checked.record["invoice_number"])
    return checked


def bad_value(name: str, label: str, text: str, error: BadValue) -> Issue:
    code = "BAD_VALUE" if text else "MISSING_VALUE"
    shown = f" ({text[:40]})" if text else ""
    return Issue(code, f"{label}{shown} {error}.", name)


def check_quantity(kind: str, record: Record) -> list[Issue]:
    if kind == "goods_receipt" or record.get("quantity", 1) > 0:
        return []
    return [Issue("QUANTITY_NOT_POSITIVE", "The quantity must be more than zero.", "quantity")]


def check_document_type(record: Record) -> list[Issue]:
    if record.get("document_type", "invoice").lower() in INVOICE_TYPES:
        return []
    message = "Only invoices are matched in this version, not credit or debit notes."
    return [Issue("NOT_AN_INVOICE", message, "document_type")]


def check_invoice_number(number: str) -> list[Issue]:
    if not normalise(number):
        return [Issue("BAD_VALUE", "The invoice number has no letters or digits.", "invoice_number")]
    if GST_INVOICE_NUMBER.fullmatch(number):
        return []
    message = "A GST invoice number has at most 16 letters, digits, dashes and slashes."
    return [Issue("UNUSUAL_INVOICE_NUMBER", message, "invoice_number", blocks=False)]


def set_aside_uncertain_receipts(rows: list[CheckedRow]) -> None:
    def item(row: CheckedRow) -> tuple:
        return row.record.get("po_number"), row.record.get("item_code")

    uncertain = {item(row) for row in rows if not row.usable and not was_already_loaded(row)}
    message = "Another receipt row for this order and item has a problem, so the quantity is uncertain."
    for row in rows:
        if row.usable and item(row) in uncertain:
            row.issues.append(Issue("RECEIPTS_UNCERTAIN", message, "quantity"))


def was_already_loaded(row: CheckedRow) -> bool:
    return any(issue.code == "ALREADY_LOADED" for issue in row.issues)


def refuse_already_loaded(kind: str, rows: list[CheckedRow], loaded: set[tuple]) -> None:
    for row in rows:
        if row.usable and document_key(kind, row.record) in loaded:
            row.issues.append(Issue("ALREADY_LOADED", "This document was already loaded from another file."))


def check_invoices(rows: list[CheckedRow], rules: Rules) -> None:
    by_entry = defaultdict(list)
    for row in rows:
        by_entry[row.record.get("entry_number")].append(row)
    for entry_number, lines in by_entry.items():
        if entry_number is None:
            continue
        check_invoice_lines_agree(lines)
        if not all(line.usable for line in lines):
            set_aside_whole_invoice(lines)
            continue
        for line in lines:
            line.issues += check_line_sums(line.record, rules)
        check_invoice_total(lines, rules)


def check_invoice_lines_agree(lines: list[CheckedRow]) -> None:
    for name in SAME_ON_EVERY_LINE:
        if len({line.record[name] for line in lines if name in line.record}) > 1:
            label = SCHEMA["invoice"][name].label
            message = f"{label} is not the same on every line of this invoice."
            for line in lines:
                line.issues.append(Issue("LINES_DISAGREE", message, name))


def set_aside_whole_invoice(lines: list[CheckedRow]) -> None:
    message = "Another line of this invoice has a problem, so the whole invoice is set aside."
    for line in lines:
        if line.usable:
            line.issues.append(Issue("OTHER_LINE_HAS_A_PROBLEM", message))


def tax_on(record: Record) -> Decimal:
    return record["igst"] + record["cgst"] + record["sgst"] + record.get("cess", ZERO)


def check_line_sums(record: Record, rules: Rules) -> list[Issue]:
    issues = []
    value = record["quantity"] * record["unit_price"]
    if abs(value - record["taxable_value"]) > rules.invoice_total:
        message = "Quantity times price does not give the taxable value."
        issues.append(Issue("LINE_VALUE_DIFFERS", message, "taxable_value", blocks=False))
    tax = percent_of(record["taxable_value"], record["gst_rate"])
    if abs(tax - tax_on(record) + record.get("cess", ZERO)) > rules.tax_per_head:
        message = "The tax does not match the taxable value and rate."
        issues.append(Issue("TAX_DIFFERS", message, "gst_rate", blocks=False))
    return issues


def check_invoice_total(lines: list[CheckedRow], rules: Rules) -> None:
    calculated = sum((line.record["taxable_value"] + tax_on(line.record) for line in lines), ZERO)
    if abs(calculated - lines[0].record["invoice_total"]) > rules.invoice_total:
        message = "The lines do not add up to the invoice total."
        lines[0].issues.append(Issue("TOTAL_DIFFERS", message, "invoice_total", blocks=False))
