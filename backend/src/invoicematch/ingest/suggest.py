from collections.abc import Iterable
from dataclasses import dataclass

from invoicematch.ingest.cells import Cell
from invoicematch.ingest.files import Sheet
from invoicematch.ingest.headers import HeaderBook
from invoicematch.ingest.schema import SCHEMA, Field
from invoicematch.ingest.values import DATE_FORMATS, DECIMAL_PLACES, NUMBER_FORMATS, BadValue, ValueReader

ROWS_TO_CHECK = 50
SHARE_THAT_MUST_FIT = 80
MAY_BE_EMPTY = ("flag", "optional_text")
FITS = {
    "date": "the values are dates",
    "period": "the values are months",
    "gstin": "the values are GSTINs",
    "state": "the values are States",
    "flag": "the values are yes or no",
    "money": "the values are numbers",
    "price": "the values are numbers",
    "quantity": "the values are numbers",
    "rate": "the values are percentages",
}


@dataclass(frozen=True)
class Choice:
    column: str | None
    source: str
    reason: str


@dataclass(frozen=True)
class FormatChoice:
    name: str | None
    reason: str


Choices = dict[str, Choice]


class Columns:
    def __init__(self, sheet: Sheet, states: dict[str, str]):
        self.headers = sheet.headers
        self.states = states
        self.cells = {
            header: [row.cells[place] for row in sheet.rows if row.cells[place].text]
            for place, header in enumerate(sheet.headers)
        }

    def fits(self, header: str, field: Field) -> bool:
        cells = self.cells[header][:ROWS_TO_CHECK]
        if not cells:
            return not field.required or field.kind in MAY_BE_EMPTY
        readers = readers_for(field.kind, self.states)
        return any(self.fits_reader(cells, field.kind, reader) for reader in readers)

    def fits_reader(self, cells: list[Cell], kind: str, reader: ValueReader) -> bool:
        readable = sum(is_plausible(read(reader, cell, kind), kind) for cell in cells)
        return readable * 100 >= len(cells) * SHARE_THAT_MUST_FIT


def readers_for(kind: str, states: dict[str, str]) -> list[ValueReader]:
    first_date, first_number = next(iter(DATE_FORMATS)), next(iter(NUMBER_FORMATS))
    if kind == "date":
        return [ValueReader(name, first_number, states) for name in DATE_FORMATS]
    if kind in DECIMAL_PLACES:
        return [ValueReader(first_date, name, states) for name in NUMBER_FORMATS]
    return [ValueReader(first_date, first_number, states)]


def read(reader: ValueReader, cell: Cell, kind: str) -> object:
    try:
        return reader.read(cell, kind)
    except BadValue:
        return None


def is_plausible(value: object, kind: str) -> bool:
    return value is not None and (kind != "rate" or 0 <= value <= 100)


def suggest_by_rules(kind: str, columns: Columns, book: HeaderBook) -> Choices:
    named = {name: [] for name in SCHEMA[kind]}
    for header in columns.headers:
        for name in book.fields_for(kind, header):
            named[name].append(header)
    return {name: choice_by_rules(SCHEMA[kind][name], headers, columns) for name, headers in named.items()}


def choice_by_rules(field: Field, headers: list[str], columns: Columns) -> Choice:
    fitting = [header for header in headers if columns.fits(header, field)]
    if len(fitting) == 1:
        checked = f", and {FITS[field.kind]}" if field.kind in FITS and columns.cells[fitting[0]] else ""
        return Choice(fitting[0], "rules", f"The header is a known name for {field.label}{checked}.")
    if fitting:
        return Choice(None, "none", f"Several columns could be this: {', '.join(fitting)}.")
    if headers:
        return Choice(None, "none", f"{', '.join(headers)} has the right name, but its values do not fit.")
    return Choice(None, "none", "No column was recognised.")


def suggest_date_format(kind: str, choices: Choices, columns: Columns) -> FormatChoice:
    cells = chosen_cells(kind, choices, columns, ("date",))
    if not cells and is_open(kind, choices, ("date",)):
        return FormatChoice(None, "No date column was recognised, so please choose the format.")
    if all(cell.kind == "date" for _, cell in cells):
        return FormatChoice(next(iter(DATE_FORMATS)), "The dates are real dates, so any format works.")
    first_number = next(iter(NUMBER_FORMATS))
    readers = {name: ValueReader(name, first_number, columns.states) for name in DATE_FORMATS}
    return best_format(readers, cells, "date")


def suggest_number_format(kind: str, choices: Choices, columns: Columns) -> FormatChoice:
    cells = chosen_cells(kind, choices, columns, tuple(DECIMAL_PLACES))
    if not cells and is_open(kind, choices, tuple(DECIMAL_PLACES)):
        return FormatChoice(None, "No number column was recognised, so please choose the format.")
    if all(cell.kind == "number" for _, cell in cells):
        return FormatChoice(next(iter(NUMBER_FORMATS)), "The numbers are real numbers, so any format works.")
    first_date = next(iter(DATE_FORMATS))
    readers = {name: ValueReader(first_date, name, columns.states) for name in NUMBER_FORMATS}
    return best_format(readers, cells, "number")


def is_open(kind: str, choices: Choices, kinds: Iterable[str]) -> bool:
    fields = [(SCHEMA[kind][name], choice) for name, choice in choices.items()]
    return any(field.required and field.kind in kinds and not choice.column for field, choice in fields)


def chosen_cells(
    kind: str, choices: Choices, columns: Columns, kinds: Iterable[str]
) -> list[tuple[str, Cell]]:
    return [
        (SCHEMA[kind][name].kind, cell)
        for name, choice in choices.items()
        if choice.column and SCHEMA[kind][name].kind in kinds
        for cell in columns.cells[choice.column]
    ]


def best_format(readers: dict[str, ValueReader], cells: list[tuple[str, Cell]], what: str) -> FormatChoice:
    values = {name: [read(reader, cell, kind) for kind, cell in cells] for name, reader in readers.items()}
    unreadable = {name: found.count(None) for name, found in values.items()}
    fewest = min(unreadable.values())
    if (len(cells) - fewest) * 100 < len(cells) * SHARE_THAT_MUST_FIT:
        return FormatChoice(None, f"No known {what} format fits these values.")
    best = [name for name in readers if unreadable[name] == fewest]
    if any(values[name] != values[best[0]] for name in best):
        return FormatChoice(None, f"The values can be read in more than one way: {', '.join(best)}.")
    if fewest:
        return FormatChoice(best[0], f"It fits all but {fewest} of {len(cells)} values.")
    return FormatChoice(best[0], f"It fits all {len(cells)} values.")
