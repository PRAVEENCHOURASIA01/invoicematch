from dataclasses import replace
from datetime import timedelta

import pytest
from build import (
    JUNE_10,
    OTHER_SUPPLIER,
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

from invoicematch.engine.models import MatchLevel, Outcome


def test_clean_invoice_is_cleared():
    result = run_one()
    assert result.outcome == Outcome.CLEARED
    assert (result.order_level, result.order_number) == (MatchLevel.EXACT, "PO-1")
    assert (result.filing_level, result.filed_number) == (MatchLevel.EXACT, "INV/001")
    assert result.overpayment_at_risk == result.credit_at_risk == 0


@pytest.mark.parametrize("quoted", ["po 1", "PO/001", "PO1"])
def test_order_number_written_differently_still_clears(quoted):
    result = run_one(invoice(quoted=quoted))
    assert (result.outcome, result.order_level) == (Outcome.CLEARED, MatchLevel.NORMALISED)


def test_order_numbers_that_normalise_alike_are_tied():
    orders = [order_line("PO-01"), order_line("PO-1")]
    result = run_one(invoice(quoted="PO/001"), orders=orders, receipts=[receipt_line("PO-01")])
    assert rules_of(result) == ["ORDER_TIED"]
    assert result.order_number is None


def test_exact_order_number_wins_over_a_similar_one():
    orders = [order_line("PO-01", price=999), order_line("PO-1")]
    assert run_one(orders=orders).outcome == Outcome.CLEARED


def test_single_fitting_order_is_suggested_but_never_cleared():
    result = run_one(invoice(quoted=""))
    assert result.outcome == Outcome.NEEDS_REVIEW
    assert (result.order_level, result.order_number) == (MatchLevel.INFERRED, "PO-1")
    assert rules_of(result) == ["ORDER_ONLY_SUGGESTED"]


def test_two_fitting_orders_go_to_a_person():
    result = run_one(invoice(quoted=""), orders=[order_line("PO-1"), order_line("PO-2")])
    assert types_of(result) == ["ambiguous_match"]
    assert result.order_number is None
    assert result.findings[0].facts["possible_orders"] == ("PO-1", "PO-2")


def test_unknown_order_is_missing():
    result = run_one(invoice(lines=[invoice_line("Z")], quoted="PO-9"))
    assert rules_of(result) == ["ORDER_NOT_FOUND"]
    assert result.overpayment_at_risk == money("29500.00")


def test_order_of_another_supplier_is_not_used():
    result = run_one(orders=[order_line(supplier=OTHER_SUPPLIER)])
    assert rules_of(result) == ["ORDER_OF_OTHER_SUPPLIER"]


def test_item_that_was_never_ordered():
    result = run_one(invoice(lines=[invoice_line(), invoice_line("B")]))
    assert rules_of(result) == ["ITEM_NOT_ON_ORDER"]


def test_item_on_two_order_lines_is_not_guessed():
    result = run_one(orders=[order_line(price=250), order_line(price=260)])
    assert rules_of(result) == ["ORDER_LINE_TIED"]


def test_partial_deliveries_and_invoices_clear():
    first = invoice("V-1", "INV/001", [invoice_line(quantity=60)])
    second = invoice("V-2", "INV/002", [invoice_line(quantity=40)])
    results = run([second, first], receipts=[receipt_line(quantity=60), receipt_line(quantity=40, receipt=2)])
    assert {result.outcome for result in results.values()} == {Outcome.CLEARED}


def test_second_invoice_that_overbills_is_flagged_for_the_extra_only():
    first = invoice("V-1", "INV/001", [invoice_line(quantity=60)])
    second = invoice("V-2", "INV/002", [invoice_line(quantity=50)])
    results = run([first, second])
    assert results["V-1"].outcome == Outcome.CLEARED
    facts = results["V-2"].findings[0].facts
    assert (facts["already_invoiced"], facts["extra_quantity"]) == (60, 10)
    assert results["V-2"].overpayment_at_risk == money("2950.00")
    assert first.lines[0].row_id in results["V-2"].row_ids
    assert second.lines[0].row_id not in results["V-1"].row_ids


def test_same_item_twice_on_one_invoice_shares_the_quantity():
    result = run_one(invoice(lines=[invoice_line(quantity=60), invoice_line(quantity=60)]))
    assert types_of(result) == ["quantity_mismatch"]
    assert result.findings[0].facts["extra_quantity"] == 20


def test_receiving_more_than_ordered_does_not_raise_the_limit():
    result = run_one(invoice(lines=[invoice_line(quantity=120)]), receipts=[receipt_line(quantity=120)])
    assert result.findings[0].facts["extra_quantity"] == 20


def test_nothing_received_puts_the_whole_invoice_at_risk():
    result = run_one(receipts=[], filings=[])
    assert types_of(result) == ["missing_goods_receipt", "missing_from_gstr2b"]
    assert (result.overpayment_at_risk, result.credit_at_risk) == (money("29500.00"), 0)


def test_one_item_not_received_puts_only_that_item_at_risk():
    lines = [invoice_line("A"), invoice_line("B", quantity=10)]
    result = run_one(invoice(lines=lines), orders=[order_line("PO-1", "A"), order_line("PO-1", "B", 10)])
    assert result.findings[0].facts["items_without_receipt"] == ("B",)
    assert result.overpayment_at_risk == money("2950.00")


def test_negative_quantity_is_flagged_and_frees_nothing():
    credit = invoice("V-1", "INV/001", [invoice_line(quantity=-50)])
    later = invoice("V-2", "INV/002", [invoice_line(quantity=150)])
    results = run([credit, later])
    assert "quantity_mismatch" in types_of(results["V-1"])
    assert results["V-2"].findings[0].facts["extra_quantity"] == 50


def test_duplicate_does_not_use_up_quantity():
    first = invoice("V-1", "INV/001", [invoice_line(quantity=50)])
    copy = invoice("V-2", "inv 1", [invoice_line(quantity=50)])
    third = invoice("V-3", "INV/003", [invoice_line(quantity=50)])
    results = run([first, copy, third], filings=[filing_of(first), filing_of(third)])
    assert [results[entry].outcome.value for entry in ("V-1", "V-2", "V-3")] == [
        "cleared",
        "needs_review",
        "cleared",
    ]


def test_duplicate_is_one_problem_for_the_whole_amount():
    results = run([invoice("V-1"), invoice("V-2", "inv 1", day=JUNE_10 + timedelta(days=5))])
    assert types_of(results["V-2"]) == ["duplicate_invoice"]
    assert results["V-2"].findings[0].facts["first_entry"] == "V-1"
    assert results["V-2"].overpayment_at_risk == money("29500.00")
    assert results["V-2"].order_number == "PO-1"


def test_same_number_in_the_next_financial_year_is_not_a_duplicate():
    old = invoice("V-1", lines=[invoice_line(quantity=50)], day=JUNE_10.replace(month=3))
    new = invoice("V-2", lines=[invoice_line(quantity=50)])
    results = run([old, new])
    assert {result.outcome for result in results.values()} == {Outcome.CLEARED}


def test_same_invoice_under_a_new_number_is_caught_by_quantity():
    results = run([invoice("V-1", "INV/001"), invoice("V-2", "INV/777")])
    assert types_of(results["V-2"]) == ["quantity_mismatch"]
    assert results["V-2"].overpayment_at_risk == money("29500.00")


def two_equal_invoices():
    lines = [invoice_line(quantity=50)]
    return invoice("V-1", "INV/00120", lines), invoice("V-2", "INV/00320", lines)


def test_copy_with_a_typing_mistake_is_caught_while_the_order_is_still_open():
    first, copy = two_equal_invoices()
    results = run([first, copy], filings=[filing_of(first)])
    assert results["V-1"].outcome == Outcome.CLEARED
    assert rules_of(results["V-2"]) == ["DUPLICATE_CONTENT"]
    assert results["V-2"].overpayment_at_risk == copy.total


def test_copy_is_the_one_that_was_not_filed_even_if_it_was_booked_first():
    copy, real = two_equal_invoices()
    results = run([copy, real], filings=[filing_of(real)])
    assert [results[entry].outcome.value for entry in ("V-1", "V-2")] == ["needs_review", "cleared"]


def test_two_equal_invoices_that_were_both_filed_are_not_copies():
    first, second = two_equal_invoices()
    results = run([first, second])
    assert {result.outcome for result in results.values()} == {Outcome.CLEARED}


def test_equal_invoice_with_a_spare_filing_is_not_called_a_copy():
    first, second = two_equal_invoices()
    spare = filing_of(second, number="INV/00121")
    results = run([first, second], filings=[filing_of(first), spare])
    assert rules_of(results["V-2"]) == ["GSTR2B_NUMBER_MAY_DIFFER"]


def test_equal_invoices_for_different_orders_are_not_copies():
    first = invoice("V-1", "INV/00120")
    second = invoice("V-2", "INV/00320", quoted="PO-2")
    orders, receipts = [order_line(), order_line("PO-2")], [receipt_line(), receipt_line("PO-2")]
    results = run([first, second], orders=orders, receipts=receipts, filings=[filing_of(first)])
    assert types_of(results["V-2"]) == ["missing_from_gstr2b"]


def test_item_on_two_lines_uses_up_both_quantities():
    first = invoice("V-1", "INV/001", [invoice_line(quantity=60), invoice_line(quantity=40)])
    second = invoice("V-2", "INV/002", [invoice_line(quantity=60)])
    results = run([first, second])
    assert results["V-1"].outcome == Outcome.CLEARED
    assert results["V-2"].findings[0].facts["extra_quantity"] == 60


def test_rejected_invoice_does_not_use_up_quantity():
    rejected = replace(invoice("V-1", "INV/001"), rejected=True)
    corrected = invoice("V-2", "INV/002")
    assert run([rejected, corrected])["V-2"].outcome == Outcome.CLEARED
    assert run([invoice("V-1", "INV/001"), corrected])["V-2"].outcome == Outcome.NEEDS_REVIEW


def test_receipt_rows_are_part_of_the_evidence_of_a_cleared_invoice():
    assert "receipt:1:PO-1:A" in run_one().row_ids
