from collections.abc import Callable
from datetime import date
from decimal import Decimal

from simulator.settings import read_settings

Cell = str | int | date | Decimal


def group_western(digits: str) -> str:
    return f"{int(digits):,}"


def group_indian(digits: str) -> str:
    head, tail = digits[:-3], digits[-3:]
    pairs = []
    while head:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([*pairs, tail])


def format_number(amount: Decimal, style: str, places: int) -> str:
    sign = "-" if amount < 0 else ""
    whole, _, fraction = f"{abs(amount):.{places}f}".partition(".")
    if style == "plain":
        return sign + whole + ("." + fraction if fraction else "")
    if style == "european":
        grouped = group_western(whole).replace(",", ".")
        return sign + grouped + ("," + fraction if fraction else "")
    grouped = {"western": group_western, "indian": group_indian}[style](whole)
    return sign + grouped + ("." + fraction if fraction else "")


def quantity_places(amount: Decimal, layout: dict) -> int:
    if "quantity_places" in layout:
        return layout["quantity_places"]
    return max(0, -amount.normalize().as_tuple().exponent)


def format_date(day: date, pattern: str, uppercase: bool = False) -> str:
    text = day.strftime(pattern)
    return text.upper() if uppercase else text


def format_state(code: str, style: str) -> str:
    name = read_settings("states")[code]
    return {"code": code, "name": name, "code_name": f"{code}-{name}"}[style]


def format_rate(rate: Decimal, layout: dict) -> Cell:
    if layout["native_cells"]:
        return rate
    return f"{rate}%" if layout["rate_style"] == "percent" else str(rate)


def formatters(layout: dict) -> dict[str, Callable[..., Cell]]:
    native, style = layout["native_cells"], layout["number_style"]
    pattern, uppercase = layout["date_format"], layout.get("date_uppercase", False)
    yes, no = layout["flags"]
    return {
        "text": str,
        "integer": int if native else str,
        "date": (lambda day: day) if native else (lambda day: format_date(day, pattern, uppercase)),
        "money": (lambda amount: amount) if native else (lambda amount: format_number(amount, style, 2)),
        "quantity": (lambda amount: amount)
        if native
        else (lambda amount: format_number(amount, style, quantity_places(amount, layout))),
        "rate": lambda rate: format_rate(rate, layout),
        "state": lambda code: format_state(code, layout["state_style"]),
        "flag": lambda flag: yes if flag else no,
        "period": lambda day: format_date(day, layout["period_format"]),
    }
