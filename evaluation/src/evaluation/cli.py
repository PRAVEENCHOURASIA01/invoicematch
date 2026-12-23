import argparse
import subprocess
import tomllib
from pathlib import Path

from invoicematch.rules_file import load_rules

from evaluation.paths import DATA, RESULTS, ROOT, RULES, SEEDS
from evaluation.report import build_report, save, show
from evaluation.run import pair_seeds, run_split

CODE = ("backend", "simulator", "config", "evaluation/src", "evaluation/seeds.toml", "evaluation/uv.lock")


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
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--data", type=Path, default=DATA)
    return parser.parse_args()


def main() -> None:
    arguments = read_arguments()
    split = tomllib.loads(SEEDS.read_text(encoding="utf-8"))[arguments.split]
    pairs, rules = pair_seeds(split), load_rules(RULES)
    run = describe_run(arguments.split, pairs)
    if arguments.save and run["uncommitted_code_changes"]:
        raise SystemExit("Commit the code first, so the saved commit is the code that ran.")
    scored = run_split(pairs, arguments.data, rules)
    report = build_report(run, rules, scored)
    print(show(report["totals"]))
    if arguments.save:
        save(RESULTS / arguments.split, report, scored)
        print(f"\nSaved to {RESULTS.relative_to(ROOT) / arguments.split}")
