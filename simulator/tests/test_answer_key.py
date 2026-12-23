from collections import Counter
from dataclasses import replace
from decimal import Decimal

from audit import Auditor

from simulator.dataset import story_counts
from simulator.money import invoice_line, tax_of, total_of
from simulator.records import (
    CLEARED,
    DUPLICATE,
    EXCEPTION_TYPES,
    NEEDS_REVIEW,
    PRICE,
    QUANTITY,
    WAITING,
    Item,
)
from simulator.world import World, with_line


def test_every_label_matches_the_documents_in_both_directions(datasets):
    for dataset in datasets:
        found = Auditor(dataset).findings()
        for entry in dataset.invoices:
            number = entry.invoice.entry_number
            assert found[number] == set(entry.answer.exceptions), (dataset.seed, entry.story, number)


def test_outcome_agrees_with_exceptions_and_dates(datasets):
    for dataset in datasets:
        period_end = Auditor(dataset).period_end
        for entry in dataset.invoices:
            late = entry.invoice.issued_on > period_end
            expected = NEEDS_REVIEW if entry.answer.exceptions else WAITING if late else CLEARED
            assert entry.answer.outcome == expected


def test_every_story_appears_as_often_as_configured(datasets):
    for dataset in datasets:
        told = Counter(entry.story for entry in dataset.invoices)
        for story, count in story_counts(World(dataset.seed)).items():
            assert told[story] >= count
            assert told[story] % count == 0


def test_every_exception_type_is_covered_in_every_dataset(datasets):
    for dataset in datasets:
        present = {name for entry in dataset.invoices for name in entry.answer.exceptions}
        assert present == set(EXCEPTION_TYPES)


def test_money_at_risk_is_sensible(datasets):
    for dataset in datasets:
        for entry in dataset.invoices:
            answer = entry.answer
            assert 0 <= answer.overpayment <= entry.invoice.total
            assert answer.credit_at_risk >= 0
            if answer.outcome != NEEDS_REVIEW:
                assert answer.overpayment == answer.credit_at_risk == 0


def test_worked_example_from_the_design():
    rate = Decimal(18)
    item = Item("X", "Example", "0000", "NOS", rate, Decimal(1), Decimal(1), 1)
    billed = [invoice_line(item, Decimal(100), Decimal(260), rate, same_state=True)]
    correct = [invoice_line(item, Decimal(90), Decimal(250), rate, same_state=True)]
    assert total_of(billed) == Decimal("30680.00")
    assert total_of(billed) - total_of(correct) == Decimal("4130.00")
    assert tax_of(correct) == Decimal("4050.00")


def test_audit_notices_a_document_that_disagrees_with_its_answer(datasets):
    dataset = datasets[0]
    entry = next(entry for entry in dataset.invoices if entry.story == "exact_match")
    raised = with_line(entry.invoice, 0, unit_price=entry.invoice.lines[0].unit_price * 2)
    changed = tuple(replace(e, invoice=raised) if e is entry else e for e in dataset.invoices)
    found = Auditor(replace(dataset, invoices=changed)).findings()
    assert PRICE in found[entry.invoice.entry_number]
    assert entry.answer.exceptions == ()


def test_overpayment_follows_the_design_formulas(datasets):
    for dataset in datasets:
        auditor = Auditor(dataset)
        for entry in sorted(dataset.invoices, key=lambda e: (e.invoice.issued_on, e.invoice.entry_number)):
            if auditor.check(entry.invoice) & {PRICE, QUANTITY}:
                expected = max(Decimal(0), auditor.overpayment[entry.invoice.entry_number])
                assert abs(entry.answer.overpayment - expected) <= Decimal("0.05"), entry.story


def test_filed_number_agrees_with_gstr2b(datasets):
    for dataset in datasets:
        auditor = Auditor(dataset)
        for entry in dataset.invoices:
            filing = auditor.filing_for(entry.invoice)
            is_copy = DUPLICATE in entry.answer.exceptions
            assert entry.filed_number == (filing.number if filing and not is_copy else None)


def test_twin_trap_has_a_lookalike_filing(datasets):
    for dataset in datasets:
        for entry in dataset.invoices:
            if entry.story == "twin_invoice_filed_instead":
                same_day = [f for f in dataset.filings if f.issued_on == entry.invoice.issued_on]
                assert [
                    f for f in same_day if f.total == entry.invoice.total and f.number != entry.invoice.number
                ]
                assert entry.filed_number is None
