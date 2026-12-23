import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from decimal import Decimal
from itertools import cycle
from pathlib import Path

from invoicematch.engine.models import Rules
from invoicematch.engine.reconcile import reconcile
from invoicematch.ingest.documents import to_documents
from simulator.writers import write_dataset

from evaluation.decisions import Decision, baseline, from_engine
from evaluation.files import read_files
from evaluation.scoring import Scored

GSTR2B_CHOICES = {
    "exact_only": {"accept_shortened_number": False, "accept_match_without_number": False},
    "shortened": {"accept_shortened_number": True, "accept_match_without_number": False},
    "any_number": {"accept_shortened_number": True, "accept_match_without_number": True},
}


def pair_seeds(split: dict) -> list[tuple[int, str]]:
    return list(zip(split["seeds"], cycle(split["layouts"]), strict=False))


def read_answers(folder: Path) -> list[dict]:
    return json.loads((folder / "answers" / "invoices.json").read_text(encoding="utf-8"))


def expected_decision(answer: dict) -> Decision:
    return Decision(
        outcome=answer["outcome"],
        exceptions=frozenset(answer["exceptions"]),
        order_number=answer["order_number"],
        order_is_sure=True,
        filed_number=answer["filed_number"],
        overpayment=Decimal(answer["overpayment"]),
        credit_at_risk=Decimal(answer["credit_at_risk"]),
    )


def compare(dataset: str, answers: list[dict], decisions: dict[str, Decision]) -> list[Scored]:
    assert {answer["entry_number"] for answer in answers} == set(decisions)
    return [
        Scored(
            dataset=dataset,
            entry_number=answer["entry_number"],
            story=answer["story"],
            invoice_total=Decimal(answer["invoice_total"]),
            expected=expected_decision(answer),
            actual=decisions[answer["entry_number"]],
        )
        for answer in answers
    ]


def run_dataset(seed: int, layout: str, output: Path, rules: Rules) -> dict[str, list[Scored]]:
    name = f"seed-{seed}-{layout}"
    folder = output / name
    write_dataset(seed, layout, output)
    files = read_files(folder / "files", layout, rules)
    documents = to_documents(files)
    decided = {"engine": from_engine(reconcile(documents, rules)), "baseline": baseline(files)}
    for choice, changes in GSTR2B_CHOICES.items():
        decided[f"gstr2b_{choice}"] = from_engine(reconcile(documents, replace(rules, **changes)))
    answers = read_answers(folder)
    return {method: compare(name, answers, decisions) for method, decisions in decided.items()}


def run_split(pairs: list[tuple[int, str]], output: Path, rules: Rules) -> dict[str, list[Scored]]:
    seeds, layouts = zip(*pairs, strict=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts = list(pool.map(run_dataset, seeds, layouts, cycle([output]), cycle([rules])))
    return {method: [row for part in parts for row in part[method]] for method in parts[0]}
