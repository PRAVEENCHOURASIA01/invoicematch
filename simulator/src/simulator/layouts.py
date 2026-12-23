from dataclasses import dataclass

from simulator.formatting import Cell, formatters
from simulator.records import Dataset
from simulator.rows import ROW_BUILDERS, SCHEMA, Row, value_type
from simulator.settings import read_settings


@dataclass(frozen=True)
class Table:
    kind: str
    file_name: str
    title_rows: tuple[str, ...]
    headers: tuple[str, ...]
    rows: tuple[tuple[Cell, ...], ...]


def load_layout(name: str) -> dict:
    return read_settings(f"layouts/{name}")


def true_mapping(layout: dict, kind: str) -> dict[str, str | None]:
    return {
        column["header"]: column.get("source") if column.get("source") in SCHEMA[kind] else None
        for column in layout[kind]["columns"]
    }


def render_row(row: Row, kind: str, columns: list[dict], format_as: dict) -> tuple[Cell, ...]:
    return tuple(
        format_as[value_type(kind, column["source"])](row[column["source"]])
        if "source" in column
        else column["value"]
        for column in columns
    )


def render_table(dataset: Dataset, layout: dict, kind: str) -> Table:
    columns, format_as = layout[kind]["columns"], formatters(layout)
    return Table(
        kind=kind,
        file_name=f"{layout[kind]['file']}.{layout['file_type']}",
        title_rows=tuple(layout.get("title_rows", ())),
        headers=tuple(column["header"] for column in columns),
        rows=tuple(render_row(row, kind, columns, format_as) for row in ROW_BUILDERS[kind](dataset)),
    )


def render_tables(dataset: Dataset, layout: dict) -> list[Table]:
    return [render_table(dataset, layout, kind) for kind in SCHEMA]
