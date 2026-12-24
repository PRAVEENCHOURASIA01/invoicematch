import argparse
import os
import subprocess
import tomllib
from pathlib import Path

from invoicematch.llm.providers import LlmFailed, Provider, load_llm_limits, provider_from
from invoicematch.rules_file import load_rules

from evaluation.check import differences, same_mapping
from evaluation.mapping import measure_layout, save_mapping, show_mapping, totals
from evaluation.paths import DATA, LIMITS, RESULTS, ROOT, RULES, SEEDS
from evaluation.report import build_report, save, show
from evaluation.run import pair_seeds, run_split
from evaluation.writing import cases_in, load_words, save_texts, show_texts, summarise_texts, write_all

CODE = ("backend", "simulator", "config", "evaluation/src", "evaluation/seeds.toml", "evaluation/uv.lock")

READY = {
    "type": "object",
    "properties": {"ready": {"type": "boolean"}},
    "required": ["ready"],
    "additionalProperties": False,
}


def git(*command: str) -> str:
    return subprocess.run(
        ["git", *command], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def describe_run(split: str, pairs: list[tuple[int, str]]) -> dict:
    return {
        "command": f"uv run python -m evaluation --split {split}",
        "split": split,
        "datasets": [{"seed": seed, "layout": layout} for seed, layout in pairs],
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_code_changes": bool(git("status", "--porcelain", "--", *CODE)),
        "model": None,
        "column_mapping": "true mapping from the layout, so this measures reading and matching only",
    }


def read_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="evaluation")
    parser.add_argument("--split", choices=("development", "test"), required=True)
    parser.add_argument("--measure", choices=tuple(MEASURES), default="matching")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--save", action="store_true")
    action.add_argument("--check", action="store_true")
    parser.add_argument("--data", type=Path, default=DATA)
    return parser.parse_args()


def main() -> None:
    arguments = read_arguments()
    splits = tomllib.loads(SEEDS.read_text(encoding="utf-8"))
    split = splits[arguments.split]
    split["unseen_layouts"] = [
        name for name in split["layouts"] if name not in splits["development"]["layouts"]
    ]
    MEASURES[arguments.measure](arguments, split)


def finish_check(found: list[str]) -> None:
    if found:
        raise SystemExit("These saved results cannot be reproduced: " + ", ".join(found))
    print("\nThe saved results are reproduced exactly.")


def refuse_uncommitted(arguments: argparse.Namespace, run: dict) -> None:
    if arguments.save and run["uncommitted_code_changes"]:
        raise SystemExit("Commit the code first, so the saved commit is the code that ran.")


def working_provider() -> Provider | None:
    provider = provider_from(os.environ, load_llm_limits(LIMITS))
    if provider:
        try:
            provider.ask("Answer in JSON.", "Set ready to true.", READY)
        except LlmFailed as failure:
            raise SystemExit(f"The LLM does not answer: {failure}. Nothing was measured.") from None
    return provider


def measure_mapping(arguments: argparse.Namespace, split: dict) -> None:
    provider = working_provider()
    layouts, seed = split["layouts"], split["seeds"][0]
    run = describe_run(arguments.split, [(seed, layout) for layout in layouts])
    run["command"] += " --measure mapping"
    run["model"] = provider.model if provider else None
    run["column_mapping"] = "suggested, and compared with the true mapping of the layout"
    refuse_uncommitted(arguments, run)
    calls: list[dict] = []
    scores = [
        score
        for layout in layouts
        for score in measure_layout(layout, seed, layouts, arguments.data, provider, calls)
    ]
    unseen = [score for score in scores if score.layout in split["unseen_layouts"]]
    report = {"run": run, "totals": totals(scores), "unseen_layouts": totals(unseen), "llm_calls": calls}
    print(show_mapping(report))
    if arguments.check:
        finish_check(same_mapping(RESULTS / arguments.split, report))
    if arguments.save:
        save_mapping(RESULTS / arguments.split, report, scores)
        print(f"\nSaved to {RESULTS.relative_to(ROOT) / arguments.split}")


def measure_writing(arguments: argparse.Namespace, split: dict) -> None:
    provider = working_provider()
    if provider is None:
        raise SystemExit("Set LLM_PROVIDER first.")
    pairs, wording = pair_seeds(split), load_words()
    run = describe_run(arguments.split, pairs)
    run["command"] += " --measure writing"
    run["model"] = provider.model
    refuse_uncommitted(arguments, run)
    texts = write_all(cases_in(pairs, arguments.data, load_rules(RULES)), wording, provider)
    found = summarise_texts(texts)
    print(show_texts({"totals": found}))
    if arguments.save:
        save_texts(RESULTS / arguments.split, run, found, texts)
        print(f"\nSaved to {RESULTS.relative_to(ROOT) / arguments.split}")


def measure_matching(arguments: argparse.Namespace, split: dict) -> None:
    pairs, rules = pair_seeds(split), load_rules(RULES)
    run = describe_run(arguments.split, pairs)
    refuse_uncommitted(arguments, run)
    scored = run_split(pairs, arguments.data, rules)
    report = build_report(run, rules, scored)
    print(show(report["totals"]))
    if arguments.check:
        finish_check(differences(RESULTS / arguments.split, report, scored))
    if arguments.save:
        save(RESULTS / arguments.split, report, scored)
        print(f"\nSaved to {RESULTS.relative_to(ROOT) / arguments.split}")


MEASURES = {"matching": measure_matching, "mapping": measure_mapping, "writing": measure_writing}
