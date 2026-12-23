from collections.abc import Iterable
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from simulator.records import InvoiceLine, Item

ZERO = Decimal("0.00")
PAISA = Decimal("0.01")
HUNDRED = Decimal(100)


def to_paise(amount: Decimal) -> Decimal:
    return amount.quantize(PAISA, rounding=ROUND_HALF_UP)


def down_to_paise(amount: Decimal) -> Decimal:
    return amount.quantize(PAISA, rounding=ROUND_DOWN)


def percent_of(amount: Decimal, percent: Decimal) -> Decimal:
    return amount * percent / HUNDRED


def split_tax(taxable: Decimal, rate: Decimal, same_state: bool) -> tuple[Decimal, Decimal, Decimal]:
    if same_state:
        half = to_paise(percent_of(taxable, rate / 2))
        return ZERO, half, half
    return to_paise(percent_of(taxable, rate)), ZERO, ZERO


def invoice_line(
    item: Item, quantity: Decimal, unit_price: Decimal, rate: Decimal, same_state: bool
) -> InvoiceLine:
    taxable = to_paise(quantity * unit_price)
    igst, cgst, sgst = split_tax(taxable, rate, same_state)
    return InvoiceLine(item, quantity, unit_price, rate, taxable, igst, cgst, sgst)


def line_tax(line: InvoiceLine) -> Decimal:
    return line.igst + line.cgst + line.sgst


def total_of(lines: Iterable[InvoiceLine]) -> Decimal:
    return sum((line.taxable + line_tax(line) for line in lines), ZERO)


def tax_of(lines: Iterable[InvoiceLine]) -> Decimal:
    return sum((line_tax(line) for line in lines), ZERO)
