from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0.00")
PAISA = Decimal("0.01")


def to_paise(amount: Decimal) -> Decimal:
    return amount.quantize(PAISA, rounding=ROUND_HALF_UP)


def percent_of(amount: Decimal, percent: Decimal) -> Decimal:
    return amount * percent / 100


def with_tax(amount: Decimal, rate: Decimal) -> Decimal:
    return to_paise(amount + percent_of(amount, rate))


def never_negative(amount: Decimal) -> Decimal:
    return max(ZERO, amount)
