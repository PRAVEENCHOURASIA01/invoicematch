import csv
import json
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from openpyxl import Workbook

from simulator.dataset import build_dataset
from simulator.layouts import Table, load_layout, render_tables, true_mapping
from simulator.records import AnsweredInvoice, Dataset
from simulator.rows import SCHEMA


def write_csv(path: Path, table: Table, layout: dict) -> None:
    with path.open("w", newline="", encoding=layout["encoding"]) as file:
        writer = csv.writer(file, delimiter=layout["delimiter"])
        writer.writerows([title] for title in table.title_rows)
        writer.writerow(table.headers)
        writer.writerows(table.rows)


def write_xlsx(path: Path, table: Table) -> None:
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Export")
    for title in table.title_rows:
        sheet.append([title])
    sheet.append(table.headers)
    for row in table.rows:
        sheet.append(row)
    book.save(path)


def write_table(folder: Path, table: Table, layout: dict) -> None:
    path = folder / table.file_name
    if layout["file_type"] == "csv":
        write_csv(path, table, layout)
    else:
        write_xlsx(path, table)


def content_hash(tables: list[Table]) -> str:
    content = [[table.kind, table.headers, table.rows] for table in tables]
    return sha256(json.dumps(content, default=str).encode()).hexdigest()


def answer_entry(entry: AnsweredInvoice) -> dict:
    return {
        "entry_number": entry.invoice.entry_number,
        "story": entry.story,
        "outcome": entry.answer.outcome,
        "exceptions": list(entry.answer.exceptions),
        "order_number": entry.answer.order_number,
        "filed_number": entry.filed_number,
        "invoice_total": str(entry.invoice.total),
        "overpayment": str(entry.answer.overpayment),
        "credit_at_risk": str(entry.answer.credit_at_risk),
    }


def write_json(path: Path, content: dict | list) -> None:
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")


def summary(dataset: Dataset, layout_name: str, tables: list[Table]) -> dict:
    outcomes = Counter(entry.answer.outcome for entry in dataset.invoices)
    return {
        "seed": dataset.seed,
        "layout": layout_name,
        "gstr2b_period": dataset.period_start.strftime("%Y-%m"),
        "invoices": len(dataset.invoices),
        "outcomes": dict(sorted(outcomes.items())),
        "invoice_value": str(sum((entry.invoice.total for entry in dataset.invoices), Decimal(0))),
        "content_hash": content_hash(tables),
    }


def write_dataset(seed: int, layout_name: str, output: Path) -> dict:
    dataset, layout = build_dataset(seed), load_layout(layout_name)
    tables = render_tables(dataset, layout)
    folder = output / f"seed-{seed}-{layout_name}"
    files, answers = folder / "files", folder / "answers"
    files.mkdir(parents=True, exist_ok=True)
    answers.mkdir(parents=True, exist_ok=True)
    for table in tables:
        write_table(files, table, layout)
    write_json(answers / "invoices.json", [answer_entry(entry) for entry in dataset.invoices])
    write_json(answers / "mappings.json", {kind: true_mapping(layout, kind) for kind in SCHEMA})
    result = summary(dataset, layout_name, tables)
    write_json(answers / "summary.json", result)
    return result
