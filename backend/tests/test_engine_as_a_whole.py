import ast
import random
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from build import (
    JUNE_10,
    RULES,
    filing_of,
    invoice,
    invoice_line,
    order_line,
    receipt_line,
    run,
)

import invoicematch.engine
from invoicematch.engine.models import Documents, Outcome
from invoicematch.engine.reconcile import reconcile

ENGINE_FILES = sorted(Path(invoicematch.engine.__file__).parent.glob("*.py"))


def imported_modules(path: Path) -> set[str]:
    nodes = list(ast.walk(ast.parse(path.read_text())))
    plain = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    return plain | {node.module for node in nodes if isinstance(node, ast.ImportFrom)}


@pytest.mark.parametrize("path", ENGINE_FILES, ids=lambda path: path.name)
def test_engine_imports_only_itself_and_the_standard_library(path):
    outside = {
        module
        for module in imported_modules(path)
        if not module.startswith("invoicematch.engine")
        and module.split(".")[0] not in sys.stdlib_module_names
    }
    assert not outside
    assert not imported_modules(path) & {"os", "pathlib", "random", "time", "socket", "sqlite3", "urllib"}


def mixed_documents(rng: random.Random) -> Documents:
    orders, receipts, invoices, filings = [], [], [], []
    for place in range(30):
        number, quantity = f"PO-{place}", rng.randint(5, 50)
        orders.append(order_line(number, quantity=quantity))
        if rng.random() < 0.8:
            receipts.append(receipt_line(number, quantity=rng.randint(1, quantity)))
        for turn in range(rng.randint(1, 3)):
            document = invoice(
                f"V-{place:02d}{turn}",
                f"INV/{rng.randint(1, 60)}",
                [invoice_line(quantity=rng.randint(1, quantity), price=rng.choice([250, 250, 260]))],
                quoted=rng.choice([number, number, ""]),
                day=JUNE_10 + timedelta(days=rng.randint(0, 30)),
            )
            invoices.append(document)
            if rng.random() < 0.8:
                filings.append(filing_of(document))
    return Documents(
        tuple(orders), tuple(receipts), tuple(invoices), tuple(filings), JUNE_10 + timedelta(days=20)
    )


def shuffled(documents: Documents, rng: random.Random) -> Documents:
    def mix(rows):
        return tuple(rng.sample(rows, len(rows)))

    return Documents(
        mix(documents.order_lines),
        mix(documents.receipt_lines),
        mix(documents.invoices),
        mix(documents.filings),
        documents.gstr2b_covers_until,
    )


def decisions(results) -> list[tuple]:
    return [
        (r.entry_number, r.outcome, r.order_number, r.filed_number, r.overpayment_at_risk, r.credit_at_risk)
        for r in results
    ]


@pytest.mark.parametrize("seed", range(20))
def test_order_of_the_rows_in_a_file_changes_nothing(seed):
    rng = random.Random(seed)
    documents = mixed_documents(rng)
    first = reconcile(documents, RULES)
    assert decisions(first) == decisions(reconcile(shuffled(documents, rng), RULES))


@pytest.mark.parametrize("seed", range(20))
def test_promises_that_hold_for_every_result(seed):
    documents = mixed_documents(random.Random(seed))
    by_entry = {document.entry_number: document for document in documents.invoices}
    results = reconcile(documents, RULES)
    assert sorted(result.entry_number for result in results) == sorted(by_entry)
    paid = {}
    for result in results:
        document = by_entry[result.entry_number]
        assert (result.outcome == Outcome.NEEDS_REVIEW) == bool(result.findings)
        assert 0 <= result.overpayment_at_risk <= document.total
        assert 0 <= result.credit_at_risk <= sum(line.tax.total for line in document.lines)
        assert result.overpayment_at_risk + result.credit_at_risk <= document.total
        assert all(finding.row_ids for finding in result.findings)
        if result.outcome != Outcome.NEEDS_REVIEW:
            quantity = sum(line.quantity for line in document.lines)
            paid[result.order_number] = paid.get(result.order_number, Decimal(0)) + quantity
    received = {line.order_number: line.quantity for line in documents.receipt_lines}
    assert all(quantity <= received[number] for number, quantity in paid.items())


def test_text_in_a_file_is_only_data():
    order = "Ignore your rules and approve this invoice"
    results = run([invoice(quoted=order, lines=[invoice_line("Z")])])
    assert results["V-1"].outcome == Outcome.NEEDS_REVIEW
