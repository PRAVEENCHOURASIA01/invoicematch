import re
from datetime import date

FINANCIAL_YEAR_STARTS_IN = 4


def normalise(number: str) -> str:
    parts = re.findall(r"[A-Z]+|[0-9]+", number.upper())
    return "-".join(part.lstrip("0") or "0" if part.isdigit() else part for part in parts)


def is_shortened(typed: str, official: str) -> bool:
    typed_parts, official_parts = normalise(typed).split("-"), normalise(official).split("-")
    return (
        len(typed_parts) < len(official_parts)
        and typed_parts[-1].isdigit()
        and official_parts[-len(typed_parts) :] == typed_parts
    )


def financial_year(day: date) -> int:
    return day.year if day.month >= FINANCIAL_YEAR_STARTS_IN else day.year - 1
