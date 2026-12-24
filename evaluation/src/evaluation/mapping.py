import csv
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from invoicematch.ingest.files import load_file_limits, read_sheet
from invoicematch.ingest.headers import HeaderBook, load_header_book
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.suggest import Choices, Columns, suggest_by_rules
from invoicematch.ingest.values import load_states
from invoicematch.llm.columns import open_questions, suggest_by_llm
from invoicematch.llm.providers import LlmFailed, Provider
from simulator.layouts import load_layout
from simulator.writers import write_dataset

from evaluation.files import mapping_for
from evaluation.paths import COLUMNS, LIMITS, STATES

ALL_NAMES, NAMES_HIDDEN = "all_names_known", "names_of_this_layout_hidden"


@dataclass(frozen=True)
class ColumnScore:
    layout: str
    kind: str
    header: str
    expected: str
    book: str
    method: str
    suggested: str
    source: str

    @property
    def verdict(self) -> str:
        if self.suggested == self.expected:
            return "correct"
        return "wrong" if self.suggested else "left_open"


def hide_names(book: HeaderBook, layout_name: str, layouts: list[str]) -> HeaderBook:
    phrases = {}
    for kind in SCHEMA:
        own = header_words(book, layout_name, kind)
        shared = {
            words for name in layouts if name != layout_name for words in header_words(book, name, kind)
        }
        phrases[kind] = {name: known - (own - shared) for name, known in book.phrases[kind].items()}
    return replace(book, phrases=phrases)


def header_words(book: HeaderBook, layout_name: str, kind: str) -> set[frozenset[str]]:
    return {book.words(column["header"]) for column in load_layout(layout_name)[kind]["columns"]}


def score_columns(
    layout_name: str, kind: str, truth: dict[str, str | None], chosen: Choices, book: str, method: str
) -> Iterator[ColumnScore]:
    used = [(name, choice) for name, choice in chosen.items() if choice.column]
    suggested = {choice.column: (name, choice.source) for name, choice in used}
    for header, expected in truth.items():
        name, source = suggested.get(header, ("", "none"))
        yield ColumnScore(layout_name, kind, header, expected or "", book, method, name, source)


def measure_layout(
    layout_name: str,
    seed: int,
    layouts: list[str],
    output: Path,
    provider: Provider | None,
    calls: list[dict],
) -> Iterator[ColumnScore]:
    write_dataset(seed, layout_name, output)
    folder, layout = output / f"seed-{seed}-{layout_name}" / "files", load_layout(layout_name)
    known = load_header_book(COLUMNS)
    books = {ALL_NAMES: known, NAMES_HIDDEN: hide_names(known, layout_name, layouts)}
    for kind in SCHEMA:
        path = folder / f"{layout[kind]['file']}.{layout['file_type']}"
        sheet = read_sheet(path.name, path.read_bytes(), load_file_limits(LIMITS))
        columns, truth = Columns(sheet, load_states(STATES)), mapping_for(layout, kind).fields
        for book_name, book in books.items():
            chosen = suggest_by_rules(kind, columns, book)
            yield from score_columns(layout_name, kind, truth, chosen, book_name, "rules")
            if provider:
                helped = ask_llm(kind, chosen, columns, provider, calls, f"{layout_name} {kind} {book_name}")
                yield from score_columns(layout_name, kind, truth, helped, book_name, "rules_and_llm")


def ask_llm(
    kind: str, chosen: Choices, columns: Columns, provider: Provider, calls: list[dict], case: str
) -> Choices:
    if not open_questions(kind, chosen, columns):
        return chosen
    try:
        helped, failure = suggest_by_llm(kind, chosen, columns, provider), None
    except LlmFailed as error:
        helped, failure = chosen, str(error)
    calls.append({"case": case, "failure": failure})
    return helped


def summarise(scores: list[ColumnScore]) -> dict:
    verdicts = Counter(score.verdict for score in scores)
    accuracy = f"{verdicts['correct'] / len(scores):.4f}"
    counts = {verdict: verdicts[verdict] for verdict in ("correct", "left_open", "wrong")}
    return {"columns": len(scores), "accuracy": accuracy, **counts}


def totals(scores: list[ColumnScore]) -> dict:
    grouped: dict[str, dict[str, list[ColumnScore]]] = {}
    for score in scores:
        grouped.setdefault(score.book, {}).setdefault(score.method, []).append(score)
    return {
        book: {method: summarise(found) for method, found in methods.items()}
        for book, methods in grouped.items()
    }


def show_mapping(report: dict) -> str:
    lines = ["All layouts", *show_books(report["totals"])]
    if report["unseen_layouts"]:
        lines += ["", "Layouts not used in development", *show_books(report["unseen_layouts"])]
    failed = [call for call in report["llm_calls"] if call["failure"]]
    lines.append(f"LLM calls: {len(report['llm_calls'])}, failed: {len(failed)}")
    return "\n".join(lines)


def show_books(books: dict) -> list[str]:
    lines = [f"{'Header names':32}{'Method':16}{'Columns':>8}{'Accuracy':>10}{'Left open':>11}{'Wrong':>7}"]
    for book, methods in books.items():
        for method, found in methods.items():
            share = f"{as_percent(found['accuracy'])}%"
            lines.append(
                f"{book:32}{method:16}{found['columns']:>8}{share:>10}{found['left_open']:>11}{found['wrong']:>7}"
            )
    return lines


def as_percent(share: str) -> str:
    whole, part = share.split(".")
    return f"{int(whole + part[:2])}.{part[2:]}"


def save_mapping(folder: Path, report: dict, scores: list[ColumnScore]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mapping.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    with (folder / "mapping.csv").open("w", newline="", encoding="utf-8") as file:
        rows = [asdict(score) | {"verdict": score.verdict} for score in scores]
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
