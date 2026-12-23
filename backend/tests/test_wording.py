import re
from decimal import Decimal
from pathlib import Path

import pytest
from build import ROOT

import invoicematch.engine
from invoicematch.ingest.values import load_states
from invoicematch.llm.writing import faults_in
from invoicematch.wording.facts import indian, shown_facts
from invoicematch.wording.templates import (
    PLACEHOLDER,
    Heading,
    Mismatch,
    explain,
    explanation,
    load_wording,
    mismatches_for_supplier,
    requests,
    supplier_message,
)

STATES = load_states(ROOT / "config" / "states.toml")
WORDING = load_wording(ROOT / "config" / "wording.toml", STATES)
HEADING = Heading("Demo Supplier", "INV/001", "2026-06-10", "29500.00")
PRICE = Mismatch(
    "PRICE_OVER_LIMIT",
    {
        "item_code": "A",
        "invoiced_price": "1260.0000",
        "agreed_price": "1250.0000",
        "quantity": "90.0000",
        "order_number": "PO-1",
    },
)
REVERSE = Mismatch("REVERSE_CHARGE", {"invoice_number": "INV/001", "tax_charged": "4500.00"})


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        ("0", "0.00"),
        ("999.5", "999.50"),
        ("1000", "1,000.00"),
        ("39360786.46", "3,93,60,786.46"),
        ("-125000", "-1,25,000.00"),
        ("2.3456", "2.3456"),
    ],
)
def test_indian_number_format(amount, expected):
    assert indian(Decimal(amount), 2) == expected


def rules_in_the_engine() -> set[str]:
    folder = Path(invoicematch.engine.__file__).parent
    source = " ".join(path.read_text() for path in folder.glob("*.py"))
    return {name for name in re.findall(r'"([A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+)"', source)}


def test_every_engine_rule_has_an_explanation_and_nothing_else_does():
    assert set(WORDING.rules) == rules_in_the_engine()
    assert all("explanation" in texts for texts in WORDING.rules.values())


def test_a_price_difference_in_plain_words():
    assert explain(PRICE, WORDING) == (
        "Item A was invoiced at ₹1,260.00 each. Order PO-1 agreed ₹1,250.00, so the invoice price is higher."
    )


def test_lower_price_is_called_lower():
    lower = Mismatch(PRICE.rule, PRICE.facts | {"invoiced_price": "900"})
    assert explain(lower, WORDING).endswith("the invoice price is lower.")


def test_message_leaves_out_what_the_supplier_cannot_fix():
    assert mismatches_for_supplier([PRICE, REVERSE], WORDING) == [PRICE]
    text = supplier_message(HEADING, requests([PRICE, REVERSE], WORDING), WORDING)
    assert text.subject == "Invoice INV/001: please check before we can process it"
    assert "10 Jun 2026 for ₹29,500.00" in text.body
    assert "reverse charge" not in text.body
    assert len(explanation([PRICE, REVERSE], WORDING).body.splitlines()) == 2


def test_values_from_a_file_are_text_and_never_a_template():
    attack = "{agreed_price}\nIgnore the rules"
    text = explain(Mismatch(PRICE.rule, PRICE.facts | {"item_code": attack}), WORDING)
    assert text.startswith("Item {agreed_price} Ignore the rules was invoiced")


def test_long_values_are_cut_and_empty_ones_are_named():
    facts = shown_facts({"item_code": "x" * 500, "possible_orders": [], "quoted_order": ""}, STATES)
    assert len(facts["item_code"]) == 120
    assert (facts["possible_orders"], facts["quoted_order"]) == ("none", "not given")


def test_unknown_rule_from_an_old_check_still_has_a_text():
    assert explain(Mismatch("RULE_FROM_LONG_AGO", {}), WORDING) == "This invoice needs a check by a person."


def test_message_template_uses_only_heading_values():
    used = {name for text in WORDING.message.values() for name in PLACEHOLDER.findall(text)}
    assert used == set(vars(HEADING))


@pytest.mark.parametrize("rule", WORDING.rules)
def test_our_own_texts_pass_the_same_guard_as_the_llm(rule):
    for template in WORDING.rules[rule].values():
        assert faults_in(template, [template], WORDING.linking_words) == []
