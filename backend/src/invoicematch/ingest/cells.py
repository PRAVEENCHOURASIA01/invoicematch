from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

SIGNIFICANT_DIGITS_IN_EXCEL = ".15g"


@dataclass(frozen=True)
class Cell:
    text: str
    kind: str = "text"


EMPTY = Cell("")


def from_excel(value: object) -> Cell:
    if value is None:
        return EMPTY
    if isinstance(value, bool):
        return Cell("Yes" if value else "No")
    if isinstance(value, datetime):
        return Cell(value.date().isoformat(), "date")
    if isinstance(value, date):
        return Cell(value.isoformat(), "date")
    if isinstance(value, int):
        return Cell(str(value), "number")
    if type(value).__name__ == "float":
        return Cell(f"{Decimal(format(value, SIGNIFICANT_DIGITS_IN_EXCEL)):f}", "number")
    return Cell(str(value).strip())


def to_json(cell: Cell) -> str | dict[str, str]:
    return cell.text if cell.kind == "text" else {cell.kind: cell.text}


def from_json(value: str | dict[str, str]) -> Cell:
    if isinstance(value, str):
        return Cell(value)
    ((kind, text),) = value.items()
    return Cell(text, kind)
