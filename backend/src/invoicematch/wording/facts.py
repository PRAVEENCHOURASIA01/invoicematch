from collections.abc import Mapping
from datetime import date
from decimal import Decimal

LONGEST_VALUE = 120
KINDS = {
    "money": (
        "invoiced_price",
        "agreed_price",
        "stated_value",
        "calculated_value",
        "stated_tax",
        "calculated_tax",
        "stated_total",
        "calculated_total",
        "invoice_total",
        "first_invoice_total",
        "tax_charged",
        "tax_filed",
        "taxable_invoiced",
        "taxable_filed",
    ),
    "quantity": (
        "quantity",
        "invoiced_quantity",
        "ordered_quantity",
        "received_quantity",
        "already_invoiced",
        "extra_quantity",
    ),
    "rate": ("invoiced_rate", "agreed_rate"),
    "date": ("invoice_date", "first_invoice_date"),
    "state": ("supplier_state", "place_of_supply"),
}
KIND_OF = {name: kind for kind, names in KINDS.items() for name in names}


def shown_facts(facts: Mapping[str, object], states: dict[str, str]) -> dict[str, str]:
    shown = {name: show(name, value, states) for name, value in facts.items()}
    if "invoiced_price" in facts and "agreed_price" in facts:
        higher = Decimal(facts["invoiced_price"]) > Decimal(facts["agreed_price"])
        shown["comparison"] = "higher" if higher else "lower"
    return shown


def show(name: str, value: object, states: dict[str, str]) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(one_line(part) for part in value) or "none"
    kind = KIND_OF.get(name)
    if kind == "money":
        return f"₹{indian(Decimal(value), 2)}"
    if kind == "quantity":
        return indian(Decimal(value), 0)
    if kind == "rate":
        return f"{indian(Decimal(value), 0)}%"
    if kind == "date":
        day = date.fromisoformat(value)
        return f"{day.day} {day:%b %Y}"
    if kind == "state":
        return states.get(value, value)
    return one_line(value) or "not given"


def one_line(value: object) -> str:
    text = " ".join("".join(c if c.isprintable() else " " for c in str(value)).split())
    return text if len(text) <= LONGEST_VALUE else f"{text[: LONGEST_VALUE - 1]}…"


def indian(amount: Decimal, least_decimals: int) -> str:
    sign, digits, exponent = amount.normalize().as_tuple()
    decimals = max(least_decimals, -exponent)
    whole, _, part = f"{abs(amount):.{decimals}f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    pairs = [head[max(0, end - 2) : end] for end in range(len(head), 0, -2)][::-1]
    grouped = ",".join([*pairs, tail])
    return f"{'-' if sign else ''}{grouped}{f'.{part}' if part else ''}"
