import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from itertools import chain, repeat
from pathlib import Path

from invoicematch.engine.models import Rules
from invoicematch.engine.reconcile import reconcile
from invoicematch.ingest.documents import to_documents
from invoicematch.ingest.values import load_states
from invoicematch.llm.providers import LlmFailed, Provider
from invoicematch.llm.writing import INSTRUCTIONS, write
from invoicematch.wording.templates import Mismatch, Wording, load_wording, mismatches_for_supplier
from simulator.writers import write_dataset

from evaluation.files import read_files
from evaluation.paths import STATES, WORDING


@dataclass
class Case:
    mismatches: list[Mismatch]
    invoices: int = 0


@dataclass(frozen=True)
class WrittenText:
    kind: str
    rules: list[str]
    invoices: int
    accepted: bool
    result: str


def load_words() -> Wording:
    return load_wording(WORDING, load_states(STATES))


def cases_in(pairs: list[tuple[int, str]], output: Path, rules: Rules) -> list[Case]:
    seeds, layouts = zip(*pairs, strict=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        parts = list(pool.map(mismatches_in, seeds, layouts, repeat(output), repeat(rules)))
    cases: dict[tuple[str, ...], Case] = {}
    for mismatches in chain.from_iterable(parts):
        case = cases.setdefault(tuple(found.rule for found in mismatches), Case(mismatches))
        case.invoices += 1
    return list(cases.values())


def mismatches_in(seed: int, layout: str, output: Path, rules: Rules) -> list[list[Mismatch]]:
    write_dataset(seed, layout, output)
    files = read_files(output / f"seed-{seed}-{layout}" / "files", layout, rules)
    return [
        [Mismatch(found.rule, plain(found.facts)) for found in result.findings]
        for result in reconcile(to_documents(files), rules)
        if result.findings
    ]


def plain(facts: dict[str, object]) -> dict[str, object]:
    return {name: list(value) if isinstance(value, tuple) else str(value) for name, value in facts.items()}


def write_all(cases: list[Case], wording: Wording, provider: Provider) -> list[WrittenText]:
    texts = []
    for kind in INSTRUCTIONS:
        for case in cases:
            mismatches = case.mismatches
            if kind == "supplier_message":
                mismatches = mismatches_for_supplier(mismatches, wording)
            if mismatches:
                texts.append(try_writing(kind, mismatches, case.invoices, wording, provider))
    return texts


def try_writing(
    kind: str, mismatches: list[Mismatch], invoices: int, wording: Wording, provider: Provider
) -> WrittenText:
    try:
        accepted, result = True, write(kind, mismatches, wording, provider)
    except LlmFailed as failure:
        accepted, result = False, str(failure)
    return WrittenText(kind, [found.rule for found in mismatches], invoices, accepted, result)


def summarise_texts(texts: list[WrittenText]) -> dict:
    return {
        kind: {
            "different_cases": len(found),
            "accepted": sum(text.accepted for text in found),
            "refused_because": dict(Counter(reason(text) for text in found if not text.accepted)),
        }
        for kind in INSTRUCTIONS
        if (found := [text for text in texts if text.kind == kind])
    }


def reason(text: WrittenText) -> str:
    return text.result.partition(":")[0]


def show_texts(report: dict) -> str:
    lines = []
    for kind, found in report["totals"].items():
        lines.append(f"{kind}: {found['accepted']} of {found['different_cases']} accepted")
        lines += [f"  {count} refused. {why}" for why, count in found["refused_because"].items()]
    return "\n".join(lines)


def save_texts(folder: Path, run: dict, totals: dict, texts: list[WrittenText]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    report = {"run": run, "totals": totals, "texts": [asdict(text) for text in texts]}
    content = json.dumps(report, indent=2, ensure_ascii=False)
    (folder / "writing.json").write_text(content + "\n", encoding="utf-8")
