import json
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256

from invoicematch.engine.models import Documents, Finding, Outcome, Result, Rules
from invoicematch.engine.reconcile import reconcile
from invoicematch.ingest.documents import to_documents
from invoicematch.problems import Conflict, NotFound
from invoicematch.store.audit import ENGINE, PERSON, SYSTEM, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import (
    GoodsReceiptLine,
    Gstr2bEntry,
    Invoice,
    InvoiceLine,
    MatchException,
    MatchResult,
    MatchRun,
    PurchaseOrderLine,
    ResultEvidence,
    Upload,
)

ENGINE_VERSION = "1"
AUDIT_ACTIONS = {
    Outcome.CLEARED: "invoice_cleared",
    Outcome.NEEDS_REVIEW: "invoice_sent_to_review",
    Outcome.WAITING: "invoice_waiting_for_gstr2b",
}
DECIDED = ("approved", "rejected")


def plain(value: object) -> object:
    if isinstance(value, dict):
        return {key: plain(part) for key, part in value.items()}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [plain(part) for part in value]
    return str(value) if isinstance(value, (Decimal, date)) else value


def load_documents(scope: Scope, rejected: set[str]) -> Documents:
    invoices = {invoice.id: vars(invoice) for invoice in scope.all(Invoice)}
    lines = [
        (str(line.source_row_id), {**invoices[line.invoice_id], **vars(line)})
        for line in scope.all(InvoiceLine)
    ]

    def rows(table) -> list[tuple[str, dict]]:
        return [(str(row.source_row_id), vars(row)) for row in scope.all(table)]

    return to_documents(
        {
            "purchase_order": rows(PurchaseOrderLine),
            "goods_receipt": rows(GoodsReceiptLine),
            "invoice": lines,
            "gstr2b": rows(Gstr2bEntry),
        },
        rejected,
    )


def latest_run(scope: Scope) -> MatchRun | None:
    return scope.first(MatchRun, order_by=(MatchRun.id.desc(),))


def current_run(scope: Scope) -> MatchRun:
    run = latest_run(scope)
    if run is None:
        raise NotFound("The invoices have not been checked yet.")
    return run


def is_stale(scope: Scope, run: MatchRun) -> bool:
    return run.data_version != scope.workspace.data_version


def fresh_run(scope: Scope) -> MatchRun:
    run = current_run(scope)
    if is_stale(scope, run):
        raise Conflict("The data changed after the last check. Check the invoices again first.")
    return run


def fingerprint(invoice: Invoice, result: Result) -> str:
    seen = [
        invoice.supplier_gstin,
        invoice.invoice_number,
        invoice.invoice_date,
        invoice.invoice_total,
        result.outcome.value,
        [[finding.type.value, finding.rule, dict(finding.facts)] for finding in result.findings],
    ]
    return sha256(json.dumps(plain(seen), sort_keys=True).encode()).hexdigest()


def decide(
    scope: Scope, rules: Rules, invoices: dict[str, Invoice], decided: dict[str, MatchResult]
) -> tuple[tuple[Result, ...], set[str]]:
    def unchanged(results: Sequence[Result]) -> set[str]:
        return {
            result.entry_number
            for result in results
            if (old := decided.get(result.entry_number))
            and old.fingerprint == fingerprint(invoices[result.entry_number], result)
        }

    rejected = {entry for entry, old in decided.items() if old.review_status == "rejected"}
    while True:
        results = reconcile(load_documents(scope, rejected), rules)
        kept = unchanged(results)
        if rejected <= kept:
            return results, kept
        rejected &= kept


def check_invoices(scope: Scope, rules: Rules) -> MatchRun:
    scope.lock()
    if not scope.count(Upload, Upload.kind == "invoice", Upload.status == "ready"):
        raise Conflict("Load an invoice file and approve its columns first.")
    started_at = datetime.now(UTC)
    invoices = {invoice.entry_number: invoice for invoice in scope.all(Invoice)}
    previous = latest_run(scope)
    decided = {
        old.entry_number: old
        for old in (scope.all(MatchResult, MatchResult.run_id == previous.id) if previous else [])
        if old.review_status in DECIDED
    }
    results, kept = decide(scope, rules, invoices, decided)
    run = scope.add(
        MatchRun,
        engine_version=ENGINE_VERSION,
        config_snapshot=plain(asdict(rules)),
        data_version=scope.workspace.data_version,
        started_at=started_at,
        finished_at=datetime.now(UTC),
    )
    save_results(scope, run, results, invoices, {entry: decided[entry].review_status for entry in kept})
    record(scope, run_entries(run, results, decided, kept))
    return run


def save_results(
    scope: Scope,
    run: MatchRun,
    results: Sequence[Result],
    invoices: dict[str, Invoice],
    reviewed: dict[str, str],
) -> None:
    rows = [result_row(run, result, invoices[result.entry_number], reviewed) for result in results]
    ids = scope.add_many(MatchResult, rows)
    numbered = list(zip(ids, results, strict=True))
    scope.add_many(
        MatchException,
        (exception_row(result_id, found) for result_id, result in numbered for found in result.findings),
    )
    scope.add_many(
        ResultEvidence,
        (
            {"result_id": result_id, "source_row_id": int(row_id)}
            for result_id, result in numbered
            for row_id in result.row_ids
        ),
    )


def result_row(run: MatchRun, result: Result, invoice: Invoice, reviewed: dict[str, str]) -> dict:
    needs_person = result.outcome == Outcome.NEEDS_REVIEW
    return {
        "run_id": run.id,
        "entry_number": result.entry_number,
        "supplier_gstin": invoice.supplier_gstin,
        "supplier_name": invoice.supplier_name,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "invoice_total": invoice.invoice_total,
        "outcome": result.outcome.value,
        "order_level": result.order_level.value,
        "order_number": result.order_number,
        "filing_level": result.filing_level.value,
        "filed_number": result.filed_number,
        "overpayment_at_risk": result.overpayment_at_risk,
        "credit_at_risk": result.credit_at_risk,
        "amount_at_risk": result.overpayment_at_risk + result.credit_at_risk,
        "fingerprint": fingerprint(invoice, result),
        "review_status": reviewed.get(result.entry_number, "open") if needs_person else "not_needed",
    }


def exception_row(result_id: int, finding: Finding) -> dict:
    return {
        "result_id": result_id,
        "type": finding.type.value,
        "rule_id": finding.rule,
        "facts": plain(dict(finding.facts)),
        "overpayment": finding.overpayment,
        "credit": finding.credit,
    }


def engine_reason(result: Result) -> str:
    if result.outcome == Outcome.WAITING:
        return "GSTR-2B for this period is not loaded yet"
    return ", ".join(finding.rule for finding in result.findings) or "All checks passed"


def run_entries(
    run: MatchRun, results: Sequence[Result], decided: dict[str, MatchResult], kept: set[str]
) -> list[dict]:
    entries = [entry(PERSON, "check_started", f"run {run.id}", "", {"invoices": len(results)})]
    entries += [
        entry(
            ENGINE,
            AUDIT_ACTIONS[result.outcome],
            f"invoice {result.entry_number}",
            engine_reason(result),
            {
                "run": run.id,
                "order_level": result.order_level,
                "filing_level": result.filing_level,
            },
        )
        for result in results
    ]
    for number, old in decided.items():
        same = number in kept
        action = "decision_carried_over" if same else "invoice_reopened"
        reason = "The findings are the same" if same else "The findings changed"
        details = {"run": run.id, "earlier_decision": old.review_status}
        entries.append(entry(SYSTEM, action, f"invoice {number}", reason, details))
    return entries
