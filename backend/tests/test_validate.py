import pytest
from build import ROOT, RULES
from office import OVERPRICED, row, to_csv

from invoicematch.ingest.files import load_file_limits, read_sheet
from invoicematch.ingest.mapping import Mapping, check_mapping
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.validate import check_sheet
from invoicematch.ingest.values import load_states
from invoicematch.problems import Problem

LIMITS = load_file_limits(ROOT / "config" / "limits.toml")
STATES = load_states(ROOT / "config" / "states.toml")


def check(kind, *rows, loaded=()):
    sheet = read_sheet("a.csv", to_csv(list(rows)), LIMITS)
    mapping = Mapping({header: header for header in sheet.headers}, "DD/MM/YYYY", "plain")
    checked = check_sheet(kind, sheet, mapping, STATES, RULES, loaded)
    return [[issue.code for issue in found.issues] for found in checked], [found.usable for found in checked]


@pytest.mark.parametrize("kind", SCHEMA)
def test_good_rows_have_no_issues(kind):
    assert check(kind, row(kind)) == ([[]], [True])


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"invoice_date": "2026-06-10"}, "BAD_VALUE"),
        ({"invoice_number": ""}, "MISSING_VALUE"),
        ({"supplier_gstin": "27ABC"}, "BAD_VALUE"),
        ({"quantity": "-5"}, "QUANTITY_NOT_POSITIVE"),
        ({"invoice_number": "//"}, "BAD_VALUE"),
    ],
)
def test_rows_that_cannot_be_used(changes, code):
    codes, usable = check("invoice", row("invoice", **changes))
    assert code in codes[0]
    assert usable == [False]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"taxable_value": "24000.00"}, "LINE_VALUE_DIFFERS"),
        ({"cgst": "2000.00"}, "TAX_DIFFERS"),
        ({"invoice_total": "30000.00"}, "TOTAL_DIFFERS"),
        ({"invoice_number": "inv 001"}, "UNUSUAL_INVOICE_NUMBER"),
    ],
)
def test_warnings_keep_the_row_so_the_engine_can_judge_it(changes, code):
    codes, usable = check("invoice", row("invoice", **changes))
    assert code in codes[0]
    assert usable == [True]


def test_missing_order_number_is_not_a_data_error():
    assert check("invoice", row("invoice", po_number="")) == ([[]], [True])


def test_one_bad_line_sets_the_whole_invoice_aside():
    codes, usable = check(
        "invoice",
        row("invoice", invoice_total="59000.00"),
        row("invoice", invoice_total="59000.00", item_code="B", quantity="many"),
        row("invoice", entry_number="V-2"),
    )
    assert codes[0] == ["OTHER_LINE_HAS_A_PROBLEM"]
    assert usable == [False, False, True]


def test_lines_of_one_invoice_must_agree():
    codes, usable = check("invoice", row("invoice"), row("invoice", supplier_gstin="29ZZZBB0000B1Z5"))
    assert "LINES_DISAGREE" in codes[0]
    assert usable == [False, False]


def test_damaged_receipt_makes_the_quantity_of_that_item_uncertain():
    codes, usable = check(
        "goods_receipt",
        row("goods_receipt"),
        row("goods_receipt", grn_number="GRN-2", quantity="(20)"),
        row("goods_receipt", item_code="B"),
    )
    assert codes[0] == ["RECEIPTS_UNCERTAIN"]
    assert usable == [False, False, True]


def test_returned_goods_are_allowed():
    assert check("goods_receipt", row("goods_receipt", quantity="-20"))[1] == [True]


@pytest.mark.parametrize(("document_type", "usable"), [("Invoice", True), ("", True), ("Credit Note", False)])
def test_credit_note_never_counts_as_a_filed_invoice(document_type, usable):
    assert check("gstr2b", row("gstr2b", document_type=document_type))[1] == [usable]


def test_document_from_another_file_is_refused():
    codes, usable = check("goods_receipt", row("goods_receipt"), loaded={("GRN-1",)})
    assert (codes, usable) == ([["ALREADY_LOADED"]], [False])


def test_worked_example_prices_are_consistent():
    assert check("invoice", row("invoice", **OVERPRICED))[0] == [[]]


HEADERS = tuple(row("goods_receipt"))


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"grn_number": "grn_number"}, "Choose a column for: Purchase order number, Item code"),
        ({"grn_number": "po_number", "po_number": "po_number"}, "Two columns are mapped"),
        ({"colour": "po_number"}, "no column named colour"),
        ({"grn_number": "approve_everything"}, "Unknown field"),
    ],
)
def test_mappings_that_are_refused(fields, message):
    with pytest.raises(Problem, match=message):
        check_mapping("goods_receipt", HEADERS, Mapping(fields, "DD/MM/YYYY", "plain"))
