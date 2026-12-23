import io
import zipfile
from datetime import date, datetime
from decimal import Decimal

import pytest
from build import ROOT
from openpyxl import Workbook

from invoicematch.ingest.cells import Cell, from_excel, from_json, to_json
from invoicematch.ingest.files import load_file_limits, read_sheet
from invoicematch.ingest.values import BadValue, ValueReader, load_states
from invoicematch.problems import Problem

LIMITS = load_file_limits(ROOT / "config" / "limits.toml")
STATES = load_states(ROOT / "config" / "states.toml")


def workbook(*rows) -> bytes:
    book, output = Workbook(), io.BytesIO()
    for found in rows:
        book.active.append(found)
    book.save(output)
    return output.getvalue()


def texts(sheet) -> list[list[str]]:
    return [[cell.text for cell in found.cells] for found in sheet.rows]


@pytest.mark.parametrize("delimiter", [",", ";", "|", "\t"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_delimiter_and_encoding_are_found(delimiter, encoding):
    text = "\n".join(delimiter.join(found) for found in (["Name", "Total", "Item"], ["Café", "1", "A"]))
    sheet = read_sheet("a.csv", text.encode(encoding), LIMITS)
    assert sheet.headers == ("Name", "Total", "Item")
    assert texts(sheet) == [["Café", "1", "A"]]


def test_decimal_commas_do_not_confuse_the_delimiter():
    content = b"Item;Price;Value\nA;1,50;3,00\nB;2,50;5,00\n"
    assert texts(read_sheet("a.csv", content, LIMITS)) == [["A", "1,50", "3,00"], ["B", "2,50", "5,00"]]


def test_title_rows_and_blank_rows_are_skipped_and_numbers_stay_true():
    sheet = read_sheet(
        "a.xlsx", workbook(["Company"], [], ["Item", "Qty", "Rate"], ["A", 1, 2.5], [], ["B", 2, 3]), LIMITS
    )
    assert sheet.headers == ("Item", "Qty", "Rate")
    assert [found.number for found in sheet.rows] == [4, 6]


def test_missing_and_repeated_headers_get_their_own_names():
    sheet = read_sheet("a.csv", b"Rate,,Rate\n1,2,3\n", LIMITS)
    assert sheet.headers == ("Rate", "Column 2", "Rate (2)")


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("a.csv", b"", "empty"),
        ("a.csv", b"A,B\n", "header row"),
        ("a.xls", b"x", "Only CSV and XLSX"),
        ("a.xlsx", b"not a zip", "not a readable XLSX"),
        ("a.csv", b"A,B\n1,\x00\n", "cannot be read"),
        ("a.csv", b"A,B\n1," + b"x" * 501, "longer than 500"),
        ("a.csv", b"A,B\n" + b"1,2\n" * 5001, "more than 5000 rows"),
        ("a.csv", b"1," * 61 + b"\n" + b"1," * 61, "more than 60 columns"),
        ("a.csv", b"x" * 2_000_001, "larger than 2 MB"),
    ],
)
def test_files_that_are_refused(name, content, message):
    with pytest.raises(Problem, match=message):
        read_sheet(name, content, LIMITS)


def replace_part(content: bytes, name: str, text: bytes) -> bytes:
    output = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(content)) as old,
        zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as new,
    ):
        for entry in old.namelist():
            new.writestr(entry, text if entry == name else old.read(entry))
    return output.getvalue()


def test_workbook_that_unpacks_to_a_huge_size_is_refused():
    bomb = replace_part(workbook(["A", "B"], [1, 2]), "docProps/app.xml", b" " * 21_000_000)
    assert len(bomb) < 100_000
    with pytest.raises(Problem, match="too large once unpacked"):
        read_sheet("a.xlsx", bomb, LIMITS)


def test_xml_that_expands_itself_is_refused():
    entities = b'<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]><x>&b;</x>'
    bomb = replace_part(workbook(["A", "B"], [1, 2]), "xl/workbook.xml", entities)
    with pytest.raises(Problem, match="not a readable XLSX"):
        read_sheet("a.xlsx", bomb, LIMITS)


def test_excel_numbers_keep_the_value_that_was_typed():
    assert from_excel(575.59) == Cell("575.59", "number")
    assert from_excel(0.1 + 0.2) == Cell("0.3", "number")
    assert from_excel(1e-05) == Cell("0.00001", "number")
    assert from_excel(datetime(2026, 8, 16)) == Cell("2026-08-16", "date")


@pytest.mark.parametrize("cell", [Cell("a"), Cell("1.5", "number"), Cell("2026-08-16", "date")])
def test_cells_survive_storage(cell):
    assert from_json(to_json(cell)) == cell


def read(text, kind, date_format="DD/MM/YYYY", number_format="plain", cell_kind="text"):
    return ValueReader(date_format, number_format, STATES).read(Cell(text, cell_kind), kind)


@pytest.mark.parametrize(
    ("text", "style", "expected"),
    [
        ("1234.50", "plain", "1234.50"),
        ("1,234,567.50", "western", "1234567.50"),
        ("12,34,567.50", "indian", "1234567.50"),
        ("1.234.567,50", "european", "1234567.50"),
        ("1234,5", "european", "1234.5"),
        ("-12.00", "plain", "-12"),
    ],
)
def test_number_formats(text, style, expected):
    assert read(text, "money", number_format=style) == Decimal(expected)


@pytest.mark.parametrize(
    ("text", "style"),
    [
        ("1,234.50", "plain"),
        ("12,34,567.50", "western"),
        ("1,234,567.50", "indian"),
        ("1234.50", "european"),
        ("1.23", "european"),
        ("1e5", "plain"),
        ("NaN", "plain"),
        ("Infinity", "plain"),
        ("₹100", "plain"),
        ("١٢٣", "plain"),
        ("10.005", "plain"),
        ("99999999999", "plain"),
    ],
)
def test_numbers_that_do_not_fit_the_format_are_refused(text, style):
    with pytest.raises(BadValue):
        read(text, "money", number_format=style)


def test_the_same_quantity_text_means_different_things():
    assert read("125,000", "quantity", number_format="european") == 125
    assert read("125,000", "quantity", number_format="western") == 125000


def test_real_excel_number_ignores_the_text_format():
    assert read("1.234", "quantity", number_format="european", cell_kind="number") == Decimal("1.234")


@pytest.mark.parametrize(
    ("text", "date_format", "expected"),
    [
        ("04/05/2026", "DD/MM/YYYY", date(2026, 5, 4)),
        ("04/05/2026", "MM/DD/YYYY", date(2026, 4, 5)),
        ("04-AUG-2026", "DD-MMM-YYYY", date(2026, 8, 4)),
        ("22-May-26", "DD-MMM-YY", date(2026, 5, 22)),
    ],
)
def test_dates(text, date_format, expected):
    assert read(text, "date", date_format) == expected


@pytest.mark.parametrize("text", ["31/02/2026", "2026-05-04", "13/13/2026", "01/01/0026", "soon"])
def test_bad_dates(text):
    with pytest.raises(BadValue):
        read(text, "date")


@pytest.mark.parametrize("text", ["05.2026", "05/2026", "2026-05", "May-26", "MAY-26", "May 2026", "052026"])
def test_periods(text):
    assert read(text, "period") == date(2026, 5, 1)


@pytest.mark.parametrize("text", ["27", "Maharashtra", "27-Maharashtra", "MAHARASHTRA"])
def test_states(text):
    assert read(text, "state") == "27"


def test_state_code_may_lose_its_zero_in_excel():
    assert read("7", "state", cell_kind="number") == "07"


@pytest.mark.parametrize("text", ["27ZZZAA0000A1Z", "27ZZ1A0000A1Z5", "00ZZZAA0000A1Z5", "27-ZZAA0000A1Z5"])
def test_bad_gstins(text):
    with pytest.raises(BadValue):
        read(text, "gstin")


@pytest.mark.parametrize("text", ["27ZZZAA0000A1Z5", "27ZZZA10000A1Z5", "27zzzaa0000a1z5"])
def test_gstins_built_on_a_pan_or_a_tan(text):
    assert read(text, "gstin") == text.upper()


def test_flags():
    assert [read(text, "flag") for text in ("X", "Yes", "Y", "", "No")] == [True, True, True, False, False]
    with pytest.raises(BadValue):
        read("maybe", "flag")
