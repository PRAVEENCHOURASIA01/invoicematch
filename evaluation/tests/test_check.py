import csv
import json

import pytest
from invoicematch.rules_file import load_rules

from evaluation.check import differences, same_mapping
from evaluation.paths import RULES
from evaluation.report import build_report, save
from evaluation.run import run_dataset

RULE_VALUES = load_rules(RULES)


@pytest.fixture(scope="module")
def scored(tmp_path_factory):
    return run_dataset(1, "zoho_style", tmp_path_factory.mktemp("data"), RULE_VALUES)


@pytest.fixture
def saved(scored, tmp_path):
    save(tmp_path, build_report({"commit": "old"}, RULE_VALUES, scored), scored)
    return tmp_path


def test_the_same_results_from_another_commit_are_accepted(scored, saved):
    assert differences(saved, build_report({"commit": "new"}, RULE_VALUES, scored), scored) == []


def test_one_changed_row_or_total_is_found(scored, saved):
    report = build_report({}, RULE_VALUES, scored)
    rows = list(csv.reader((saved / "engine.csv").open()))
    rows[5][5] = "changed"
    with (saved / "engine.csv").open("w", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows(rows)
    assert differences(saved, report, scored) == ["engine.csv"]
    edited = json.loads((saved / "report.json").read_text())
    edited["totals"]["engine"]["invoices"] += 1
    (saved / "report.json").write_text(json.dumps(edited))
    assert differences(saved, report, scored) == ["engine.csv", "report.json"]


def test_mapping_is_compared_for_the_methods_that_ran(tmp_path):
    saved = {"totals": {"all": {"rules": {"wrong": 0}, "rules_and_llm": {"wrong": 2}}}, "unseen_layouts": {}}
    (tmp_path / "mapping.json").write_text(json.dumps(saved))
    fresh = {"totals": {"all": {"rules": {"wrong": 0}}}, "unseen_layouts": {}}
    assert same_mapping(tmp_path, fresh) == []
    fresh["totals"]["all"]["rules"]["wrong"] = 1
    assert same_mapping(tmp_path, fresh) == ["mapping.json totals all rules"]
