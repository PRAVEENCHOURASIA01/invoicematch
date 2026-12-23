import csv
import io
from collections import Counter, defaultdict
from decimal import Decimal

from sqlalchemy import and_, or_

from invoicematch.engine.models import ExceptionType, Outcome
from invoicematch.engine.money import ZERO
from invoicematch.ingest.cells import from_json
from invoicematch.problems import Problem
from invoicematch.store.audit import PERSON, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import (
    Invoice,
    InvoiceLine,
    MatchException,
    MatchResult,
    Owned,
    ResultEvidence,
    SourceRow,
    Upload,
)
from invoicematch.wording.templates import Mismatch, Wording, explain
from invoicematch.workflow.runs import current_run, fresh_run, is_stale
from invoicematch.workflow.uploads import LINE_TABLES

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
NOT_SHOWN = {"id", "workspace_id", "source_row_id", "invoice_id"}
APPROVED_COLUMNS = (
    "entry_number",
    "supplier_gstin",
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "invoice_total",
    "order_number",
    "approved_by",
)
EXCEPTION_COLUMNS = (
    "entry_number",
    "supplier_gstin",
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "invoice_total",
    "exceptions",
    "rules",
    "explanation",
    "overpayment_at_risk",
    "credit_at_risk",
    "review_status",
)


def dashboard(scope: Scope) -> dict:
    run = current_run(scope)
    results = scope.all(MatchResult, MatchResult.run_id == run.id)
    exceptions = exceptions_of(scope, results)
    outcomes = Counter(result.outcome for result in results)
    waiting_for_person = [result for result in results if result.review_status == "open"]
    return {
        "run_id": run.id,
        "checked_at": run.finished_at,
        "is_stale": is_stale(scope, run),
        "invoices": len(results),
        "outcomes": {outcome.value: outcomes[outcome.value] for outcome in Outcome},
        "review_status": dict(Counter(result.review_status for result in results)),
        "open_exceptions": exception_summary(waiting_for_person, exceptions),
        "open_overpayment_at_risk": total(result.overpayment_at_risk for result in waiting_for_person),
        "open_credit_at_risk": total(result.credit_at_risk for result in waiting_for_person),
        "rows_set_aside": rows_set_aside(scope),
    }


def total(amounts) -> Decimal:
    return sum(amounts, ZERO)


def rows_set_aside(scope: Scope) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for upload in scope.all(Upload, Upload.status == "ready"):
        counts[upload.kind] += upload.rows_set_aside
    return dict(counts)


def exception_summary(results: list[MatchResult], exceptions: dict[int, list[MatchException]]) -> dict:
    invoices, overpayment, credit = Counter(), Counter(), Counter()
    for result in results:
        found = exceptions[result.id]
        invoices.update({part.type for part in found})
        overpayment.update(shared_out(result.overpayment_at_risk, [(p.type, p.overpayment) for p in found]))
        credit.update(shared_out(result.credit_at_risk, [(p.type, p.credit) for p in found]))
    return {
        kind.value: {
            "invoices": invoices[kind.value],
            "overpayment": overpayment[kind.value] + ZERO,
            "credit": credit[kind.value] + ZERO,
        }
        for kind in ExceptionType
    }


def shared_out(whole: Decimal, parts: list[tuple[str, Decimal]]) -> Counter[str]:
    shares: Counter[str] = Counter()
    for name, wanted in parts:
        share = min(wanted, whole)
        shares[name] += share
        whole -= share
    return shares


def exceptions_of(scope: Scope, results: list[MatchResult]) -> dict[int, list[MatchException]]:
    grouped = defaultdict(list)
    if results:
        ids = scope.query(MatchResult, MatchResult.run_id == results[0].run_id)
        wanted = MatchException.result_id.in_(ids.with_only_columns(MatchResult.id))
        for found in scope.all(MatchException, wanted):
            grouped[found.result_id].append(found)
    return grouped


def queue(
    scope: Scope,
    outcome: str | None = None,
    exception_type: str | None = None,
    review_status: str | None = None,
    after: int | None = None,
    limit: int = 50,
) -> tuple[list[MatchResult], dict[int, list[MatchException]]]:
    run = current_run(scope)
    where = [MatchResult.run_id == run.id]
    if outcome:
        where.append(MatchResult.outcome == outcome)
    if review_status:
        where.append(MatchResult.review_status == review_status)
    if exception_type:
        found = scope.query(MatchException, MatchException.type == exception_type)
        where.append(MatchResult.id.in_(found.with_only_columns(MatchException.result_id)))
    if after:
        last = scope.one(MatchResult, after)
        smaller = MatchResult.amount_at_risk < last.amount_at_risk
        equal = and_(MatchResult.amount_at_risk == last.amount_at_risk, MatchResult.id > last.id)
        where.append(or_(smaller, equal))
    order = (MatchResult.amount_at_risk.desc(), MatchResult.id)
    results = scope.all(MatchResult, *where, order_by=order, limit=limit)
    return results, exceptions_of(scope, results)


def evidence(scope: Scope, result: MatchResult) -> list[dict]:
    links = scope.query(ResultEvidence, ResultEvidence.result_id == result.id)
    rows = scope.all(SourceRow, SourceRow.id.in_(links.with_only_columns(ResultEvidence.source_row_id)))
    uploads = {upload.id: upload for upload in scope.all(Upload)}
    fields = stored_fields(scope, [row.id for row in rows])
    return [source_row(row, uploads[row.upload_id], fields.get(row.id)) for row in rows]


def stored_fields(scope: Scope, row_ids: list[int]) -> dict[int, dict[str, str]]:
    found = {}
    for table in LINE_TABLES.values():
        for line in scope.all(table, table.source_row_id.in_(row_ids)):
            found[line.source_row_id] = as_text(line)
            if table is InvoiceLine:
                found[line.source_row_id] |= as_text(scope.one(Invoice, line.invoice_id))
    return found


def as_text(line: Owned) -> dict[str, str]:
    names = set(line.__table__.columns.keys()) - NOT_SHOWN
    return {name: str(value) for name in names if (value := getattr(line, name)) is not None}


def source_row(row: SourceRow, upload: Upload, fields: dict[str, str] | None = None) -> dict:
    return {
        "id": row.id,
        "kind": upload.kind,
        "file_name": upload.file_name,
        "row_number": row.row_number,
        "values": dict(zip(upload.headers, (from_json(cell).text for cell in row.raw), strict=True)),
        "fields": fields or {},
        "issues": row.issues,
        "set_aside": row.set_aside,
    }


def safe_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    return f"'{text}" if isinstance(value, str) and text.startswith(FORMULA_STARTS) else text


def to_csv(columns: tuple[str, ...], rows: list[dict]) -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(columns)
    writer.writerows([safe_text(row[name]) for name in columns] for row in rows)
    return output.getvalue()


def export(scope: Scope, name: str, wording: Wording) -> str:
    if name not in ("approved", "exceptions"):
        raise Problem("Choose approved or exceptions.")
    scope.lock()
    run = fresh_run(scope)
    results = scope.all(MatchResult, MatchResult.run_id == run.id, order_by=(MatchResult.entry_number,))
    if name == "approved":
        columns, rows = APPROVED_COLUMNS, approved_rows(results)
    else:
        columns, rows = EXCEPTION_COLUMNS, exception_rows(results, exceptions_of(scope, results), wording)
    record(scope, [entry(PERSON, "exported", f"run {run.id}", name, {"rows": len(rows)})])
    return to_csv(columns, rows)


def approved_rows(results: list[MatchResult]) -> list[dict]:
    return [
        vars(result) | {"approved_by": "matching engine" if result.outcome == "cleared" else "visitor"}
        for result in results
        if result.outcome == "cleared" or result.review_status == "approved"
    ]


def exception_rows(
    results: list[MatchResult], exceptions: dict[int, list[MatchException]], wording: Wording
) -> list[dict]:
    return [
        vars(result)
        | {
            "exceptions": " ".join(sorted({found.type for found in exceptions[result.id]})),
            "rules": " ".join(sorted({found.rule_id for found in exceptions[result.id]})),
            "explanation": " ".join(
                explain(Mismatch(found.rule_id, found.facts), wording) for found in exceptions[result.id]
            ),
        }
        for result in results
        if result.outcome == "needs_review"
    ]
