import json
import shutil
import tomllib
from decimal import Decimal

import pytest
from invoicematch.engine.reconcile import reconcile
from invoicematch.ingest.documents import to_documents
from invoicematch.rules_file import load_rules
from simulator.writers import write_dataset

from evaluation.files import read_files
from evaluation.paths import RULES, SEEDS
from evaluation.report import build_report, save
from evaluation.run import pair_seeds, run_dataset
from evaluation.scoring import score

SPLITS = tomllib.loads(SEEDS.read_text())
LAYOUTS = SPLITS["development"]["layouts"]
RULE_VALUES = load_rules(RULES)


@pytest.fixture(scope="module")
def scored(tmp_path_factory):
    return run_dataset(1, "sap_style", tmp_path_factory.mktemp("data"), RULE_VALUES)


def test_every_layout_gives_the_engine_the_same_facts(tmp_path):
    decisions = []
    for layout in LAYOUTS:
        write_dataset(1, layout, tmp_path)
        files = read_files(tmp_path / f"seed-1-{layout}" / "files", layout, RULE_VALUES)
        for kind, rows in files.items():
            files[kind] = [(f"{kind}:{place}", record) for place, (_, record) in enumerate(rows)]
        decisions.append(reconcile(to_documents(files), RULE_VALUES))
    assert all(decision == decisions[0] for decision in decisions)


def test_uploaded_files_are_enough_without_the_answers(tmp_path):
    write_dataset(1, "zoho_style", tmp_path / "all")
    alone = tmp_path / "files-only"
    shutil.copytree(tmp_path / "all" / "seed-1-zoho_style" / "files", alone)
    documents = to_documents(read_files(alone, "zoho_style", RULE_VALUES))
    assert len(reconcile(documents, RULE_VALUES)) == len(documents.invoices) > 200


def test_engine_never_clears_a_bad_invoice_in_this_dataset(scored):
    result = score(scored["engine"])
    assert result["invoices_with_a_real_problem"] > 50
    assert result["wrongly_cleared"]["count"] == result["wrongly_left_waiting"]["count"] == 0
    assert result["cleared_too_early"] == 0


def test_baseline_is_worse_so_the_comparison_means_something(scored):
    assert score(scored["baseline"])["wrongly_cleared"]["count"] > 20


def test_trusting_equal_amounts_without_the_number_is_dangerous(scored):
    assert score(scored["gstr2b_any_number"])["wrongly_cleared"]["count"] > 0


def test_seeds_are_paired_with_every_layout_in_turn():
    assert pair_seeds({"seeds": [5, 6, 7], "layouts": ["a", "b"]}) == [(5, "a"), (6, "b"), (7, "a")]
    for split in SPLITS.values():
        assert {layout for _, layout in pair_seeds(split)} == set(split["layouts"])


def test_saved_result_is_the_same_every_time(scored, tmp_path):
    report = build_report({"split": "development"}, RULE_VALUES, scored)
    for name in ("first", "second"):
        save(tmp_path / name, report, scored)
    for path in (tmp_path / "first").iterdir():
        assert path.read_bytes() == (tmp_path / "second" / path.name).read_bytes()
    saved = json.loads((tmp_path / "first" / "report.json").read_text(), parse_float=Decimal)
    assert saved["totals"]["engine"]["invoices"] == len(scored["engine"])


@pytest.mark.parametrize(
    "check",
    [
        "check_order_link",
        "check_receipts",
        "check_prices",
        "check_quantities",
        "check_rates_against_order",
        "check_invoice_itself",
        "check_filing",
    ],
)
def test_switching_off_any_check_lets_bad_invoices_through(check, monkeypatch, tmp_path):
    monkeypatch.setattr(f"invoicematch.engine.reconcile.{check}", lambda *arguments: [])
    result = score(run_dataset(1, "zoho_style", tmp_path, RULE_VALUES)["engine"])
    assert result["wrongly_cleared"]["count"] + result["wrongly_left_waiting"]["count"] > 0


@pytest.mark.parametrize("finder", ["repeats_by_number", "repeats_by_content"])
def test_both_duplicate_rules_are_needed(finder, monkeypatch, tmp_path):
    monkeypatch.setattr(f"invoicematch.engine.reconcile.{finder}", lambda *arguments: {})
    result = score(run_dataset(1, "zoho_style", tmp_path, RULE_VALUES)["engine"])
    assert Decimal(result["exceptions"]["duplicate_invoice"]["recall"]) < 1
