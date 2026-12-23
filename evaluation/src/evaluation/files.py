import csv
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from simulator.layouts import load_layout, true_mapping
from simulator.rows import SCHEMA
from simulator.settings import read_settings

Row = dict[str, object]


def raw_rows(path: Path, layout: dict) -> list[list]:
    if path.suffix == ".csv":
        with path.open(newline="", encoding=layout["encoding"]) as file:
            return list(csv.reader(file, delimiter=layout["delimiter"]))
    sheet = load_workbook(path, read_only=True).active
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def parse_number(cell: object, layout: dict) -> Decimal:
    if not isinstance(cell, str):
        return Decimal(str(cell))
    if layout["number_style"] == "european":
        cell = cell.replace(".", "").replace(",", ".")
    return Decimal(cell.replace(",", "").rstrip("%"))


def parse_date(cell: object, pattern: str) -> date:
    return cell.date() if isinstance(cell, datetime) else datetime.strptime(cell, pattern).date()


def parse_state(cell: object) -> str:
    codes = {name: code for code, name in read_settings("states").items()}
    return codes.get(cell) or str(cell)[:2]


def parse_cell(cell: object, kind: str, layout: dict) -> object:
    if kind in ("money", "quantity", "rate", "integer"):
        return parse_number(cell, layout)
    if kind == "date":
        return parse_date(cell, layout["date_format"])
    if kind == "period":
        return parse_date(cell, layout["period_format"])
    if kind == "state":
        return parse_state(cell)
    if kind == "flag":
        return ("" if cell is None else str(cell)) == layout["flags"][0]
    return "" if cell is None else str(cell)


def read_kind(folder: Path, layout: dict, kind: str) -> Iterator[Row]:
    rows = raw_rows(folder / f"{layout[kind]['file']}.{layout['file_type']}", layout)
    start = len(layout.get("title_rows", ()))
    fields = [true_mapping(layout, kind)[header] for header in rows[start]]
    for place, row in enumerate(rows[start + 1 :], start=start + 2):
        cells = zip(fields, row, strict=True)
        values = {field: parse_cell(cell, SCHEMA[kind][field], layout) for field, cell in cells if field}
        yield {"row_id": f"{kind}:{place}", **values}


def read_files(folder: Path, layout_name: str) -> dict[str, list[Row]]:
    layout = load_layout(layout_name)
    return {kind: list(read_kind(folder, layout, kind)) for kind in SCHEMA}
