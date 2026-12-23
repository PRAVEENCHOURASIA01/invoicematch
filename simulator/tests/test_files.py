import csv
import json
import os
import subprocess
import sys
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from simulator.clean_stories import CLEAN_STORIES
from simulator.dataset import build_dataset
from simulator.error_stories import ERROR_STORIES
from simulator.formatting import format_number
from simulator.layouts import load_layout, true_mapping
from simulator.rows import ROW_BUILDERS, SCHEMA
from simulator.settings import layout_names
from simulator.writers import write_dataset

SEED = 1


@pytest.fixture(scope="module")
def dataset():
    return build_dataset(SEED)


@pytest.fixture(scope="module")
def written(tmp_path_factory):
    output = tmp_path_factory.mktemp("data")
    for name in layout_names():
        write_dataset(SEED, name, output)
    return output


def read_table(path, layout):
    if path.suffix == ".csv":
        with path.open(newline="", encoding=layout["encoding"]) as file:
            rows = list(csv.reader(file, delimiter=layout["delimiter"]))
    else:
        rows = [list(row) for row in load_workbook(path, read_only=True).active.iter_rows(values_only=True)]
    start = len(layout.get("title_rows", ()))
    return rows[start], rows[start + 1 :]


def parse_number(text, layout):
    if not isinstance(text, str):
        return Decimal(str(text))
    if layout["number_style"] == "european":
        text = text.replace(".", "").replace(",", ".")
    return Decimal(text.replace(",", "").rstrip("%"))


def parse_date(value, layout):
    if isinstance(value, datetime):
        return value.date()
    return datetime.strptime(value, layout["date_format"]).date()


def test_there_are_enough_layouts(seed_plan):
    assert len(seed_plan["development"]["layouts"]) == 5
    assert set(seed_plan["test"]["layouts"]) == set(layout_names())
    assert len(set(layout_names()) - set(seed_plan["development"]["layouts"])) == 2


def test_development_and_test_seeds_do_not_overlap(seed_plan):
    assert not set(seed_plan["development"]["seeds"]) & set(seed_plan["test"]["seeds"])


@pytest.mark.parametrize("name", layout_names())
@pytest.mark.parametrize("kind", SCHEMA)
def test_each_layout_covers_every_field_once(name, kind):
    layout = load_layout(name)
    mapping = true_mapping(layout, kind)
    assert len(mapping) == len(layout[kind]["columns"])
    assert sorted(field for field in mapping.values() if field) == sorted(SCHEMA[kind])


@pytest.mark.parametrize("name", layout_names())
@pytest.mark.parametrize("kind", SCHEMA)
def test_files_read_back_to_the_same_values(written, dataset, name, kind):
    layout = load_layout(name)
    path = written / f"seed-{SEED}-{name}" / "files" / f"{layout[kind]['file']}.{layout['file_type']}"
    headers, rows = read_table(path, layout)
    fields = true_mapping(layout, kind)
    expected = ROW_BUILDERS[kind](dataset)
    assert len(rows) == len(expected)
    for row, original in zip(rows, expected, strict=True):
        for header, cell in zip(headers, row, strict=True):
            field = fields[header]
            value = original.get(field)
            if isinstance(value, Decimal):
                assert parse_number(cell, layout) == value
            elif isinstance(value, date) and SCHEMA[kind][field] == "date":
                assert parse_date(cell, layout) == value


def test_answers_stay_out_of_the_uploaded_files(written):
    secrets = [*CLEAN_STORIES, *ERROR_STORIES, "cleared", "needs_review", "mismatch"]
    for folder in written.iterdir():
        assert sorted(path.name for path in folder.iterdir()) == ["answers", "files"]
        layout = load_layout(folder.name.split("-", 2)[2])
        assert len(list((folder / "files").iterdir())) == len(SCHEMA)
        for path in (folder / "files").iterdir():
            text = json.dumps(read_table(path, layout), default=str).lower()
            assert not [secret for secret in secrets if secret in text]


def test_same_seed_gives_the_same_content_in_a_new_process(tmp_path):
    command = [sys.executable, "-m", "simulator", "--seed", "3", "--layout", "zoho_style", "--output"]
    runs = [
        subprocess.Popen(
            [*command, str(tmp_path / salt)],
            env=os.environ | {"PYTHONHASHSEED": salt},
            stdout=subprocess.PIPE,
        )
        for salt in ("1", "2")
    ]
    first, second = (json.loads(run.communicate()[0]) for run in runs)
    assert first == second
    names = [path.relative_to(tmp_path / "1") for path in (tmp_path / "1").rglob("*") if path.is_file()]
    assert len(names) == 7
    assert all((tmp_path / "1" / n).read_bytes() == (tmp_path / "2" / n).read_bytes() for n in names)


def test_different_seeds_give_different_content(tmp_path):
    hashes = {write_dataset(seed, "zoho_style", tmp_path)["content_hash"] for seed in (1, 2, 3)}
    assert len(hashes) == 3


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        ("plain", "12345678.50"),
        ("western", "12,345,678.50"),
        ("indian", "1,23,45,678.50"),
        ("european", "12.345.678,50"),
    ],
)
def test_number_styles(style, expected):
    assert format_number(Decimal("12345678.5"), style, 2) == expected
