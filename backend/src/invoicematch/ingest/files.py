import csv
import io
import tomllib
import zipfile
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from invoicematch.ingest.cells import EMPTY, Cell, from_excel
from invoicematch.problems import Problem

DELIMITERS = (",", ";", "|", "\t")
ROWS_SEARCHED_FOR_HEADERS = 20
BROKEN_WORKBOOK = (
    zipfile.BadZipFile,
    InvalidFileException,
    DefusedXmlException,
    ParseError,
    KeyError,
    ValueError,
    OSError,
)


@dataclass(frozen=True)
class FileLimits:
    max_bytes: int
    max_unpacked_bytes: int
    max_rows: int
    max_columns: int
    max_cell_characters: int


@dataclass(frozen=True)
class SheetRow:
    number: int
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Sheet:
    headers: tuple[str, ...]
    rows: tuple[SheetRow, ...]


def load_file_limits(path: Path) -> FileLimits:
    return FileLimits(**tomllib.loads(path.read_text(encoding="utf-8"))["file"])


def read_sheet(name: str, content: bytes, limits: FileLimits) -> Sheet:
    if len(content) > limits.max_bytes:
        raise Problem(f"The file is larger than {limits.max_bytes // 1_000_000} MB.")
    if not content.strip():
        raise Problem("The file is empty.")
    suffix = Path(name).suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise Problem("Only CSV and XLSX files can be read.")
    rows = csv_rows(content) if suffix == ".csv" else excel_rows(content, limits)
    return to_sheet(limited(rows, limits), limits)


def decode(content: bytes) -> str:
    marked_utf16 = content.startswith((b"\xff\xfe", b"\xfe\xff"))
    for encoding in ("utf-16",) if marked_utf16 else ("utf-8-sig", "cp1252"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text
    raise Problem("The text in this file cannot be read. Save it as CSV in UTF-8 and try again.")


def split_rows(text: str, delimiter: str) -> Iterator[list[str]]:
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    except csv.Error as error:
        raise Problem("This CSV file is damaged and cannot be read.") from error


def guess_delimiter(text: str) -> str:
    def regularity(delimiter: str) -> tuple[int, int]:
        widths = [len(row) for row in islice(split_rows(text, delimiter), ROWS_SEARCHED_FOR_HEADERS)]
        wide = Counter(width for width in widths if width > 1)
        if not wide:
            return 0, 0
        width, times = wide.most_common(1)[0]
        return times, width

    return max(DELIMITERS, key=regularity)


def csv_rows(content: bytes) -> Iterator[tuple[Cell, ...]]:
    text = decode(content)
    for row in split_rows(text, guess_delimiter(text)):
        yield tuple(Cell(value.strip()) for value in row)


def check_unpacked_size(content: bytes, limits: FileLimits) -> None:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > limits.max_unpacked_bytes:
            raise Problem("This workbook is too large once unpacked.")


def excel_rows(content: bytes, limits: FileLimits) -> Iterator[tuple[Cell, ...]]:
    try:
        check_unpacked_size(content, limits)
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            for row in book.worksheets[0].iter_rows(max_col=limits.max_columns + 1, values_only=True):
                yield tuple(from_excel(value) for value in row)
        finally:
            book.close()
    except BROKEN_WORKBOOK as error:
        raise Problem("This is not a readable XLSX workbook.") from error


def limited(rows: Iterable[tuple[Cell, ...]], limits: FileLimits) -> Iterator[SheetRow]:
    filled = 0
    for number, cells in enumerate(rows, start=1):
        if not any(cell.text for cell in cells):
            continue
        filled += 1
        if filled > limits.max_rows + ROWS_SEARCHED_FOR_HEADERS:
            raise too_many_rows(limits)
        check_cells(number, cells, limits)
        yield SheetRow(number, cells)


def too_many_rows(limits: FileLimits) -> Problem:
    return Problem(f"The file has more than {limits.max_rows} rows.")


def check_cells(number: int, cells: tuple[Cell, ...], limits: FileLimits) -> None:
    if any(cell.text for cell in cells[limits.max_columns :]):
        raise Problem(f"The file has more than {limits.max_columns} columns.")
    for cell in cells:
        if len(cell.text) > limits.max_cell_characters:
            raise Problem(f"Row {number} has a cell longer than {limits.max_cell_characters} characters.")
        if "\x00" in cell.text:
            raise Problem(f"Row {number} contains a character that cannot be stored.")


def filled_cells(row: SheetRow) -> int:
    return sum(bool(cell.text) for cell in row.cells)


def header_position(rows: list[SheetRow]) -> int:
    first = rows[:ROWS_SEARCHED_FOR_HEADERS]
    widest = max(map(filled_cells, first))
    return next(place for place, row in enumerate(first) if filled_cells(row) * 2 > widest)


def to_sheet(rows: Iterable[SheetRow], limits: FileLimits) -> Sheet:
    rows = list(rows)
    if len(rows) < 2:
        raise Problem("The file needs a header row and at least one row of data.")
    start = header_position(rows)
    data = rows[start + 1 :]
    if not data:
        raise Problem("The file has headers but no rows of data.")
    if len(data) > limits.max_rows:
        raise too_many_rows(limits)
    width = max(last_filled(row) for row in rows[start:])
    headers = unique_headers([cell.text for cell in padded(rows[start].cells, width)])
    return Sheet(headers, tuple(SheetRow(row.number, padded(row.cells, width)) for row in data))


def last_filled(row: SheetRow) -> int:
    return max(place for place, cell in enumerate(row.cells, start=1) if cell.text)


def padded(cells: tuple[Cell, ...], width: int) -> tuple[Cell, ...]:
    return (cells + (EMPTY,) * width)[:width]


def unique_headers(names: list[str]) -> tuple[str, ...]:
    headers: list[str] = []
    for place, name in enumerate(names, start=1):
        base = " ".join(name.split()) or f"Column {place}"
        header, copy = base, 1
        while header in headers:
            copy += 1
            header = f"{base} ({copy})"
        headers.append(header)
    return tuple(headers)
