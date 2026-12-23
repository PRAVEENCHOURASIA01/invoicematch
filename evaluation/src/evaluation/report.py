import csv
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from invoicematch.engine.models import Rules

from evaluation.scoring import Scored, score

COLUMNS = (
    "dataset",
    "entry_number",
    "story",
    "invoice_total",
    "expected_outcome",
    "actual_outcome",
    "expected_exceptions",
    "actual_exceptions",
    "expected_order",
    "actual_order",
    "order_is_sure",
    "expected_filing",
    "actual_filing",
    "expected_overpayment",
    "actual_overpayment",
    "expected_credit_at_risk",
    "actual_credit_at_risk",
)


def plain_rules(rules: Rules) -> dict:
    values = asdict(rules)
    rates = sorted(values.pop("allowed_rates"))
    shown = {name: value if isinstance(value, bool) else str(value) for name, value in values.items()}
    return {"allowed_rates": [str(rate) for rate in rates], **shown}


def group_by_dataset(rows: list[Scored]) -> dict[str, list[Scored]]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.dataset].append(row)
    return grouped


def stories_that_differ(rows: list[Scored]) -> dict[str, dict[str, int]]:
    seen = Counter(row.story for row in rows)
    wrong = Counter(row.story for row in rows if row.actual.outcome != row.expected.outcome)
    return {story: {"different_outcome": wrong[story], "invoices": seen[story]} for story in sorted(wrong)}


def build_report(run: dict, rules: Rules, scored: dict[str, list[Scored]]) -> dict:
    return {
        "run": run,
        "rules": plain_rules(rules),
        "totals": {method: score(rows) for method, rows in scored.items()},
        "stories_with_a_different_outcome": {
            method: stories_that_differ(scored[method]) for method in ("engine", "baseline")
        },
        "engine_by_dataset": {name: score(rows) for name, rows in group_by_dataset(scored["engine"]).items()},
    }


def raw_row(row: Scored) -> tuple:
    expected, actual = row.expected, row.actual
    return (
        row.dataset,
        row.entry_number,
        row.story,
        row.invoice_total,
        expected.outcome,
        actual.outcome,
        " ".join(sorted(expected.exceptions)),
        " ".join(sorted(actual.exceptions)),
        expected.order_number,
        actual.order_number,
        actual.order_is_sure,
        expected.filed_number,
        actual.filed_number,
        expected.overpayment,
        actual.overpayment,
        expected.credit_at_risk,
        actual.credit_at_risk,
    )


def write_raw(path: Path, rows: list[Scored]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(raw_row(row) for row in rows)


def save(folder: Path, report: dict, scored: dict[str, list[Scored]]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for method in ("engine", "baseline"):
        write_raw(folder / f"{method}.csv", scored[method])


def percent(value: str | None) -> str:
    return "-" if value is None else f"{Decimal(value) * 100:.2f}%"


def show(totals: dict) -> str:
    methods = list(totals)
    rows = [
        ("Invoices", lambda s: s["invoices"]),
        ("With a real problem", lambda s: s["invoices_with_a_real_problem"]),
        ("Wrongly cleared", lambda s: s["wrongly_cleared"]["count"]),
        ("  invoice value, Rs", lambda s: s["wrongly_cleared"]["invoice_value"]),
        ("Wrongly left waiting", lambda s: s["wrongly_left_waiting"]["count"]),
        ("Cleared automatically", lambda s: percent(s["cleared_automatically"]["share"])),
        ("Sent to review", lambda s: percent(s["sent_to_review"]["share"])),
        ("Reviewed without need", lambda s: s["reviewed_without_need"]),
        ("Order match precision", lambda s: percent(s["order_match"]["precision"])),
        ("Order match recall", lambda s: percent(s["order_match"]["recall"])),
        ("GSTR-2B match precision", lambda s: percent(s["gstr2b_match"]["precision"])),
        ("GSTR-2B match recall", lambda s: percent(s["gstr2b_match"]["recall"])),
        ("Money at risk within Rs 1", lambda s: percent(s["money_at_risk_within_one_rupee"])),
    ]
    lines = [f"{'':27}" + "".join(f"{method:>20}" for method in methods)]
    lines += [f"{name:27}" + "".join(f"{read(totals[m])!s:>20}" for m in methods) for name, read in rows]
    return "\n".join(lines + ["", *show_exceptions(totals["engine"]["exceptions"])])


def show_exceptions(exceptions: dict) -> list[str]:
    heading = f"{'Engine, by exception':27}{'precision':>12}{'recall':>12}{'real':>8}{'claimed':>9}"
    return [heading] + [
        f"{name:27}{percent(s['precision']):>12}{percent(s['recall']):>12}{s['real']:>8}{s['claimed']:>9}"
        for name, s in exceptions.items()
    ]
