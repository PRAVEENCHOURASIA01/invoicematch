from itertools import combinations

import pytest
from build import ROOT

from invoicematch.ingest.values import load_states
from invoicematch.llm.providers import LlmFailed
from invoicematch.llm.writing import faults_in, write
from invoicematch.wording.templates import PLACEHOLDER, Mismatch, load_wording

WORDING = load_wording(ROOT / "config" / "wording.toml", load_states(ROOT / "config" / "states.toml"))
PRICE = (
    "Item {a_item} was invoiced at {a_price} each. "
    "Order {a_order} agreed {a_agreed}, so it is {a_comparison}."
)
QUANTITY = "Order {b_order} is for {b_ordered}, {b_received} arrived and {b_before} were billed before."
FILING = "Invoice {c_number} is not in GSTR-2B."
MISMATCH = Mismatch(
    "PRICE_OVER_LIMIT",
    {"item_code": "A", "invoiced_price": "260", "agreed_price": "250", "order_number": "PO-1"},
)
GOOD = (
    "Item {a_item_code} was invoiced at {a_invoiced_price} each, but order {a_order_number} "
    "agreed {a_agreed_price}, so the invoice price is {a_comparison}."
)


class Script:
    model = "script"

    def __init__(self, answer: object):
        self.answer = answer
        self.seen = ""

    def ask(self, instructions: str, data: str, schema: dict) -> object:
        self.seen = instructions + data
        return self.answer


def faults(text: str, *statements: str) -> str:
    return " | ".join(faults_in(text, statements, WORDING.linking_words))


@pytest.mark.parametrize(
    "text",
    [
        "Item {a_item} was invoiced at {a_price} each, but order {a_order} agreed {a_agreed}, "
        "so it is {a_comparison}.",
        "Order {a_order} agreed {a_agreed}. However, item {a_item} was invoiced at {a_price} each, "
        "so it is {a_comparison}.",
    ],
)
def test_joining_the_statements_is_allowed(text):
    assert faults(text, PRICE) == ""


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        (PRICE.replace("agreed", "matches the agreed"), "added words of its own: matches"),
        (PRICE + " The difference is 10.", "added words of its own: 10, difference"),
        (PRICE + " It was approved.", "added words of its own: approved"),
        (PRICE + " Please pay ten.", "added words of its own: pay, ten"),
        (PRICE.replace("{a_agreed}", "₹250"), "left out: a_agreed"),
        (PRICE + " {a_secret}", "unknown placeholders: a_secret"),
        (PRICE + " https://item.order", "markup, a link"),
        (PRICE.replace("so it is", "so it is not"), "added or dropped a word such as not"),
        (
            PRICE.replace("{a_price}", "{x}").replace("{a_agreed}", "{a_price}").replace("{x}", "{a_agreed}"),
            "moved a value away from its own words: a_agreed, a_price",
        ),
    ],
)
def test_changed_meaning_is_refused(text, fault):
    assert fault in faults(text, PRICE)


def test_swapped_quantities_are_refused():
    swapped = QUANTITY.replace("{b_received}", "{x}").replace("{b_ordered}", "{b_received}")
    assert "moved a value" in faults(swapped.replace("{x}", "{b_ordered}"), QUANTITY)


def test_dropping_not_is_refused_and_form_names_are_not_numbers():
    assert faults(FILING, FILING) == ""
    assert "such as not" in faults("Invoice {c_number} is in GSTR-2B.", FILING)
    assert "gstr-2b" in faults(FILING, FILING.replace("GSTR-2B", "it"))


def test_real_values_never_reach_the_llm_and_code_fills_them_in():
    script = Script({"text": GOOD})
    text = write("explanation", [MISMATCH], WORDING, script)
    assert text.startswith("Item A was invoiced at ₹260.00 each, but order PO-1 agreed ₹250.00")
    assert not [value for value in ("260", "250", "PO-1") if value in script.seen]


@pytest.mark.parametrize(
    "answer",
    [None, [], {}, {"text": 5}, {"text": "short"}, {"text": GOOD, "approve": True}, {"text": "x" * 1501}],
)
def test_answers_outside_the_schema_are_refused(answer):
    with pytest.raises(LlmFailed, match="did not follow the schema"):
        write("explanation", [MISMATCH], WORDING, Script(answer))


def test_long_cases_use_the_standard_text():
    with pytest.raises(LlmFailed, match="too many mismatches"):
        write("explanation", [MISMATCH] * 5, WORDING, Script({"text": GOOD}))


def swapped_pairs() -> list[tuple[str, str, str]]:
    templates = [text for texts in WORDING.rules.values() for text in texts.values()]
    return [
        (template, first, second)
        for template in templates
        for first, second in combinations(sorted(set(PLACEHOLDER.findall(template))), 2)
    ]


@pytest.mark.parametrize(("template", "first", "second"), swapped_pairs())
def test_swapping_any_two_values_in_any_text_is_refused(template, first, second):
    swap = {first: second, second: first}
    text = PLACEHOLDER.sub(lambda found: f"{{{swap.get(found[1], found[1])}}}", template)
    assert "moved a value" in faults(text, template)
