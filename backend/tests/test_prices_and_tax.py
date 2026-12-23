from dataclasses import replace

import pytest
from build import (
    JUNE_10,
    JUNE_END,
    RULES,
    filing_of,
    invoice,
    invoice_line,
    money,
    order_line,
    receipt_line,
    rules_of,
    run,
    run_one,
    types_of,
)

from invoicematch.engine.models import MatchLevel, Outcome, TaxHeads


def test_worked_example_from_the_design():
    document = invoice(lines=[invoice_line(quantity=100, price=260)])
    result = run_one(document, receipts=[receipt_line(quantity=90)], filings=[])
    assert document.total == money("30680.00")
    assert [(finding.type.value, finding.overpayment) for finding in result.findings] == [
        ("price_mismatch", money("1062.00")),
        ("quantity_mismatch", money("3068.00")),
        ("missing_from_gstr2b", 0),
    ]
    assert result.overpayment_at_risk == money("4130.00")
    assert result.credit_at_risk == money("4050.00")


@pytest.mark.parametrize(
    ("price", "quantity", "rules"),
    [
        ("250.50", 100, []),
        ("251.25", 10, []),
        ("251.26", 10, ["PRICE_OVER_LIMIT"]),
        ("251.00", 100, ["PRICE_TOTAL_OVER_LIMIT"]),
        ("240.00", 100, ["PRICE_OVER_LIMIT"]),
    ],
)
def test_price_limits(price, quantity, rules):
    assert rules_of(run_one(invoice(lines=[invoice_line(quantity=quantity, price=price)]))) == rules


def test_undercharge_is_reviewed_but_costs_nothing():
    result = run_one(invoice(lines=[invoice_line(price=240)]))
    assert (types_of(result), result.overpayment_at_risk) == (["price_mismatch"], 0)


def test_small_overcharges_on_many_lines_are_added_up():
    items = ["A", "B", "C"]
    lines = [invoice_line(item, 40, 251) for item in items]
    orders = [order_line(item=item, quantity=40) for item in items]
    receipts = [receipt_line(item=item, quantity=40) for item in items]
    result = run_one(invoice(lines=lines), orders=orders, receipts=receipts)
    assert rules_of(result) == ["PRICE_TOTAL_OVER_LIMIT"] * 3
    assert result.overpayment_at_risk == money("141.60")


def test_rate_different_from_the_order():
    result = run_one(orders=[order_line(rate=5)])
    assert rules_of(result) == ["TAX_RATE_DIFFERS_FROM_ORDER"]
    assert result.overpayment_at_risk == money("3250.00")


def test_rate_that_does_not_exist():
    result = run_one(invoice(lines=[invoice_line(rate=28)]), orders=[order_line(rate=28)])
    assert rules_of(result) == ["TAX_RATE_NOT_ALLOWED"]


def test_igst_charged_inside_one_state():
    result = run_one(invoice(lines=[invoice_line(same_state=False)]))
    assert rules_of(result) == ["TAX_HEAD_WRONG"]
    assert result.credit_at_risk == money("4500.00")


def test_tax_that_was_added_up_wrongly():
    line = replace(invoice_line(), tax=TaxHeads(money(0), money(2300), money(2300)))
    assert rules_of(run_one(invoice(lines=[line]))) == ["TAX_AMOUNT_WRONG"]


def test_line_value_that_was_multiplied_wrongly():
    line = replace(invoice_line(), quantity=money(99))
    assert "LINE_VALUE_WRONG" in rules_of(run_one(invoice(lines=[line])))


@pytest.mark.parametrize(("total", "rules"), [("29501.00", []), ("29501.01", ["INVOICE_TOTAL_WRONG"])])
def test_total_limit(total, rules):
    assert rules_of(run_one(invoice(total=total))) == rules


@pytest.mark.parametrize(("extra", "outcome"), [("1.00", "cleared"), ("1.01", "needs_review")])
def test_tax_limit_applies_to_each_head(extra, outcome):
    document = invoice()
    filed = TaxHeads(money(0), money("2250.00") - money(extra), money("2250.00") - money(extra))
    assert run_one(document, filings=[filing_of(document, tax=filed)]).outcome == outcome


def test_tax_filed_under_the_wrong_head_is_not_hidden_by_an_equal_total():
    document = invoice()
    filed = TaxHeads(money("4500.00"), money(0), money(0))
    assert rules_of(run_one(document, filings=[filing_of(document, tax=filed)])) == ["TAX_DIFFERS_IN_GSTR2B"]


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"credit_available": False, "credit_reason": "P"}, "CREDIT_NOT_AVAILABLE"),
        ({"reverse_charge": True}, "REVERSE_CHARGE"),
    ],
)
def test_credit_that_cannot_be_taken(changes, rule):
    document = invoice()
    result = run_one(document, filings=[filing_of(document, **changes)])
    assert (rules_of(result), result.credit_at_risk) == ([rule], money("4500.00"))


def test_invoice_dated_after_the_statement_waits():
    late = invoice(day=JUNE_END.replace(month=7, day=1))
    assert run_one(late, filings=[]).outcome == Outcome.WAITING
    assert run_one(late, filings=[], receipts=[]).outcome == Outcome.NEEDS_REVIEW
    assert run_one(filings=[], covers_until=None).outcome == Outcome.WAITING


def test_shortened_number_clears_when_everything_else_agrees():
    document = invoice(number="001")
    result = run_one(document, filings=[filing_of(document, number="INV/001")])
    assert (result.outcome, result.filing_level) == (Outcome.CLEARED, MatchLevel.SHORTENED)


@pytest.mark.parametrize(
    "changes",
    [
        {"number": "INV/002"},
        {"number": "INV/001", "issued_on": JUNE_10.replace(day=11)},
        {"number": "INV/001", "taxable": money("24990.00")},
    ],
)
def test_shortened_number_needs_every_other_field_to_agree(changes):
    document = invoice(number="001")
    result = run_one(document, filings=[filing_of(document, **changes)])
    assert types_of(result) == ["missing_from_gstr2b"]


def test_lookalike_filing_is_offered_but_not_accepted():
    document = invoice()
    twin = filing_of(document, number="INV/002")
    result = run_one(document, filings=[twin])
    assert rules_of(result) == ["GSTR2B_NUMBER_MAY_DIFFER"]
    assert result.findings[0].facts["possible_numbers"] == ("INV/002",)
    assert result.filed_number is None


def test_lookalike_is_cleared_only_if_the_config_allows_it():
    document = invoice()
    risky = replace(RULES, accept_match_without_number=True)
    result = run_one(document, filings=[filing_of(document, number="INV/002")], rules=risky)
    assert (result.outcome, result.filing_level) == (Outcome.CLEARED, MatchLevel.INFERRED)


def test_one_filing_never_supports_two_invoices():
    first = invoice("V-1", "27/001", [invoice_line(quantity=50)])
    second = invoice("V-2", "001", [invoice_line(quantity=50)])
    results = run([first, second], filings=[filing_of(first, number="INV/27/001")])
    assert [rules_of(result) for result in results.values()] == [["GSTR2B_TIED"], ["GSTR2B_TIED"]]


def test_two_filings_with_one_number_are_not_guessed():
    document = invoice()
    filings = [filing_of(document), filing_of(document, row_id="filing:again", number="INV-1")]
    assert rules_of(run_one(document, filings=filings)) == ["GSTR2B_TIED"]
