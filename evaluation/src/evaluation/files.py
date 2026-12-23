from pathlib import Path

from invoicematch.engine.models import Rules
from invoicematch.ingest.files import load_file_limits, read_sheet
from invoicematch.ingest.mapping import Mapping, check_mapping
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.validate import CheckedRow, Record, check_sheet
from invoicematch.ingest.values import DATE_FORMATS, load_states
from simulator.layouts import load_layout, true_mapping

from evaluation.paths import LIMITS, STATES

Rows = list[tuple[str, Record]]


def mapping_for(layout: dict, kind: str) -> Mapping:
    labels = {pattern: label for label, pattern in DATE_FORMATS.items()}
    fields = {
        header: field if field in SCHEMA[kind] else None
        for header, field in true_mapping(layout, kind).items()
    }
    return Mapping(fields, labels[layout["date_format"]], layout["number_style"])


def check_file(folder: Path, layout: dict, kind: str, rules: Rules) -> list[CheckedRow]:
    path = folder / f"{layout[kind]['file']}.{layout['file_type']}"
    sheet = read_sheet(path.name, path.read_bytes(), load_file_limits(LIMITS))
    mapping = mapping_for(layout, kind)
    check_mapping(kind, sheet.headers, mapping)
    return check_sheet(kind, sheet, mapping, load_states(STATES), rules)


def usable_rows(kind: str, checked: list[CheckedRow]) -> Rows:
    if set_aside := [row for row in checked if not row.usable]:
        raise ValueError(f"{len(set_aside)} {kind} rows were set aside: {set_aside[0]}")
    return [(f"{kind}:{row.number}", row.record) for row in checked]


def read_files(folder: Path, layout_name: str, rules: Rules) -> dict[str, Rows]:
    layout = load_layout(layout_name)
    return {kind: usable_rows(kind, check_file(folder, layout, kind, rules)) for kind in SCHEMA}
