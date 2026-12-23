from collections.abc import Sequence
from datetime import UTC, datetime
from hashlib import sha256

from invoicematch.engine.models import Rules
from invoicematch.engine.money import ZERO
from invoicematch.ingest.cells import from_json, to_json
from invoicematch.ingest.files import FileLimits, Sheet, SheetRow, read_sheet
from invoicematch.ingest.mapping import Mapping, check_mapping, fingerprint
from invoicematch.ingest.schema import KINDS
from invoicematch.ingest.validate import CheckedRow, check_sheet, document_key
from invoicematch.problems import Conflict, Problem
from invoicematch.store.audit import PERSON, SYSTEM, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import (
    ColumnMapping,
    GoodsReceiptLine,
    Gstr2bEntry,
    Invoice,
    InvoiceLine,
    PurchaseOrderLine,
    SourceRow,
    Upload,
)
from invoicematch.workflow.assistant import Suggestion

LINE_TABLES = {
    "purchase_order": PurchaseOrderLine,
    "goods_receipt": GoodsReceiptLine,
    "invoice": InvoiceLine,
    "gstr2b": Gstr2bEntry,
}
KEY_TABLES = {**LINE_TABLES, "invoice": Invoice}
WHEN_NOT_MAPPED = {"received_on": None, "cess": ZERO, "itc_reason": ""}


def add_upload(
    scope: Scope,
    kind: str,
    source_name: str,
    file_name: str,
    content: bytes,
    limits: FileLimits,
    max_uploads: int,
    actor: tuple[str, str] = PERSON,
) -> Upload:
    source_name = " ".join(source_name.split())
    if kind not in KINDS:
        raise Problem("Unknown kind of file.")
    if not 1 <= len(source_name) <= 80:
        raise Problem("Give the source system a name of 1 to 80 characters.")
    sheet = read_sheet(file_name, content, limits)
    scope.lock()
    file_hash = sha256(content).hexdigest()
    if scope.count(Upload, Upload.status != "removed") >= max_uploads:
        raise Conflict(f"A workspace can hold {max_uploads} files.")
    if scope.count(Upload, Upload.file_hash == file_hash, Upload.status != "removed"):
        raise Conflict("This exact file is already loaded.")
    upload = scope.add(
        Upload,
        kind=kind,
        source_name=source_name,
        file_name=file_name[-200:],
        file_hash=file_hash,
        headers=list(sheet.headers),
        header_fingerprint=fingerprint(kind, sheet.headers),
        row_count=len(sheet.rows),
        created_at=datetime.now(UTC),
    )
    scope.add_many(
        SourceRow,
        (
            {
                "upload_id": upload.id,
                "row_number": row.number,
                "raw": [to_json(cell) for cell in row.cells],
                "issues": [],
            }
            for row in sheet.rows
        ),
    )
    details = {"kind": kind, "rows": len(sheet.rows), "source_name": source_name}
    record(scope, [entry(actor, "file_uploaded", subject_of(upload), upload.file_name, details)])
    return upload


def subject_of(upload: Upload) -> str:
    return f"upload {upload.id}"


def saved_mapping(scope: Scope, upload: Upload) -> ColumnMapping | None:
    return scope.first(
        ColumnMapping,
        ColumnMapping.source_name == upload.source_name,
        ColumnMapping.kind == upload.kind,
        ColumnMapping.header_fingerprint == upload.header_fingerprint,
    )


def approve_mapping(
    scope: Scope,
    upload_id: int,
    mapping: Mapping,
    states: dict[str, str],
    rules: Rules,
    actor: tuple[str, str] = PERSON,
) -> Upload:
    scope.lock()
    upload = usable_upload(scope, upload_id)
    check_mapping(upload.kind, tuple(upload.headers), mapping)
    source_rows = scope.all(SourceRow, SourceRow.upload_id == upload.id, order_by=(SourceRow.row_number,))
    remove_documents(scope, upload)
    checked = check_sheet(
        upload.kind, sheet_of(upload, source_rows), mapping, states, rules, loaded_keys(scope, upload.kind)
    )
    save_checks(source_rows, checked)
    save_documents(scope, upload.kind, source_rows, checked)
    upload.status = "ready"
    upload.rows_set_aside = sum(not row.usable for row in checked)
    scope.workspace.data_version += 1
    remember_mapping(scope, upload, mapping)
    record(scope, mapping_entries(upload, mapping, actor))
    return upload


def usable_upload(scope: Scope, upload_id: int) -> Upload:
    upload = scope.one(Upload, upload_id)
    if upload.status == "removed":
        raise Conflict("This file was removed.")
    return upload


def sheet_of(upload: Upload, source_rows: Sequence[SourceRow]) -> Sheet:
    rows = tuple(SheetRow(row.row_number, tuple(map(from_json, row.raw))) for row in source_rows)
    return Sheet(tuple(upload.headers), rows)


def stored_sheet(scope: Scope, upload: Upload) -> Sheet:
    rows = scope.all(SourceRow, SourceRow.upload_id == upload.id, order_by=(SourceRow.row_number,))
    return sheet_of(upload, rows)


def log_suggestion(scope: Scope, upload_id: int, found: Suggestion) -> None:
    scope.lock()
    upload = usable_upload(scope, upload_id)
    sources = {name: choice.source for name, choice in found.choices.items()}
    details = {"sources": sources, "model": found.model}
    record(scope, [entry(SYSTEM, "mapping_suggested", subject_of(upload), found.note, details)])


def loaded_keys(scope: Scope, kind: str) -> set[tuple]:
    return {document_key(kind, vars(row)) for row in scope.all(KEY_TABLES[kind])}


def save_checks(source_rows: Sequence[SourceRow], checked: Sequence[CheckedRow]) -> None:
    for row, result in zip(source_rows, checked, strict=True):
        row.issues = [
            {"code": i.code, "message": i.message, "field": i.field, "blocks": i.blocks}
            for i in result.issues
        ]
        row.set_aside = not result.usable


def save_documents(
    scope: Scope, kind: str, source_rows: Sequence[SourceRow], checked: Sequence[CheckedRow]
) -> None:
    usable = [
        (row.id, {**WHEN_NOT_MAPPED, **result.record})
        for row, result in zip(source_rows, checked, strict=True)
        if result.usable
    ]
    invoice_ids = save_invoices(scope, [found for _, found in usable]) if kind == "invoice" else {}
    table = LINE_TABLES[kind]
    names = set(table.__table__.columns.keys()) - {"id", "workspace_id", "source_row_id", "invoice_id"}
    lines = []
    for source_row_id, found in usable:
        line = {name: found[name] for name in names} | {"source_row_id": source_row_id}
        if kind == "invoice":
            line["invoice_id"] = invoice_ids[found["entry_number"]]
        lines.append(line)
    scope.add_many(table, lines)


def save_invoices(scope: Scope, records: list[dict]) -> dict[str, int]:
    names = set(Invoice.__table__.columns.keys()) - {"id", "workspace_id"}
    first_lines = {found["entry_number"]: found for found in reversed(records)}
    rows = [{name: found.get(name, "") for name in names} for found in first_lines.values()]
    return dict(zip(first_lines, scope.add_many(Invoice, rows), strict=True))


def remove_documents(scope: Scope, upload: Upload) -> None:
    rows = scope.query(SourceRow, SourceRow.upload_id == upload.id).with_only_columns(SourceRow.id)
    if upload.kind == "invoice":
        lines = scope.query(InvoiceLine, InvoiceLine.source_row_id.in_(rows))
        scope.remove(Invoice, Invoice.id.in_(lines.with_only_columns(InvoiceLine.invoice_id)))
        return
    table = LINE_TABLES[upload.kind]
    scope.remove(table, table.source_row_id.in_(rows))


def remember_mapping(scope: Scope, upload: Upload, mapping: Mapping) -> None:
    values = {
        "fields": mapping.fields,
        "date_format": mapping.date_format,
        "number_format": mapping.number_format,
        "approved_at": datetime.now(UTC),
    }
    if saved := saved_mapping(scope, upload):
        for name, value in values.items():
            setattr(saved, name, value)
        return
    scope.add(
        ColumnMapping,
        source_name=upload.source_name,
        kind=upload.kind,
        header_fingerprint=upload.header_fingerprint,
        **values,
    )


def mapping_entries(upload: Upload, mapping: Mapping, actor: tuple[str, str]) -> list[dict]:
    details = {
        "fields": mapping.fields,
        "date_format": mapping.date_format,
        "number_format": mapping.number_format,
    }
    reason = f"Columns of {upload.source_name}"
    entries = [entry(actor, "mapping_approved", subject_of(upload), reason, details)]
    if upload.rows_set_aside:
        counts = {"rows_set_aside": upload.rows_set_aside, "rows": upload.row_count}
        message = "Rows with problems were set aside"
        entries.append(entry(SYSTEM, "rows_set_aside", subject_of(upload), message, counts))
    return entries


def remove_upload(scope: Scope, upload_id: int) -> None:
    scope.lock()
    upload = usable_upload(scope, upload_id)
    remove_documents(scope, upload)
    upload.status = "removed"
    scope.workspace.data_version += 1
    record(scope, [entry(PERSON, "file_removed", subject_of(upload), upload.file_name)])
