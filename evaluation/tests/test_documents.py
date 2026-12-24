import json
import re
import tomllib
from decimal import Decimal

import pytest

from evaluation.mapping import ALL_NAMES
from evaluation.paths import RESULTS, ROOT, SEEDS

REPORT = json.loads((RESULTS / "test" / "report.json").read_text())
MAPPING = json.loads((RESULTS / "test" / "mapping.json").read_text())
ENGINE, BASELINE = REPORT["totals"]["engine"], REPORT["totals"]["baseline"]
README = (ROOT / "README.md").read_text()
INTERVIEW = (ROOT / "docs" / "interview.md").read_text()
BEFORE_THE_LIKELY_COPY_RULE = "66.67%"


def percent(share: str) -> str:
    return f"{Decimal(share) * 100:.2f}%"


def rupees(amount: str) -> str:
    whole, paise = amount.split(".")
    start, end = whole[:-3], whole[-3:]
    groups = re.findall(r"\d{1,2}(?=(?:\d{2})*$)", start)
    return "₹" + ",".join([*groups, end]) + "." + paise


def result_row(name: str, read) -> str:
    return f"| {name} | {read(ENGINE)} | {read(BASELINE)} |"


def exception_row(name: str, scores: dict) -> str:
    words = name.replace("_", " ").replace("gstr2b", "GSTR-2B").capitalize().replace("gstr-2b", "GSTR-2B")
    return f"| {words} | {scores['real']} | {percent(scores['precision'])} | {percent(scores['recall'])} |"


def mapping_row(name: str, part: str) -> str:
    rules, helped = (MAPPING[part][ALL_NAMES][method] for method in ("rules", "rules_and_llm"))
    shares = f"{percent(rules['accuracy'])} | {percent(helped['accuracy'])}"
    return f"| {name} ({rules['columns']} columns) | {shares} |"


README_ROWS = [
    f"| **Bad invoices wrongly cleared** | **{ENGINE['wrongly_cleared']['count']}** "
    f"| {BASELINE['wrongly_cleared']['count']} |",
    result_row("Value of those invoices", lambda s: rupees(s["wrongly_cleared"]["invoice_value"])),
    result_row("Cleared automatically", lambda s: percent(s["cleared_automatically"]["share"])),
    result_row("Sent to a person", lambda s: percent(s["sent_to_review"]["share"])),
    result_row("GSTR-2B match precision", lambda s: percent(s["gstr2b_match"]["precision"])),
    result_row("GSTR-2B match recall", lambda s: percent(s["gstr2b_match"]["recall"])),
    f"| Order match precision | {percent(ENGINE['order_match']['precision'])} | none made |",
    f"| Order match recall | {percent(ENGINE['order_match']['recall'])} | none made |",
    *(exception_row(name, scores) for name, scores in ENGINE["exceptions"].items()),
    mapping_row("Two layouts never seen while building", "unseen_layouts"),
    mapping_row("All seven layouts", "totals"),
]


@pytest.mark.parametrize("row", README_ROWS)
def test_the_readme_shows_the_saved_results(row):
    assert row in README


def known_percentages() -> set[str]:
    shares = set(re.findall(r'"([01]\.\d{4})"', json.dumps([REPORT["totals"], MAPPING])))
    waiting = 1 - sum(Decimal(ENGINE[part]["share"]) for part in ("cleared_automatically", "sent_to_review"))
    return {percent(share) for share in shares | {str(waiting)}}


def test_no_document_has_a_percentage_that_was_not_measured():
    assert set(re.findall(r"\d+\.\d+%", README)) <= known_percentages()
    assert set(re.findall(r"\d+\.\d+%", INTERVIEW)) <= known_percentages() | {BEFORE_THE_LIKELY_COPY_RULE}


@pytest.mark.parametrize("text", [README, INTERVIEW], ids=["readme", "interview"])
def test_counts_in_the_text_are_the_saved_ones(text):
    trusting = REPORT["totals"]["gstr2b_any_number"]["wrongly_cleared"]["count"]
    assert f"{ENGINE['invoices']:,} simulated invoices" in " ".join(text.replace("\n>", "\n").split())
    assert f"In {ENGINE['reviewed_without_need']} good invoices" in text
    assert f"clear{'ed' if text is README else ''} {trusting} bad ones" in text
    assert rupees(BASELINE["wrongly_cleared"]["invoice_value"]) in text


def test_the_number_of_problems_seeds_and_layouts():
    split = tomllib.loads(SEEDS.read_text())["test"]
    assert f"{len(split['seeds'])} seeds" in README
    assert f"{len(split['layouts'])} export layouts" in README
    assert f"{ENGINE['invoices_with_a_real_problem']:,} of them" in README


def test_linked_files_exist():
    for text, folder in ((README, ROOT), (INTERVIEW, ROOT / "docs")):
        for link in re.findall(r"\]\((?!http)([^)#]+)\)", text):
            assert (folder / link).exists(), link
