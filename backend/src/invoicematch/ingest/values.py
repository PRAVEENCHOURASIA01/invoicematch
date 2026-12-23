import re
import tomllib
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from invoicematch.ingest.cells import Cell

DATE_FORMATS = {
    "DD/MM/YYYY": "%d/%m/%Y",
    "MM/DD/YYYY": "%m/%d/%Y",
    "YYYY-MM-DD": "%Y-%m-%d",
    "DD-MM-YYYY": "%d-%m-%Y",
    "DD.MM.YYYY": "%d.%m.%Y",
    "DD-MMM-YY": "%d-%b-%y",
    "DD-MMM-YYYY": "%d-%b-%Y",
}
PERIOD_FORMATS = ("%m.%Y", "%m/%Y", "%m-%Y", "%Y-%m", "%m%Y", "%b-%y", "%b-%Y", "%b %Y", "%B %Y")
NUMBER_FORMATS = {
    "plain": r"\d+(\.\d+)?",
    "western": r"(\d{1,3}(,\d{3})+|\d+)(\.\d+)?",
    "indian": r"(\d{1,2}(,\d{2})*,\d{3}|\d+)(\.\d+)?",
    "european": r"(\d{1,3}(\.\d{3})+|\d+)(,\d+)?",
}
DECIMAL_PLACES = {"money": 2, "price": 4, "quantity": 4, "rate": 2}
LARGEST = Decimal(10) ** 10
YES, NO = {"y", "yes", "x", "true", "1"}, {"n", "no", "", "false", "0"}
GSTIN = re.compile(r"\d{2}([A-Z]{5}\d{4}|[A-Z]{4}\d{5})[A-Z][0-9A-Z]{3}")


class BadValue(ValueError):
    pass


def load_states(path: Path) -> dict[str, str]:
    return tomllib.loads(path.read_text(encoding="utf-8"))["states"]


class ValueReader:
    def __init__(self, date_format: str, number_format: str, states: dict[str, str]):
        self.date_format = date_format
        self.number_format = number_format
        self.states = states
        self.codes = {name.lower(): code for code, name in states.items()}

    def read(self, cell: Cell, kind: str) -> object:
        if kind == "optional_text":
            return cell.text
        if kind == "flag":
            return self.flag(cell)
        if not cell.text:
            raise BadValue("is empty")
        if kind in DECIMAL_PLACES:
            return self.number(cell, kind)
        return getattr(self, kind)(cell)

    def text(self, cell: Cell) -> str:
        return cell.text

    def number(self, cell: Cell, kind: str) -> Decimal:
        text = cell.text.removesuffix("%").strip() if kind == "rate" else cell.text
        sign, digits = ("-", text[1:]) if text.startswith("-") else ("", text)
        style = "plain" if cell.kind == "number" else self.number_format
        if not re.fullmatch(NUMBER_FORMATS[style], digits, re.ASCII):
            raise BadValue(f"is not a number in the {style} format")
        amount = Decimal(sign + plain_digits(digits, style))
        if amount != round(amount, DECIMAL_PLACES[kind]):
            raise BadValue(f"has more than {DECIMAL_PLACES[kind]} decimal places")
        if abs(amount) >= LARGEST:
            raise BadValue("is too large")
        return amount

    def date(self, cell: Cell) -> date:
        if cell.kind == "date":
            return date.fromisoformat(cell.text)
        day = parsed(cell.text, DATE_FORMATS[self.date_format])
        if day is None:
            raise BadValue(f"is not a date in the {self.date_format} format")
        if not 2000 <= day.year <= 2100:
            raise BadValue("has a year that cannot be right")
        return day

    def period(self, cell: Cell) -> date:
        if cell.kind == "date":
            return date.fromisoformat(cell.text).replace(day=1)
        months = [month for pattern in PERIOD_FORMATS if (month := parsed(cell.text, pattern))]
        if not months:
            raise BadValue("is not a month and year")
        return months[0]

    def gstin(self, cell: Cell) -> str:
        gstin = cell.text.upper().replace(" ", "")
        if not GSTIN.fullmatch(gstin):
            raise BadValue("is not a valid GSTIN")
        if gstin[:2] not in self.states:
            raise BadValue("starts with an unknown State code")
        return gstin

    def state(self, cell: Cell) -> str:
        text = cell.text.lower()
        code = self.codes.get(text) or re.split(r"\s*-\s*", text)[0].zfill(2)
        if code not in self.states:
            raise BadValue("is not a known State")
        return code

    def flag(self, cell: Cell) -> bool:
        text = cell.text.lower()
        if text not in YES | NO:
            raise BadValue("is not yes or no")
        return text in YES


def plain_digits(digits: str, style: str) -> str:
    if style == "european":
        return digits.replace(".", "").replace(",", ".")
    return digits.replace(",", "")


def parsed(text: str, pattern: str) -> date | None:
    try:
        return datetime.strptime(text, pattern).date()
    except ValueError:
        return None
