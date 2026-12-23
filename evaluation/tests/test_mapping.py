import tomllib

import pytest
from invoicematch.ingest.headers import load_header_book

from evaluation.mapping import ALL_NAMES, NAMES_HIDDEN, ColumnScore, hide_names, measure_layout, totals
from evaluation.paths import COLUMNS, SEEDS

LAYOUTS = tomllib.loads(SEEDS.read_text())["development"]["layouts"]


@pytest.fixture(scope="module")
def scores(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    return [s for name in LAYOUTS for s in measure_layout(name, 1, LAYOUTS, folder, None, [])]


def test_rules_know_every_development_layout(scores):
    assert totals(scores)[ALL_NAMES]["rules"]["accuracy"] == "1.0000"


def test_rules_never_choose_a_wrong_column_when_names_are_hidden(scores):
    found = totals(scores)[NAMES_HIDDEN]["rules"]
    assert found["left_open"] > 0
    assert found["wrong"] == 0


def test_hiding_removes_only_names_that_no_other_layout_uses():
    book = load_header_book(COLUMNS)
    hidden = hide_names(book, "sap_style", LAYOUTS)
    assert hidden.fields_for("invoice", "Tax Base Amount") == []
    assert hidden.fields_for("invoice", "Vendor GSTIN") == ["supplier_gstin"]


def test_verdicts():
    def verdict(expected: str, suggested: str) -> str:
        return ColumnScore("l", "k", "h", expected, "b", "m", suggested, "rules").verdict

    assert [verdict("a", "a"), verdict("", ""), verdict("a", ""), verdict("a", "b"), verdict("", "b")] == [
        "correct",
        "correct",
        "left_open",
        "wrong",
        "wrong",
    ]
