import re
from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal

from simulator.masters import load_items
from simulator.money import ZERO, line_tax, to_paise
from simulator.numbers import mistyped, rewritten
from simulator.world import World


def values_inside(record):
    if is_dataclass(record):
        for field in fields(record):
            yield from values_inside(getattr(record, field.name))
    elif isinstance(record, tuple):
        for part in record:
            yield from values_inside(part)
    else:
        yield record


def test_no_float_exists_anywhere(datasets):
    allowed = {str, int, bool, date, Decimal, type(None)}
    for dataset in datasets:
        assert {type(value) for value in values_inside(dataset)} <= allowed


def test_line_arithmetic_is_exact(datasets):
    for dataset in datasets:
        for entry in dataset.invoices:
            for line in entry.invoice.lines:
                assert line.taxable == to_paise(line.quantity * line.unit_price)
                assert abs(line_tax(line) - line.taxable * line.rate / 100) <= Decimal("0.01")
            exact = sum((line.taxable + line_tax(line) for line in entry.invoice.lines), ZERO)
            assert abs(entry.invoice.total - exact) <= Decimal("0.50")


def test_supplier_invoice_numbers_follow_rule_46(datasets):
    for dataset in datasets:
        for filing in dataset.filings:
            assert re.fullmatch(r"[A-Za-z0-9/-]{1,16}", filing.number)


def test_gstins_follow_rule_10(datasets):
    for dataset in datasets:
        for filing in dataset.filings:
            assert re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]{3}", filing.supplier.gstin)
            assert filing.supplier.gstin.startswith(filing.supplier.state)


def test_receipts_and_invoices_come_after_the_order(datasets):
    for dataset in datasets:
        placed = {order.number: order.placed_on for order in dataset.orders}
        assert all(receipt.received_on >= receipt.order.placed_on for receipt in dataset.receipts)
        assert all(
            entry.invoice.issued_on >= placed[entry.answer.order_number]
            for entry in dataset.invoices
            if entry.answer.order_number
        )


def test_internal_numbers_are_unique(datasets):
    for dataset in datasets:
        for numbers in (
            [order.number for order in dataset.orders],
            [receipt.number for receipt in dataset.receipts],
            [entry.invoice.entry_number for entry in dataset.invoices],
        ):
            assert len(numbers) == len(set(numbers))


def test_catalogue_uses_only_allowed_rates(rules):
    allowed = {Decimal(rate) for rate in rules["gst"]["allowed_rates"]}
    assert {item.rate for item in load_items()} == allowed


def test_number_changes_never_return_the_original():
    rng = World(1).rng
    for number in ("KP/26-27/0112", "TSW-00112", "OV0112", "000112", "INV/112"):
        for _ in range(50):
            assert rewritten(number, rng) != number
            assert mistyped(number, rng) != number
