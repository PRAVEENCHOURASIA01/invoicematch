import json
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.report import save
from evaluation.scoring import Scored


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def without_run(report: dict) -> dict:
    return {name: value for name, value in report.items() if name != "run"}


def differences(folder: Path, report: dict, scored: dict[str, list[Scored]]) -> list[str]:
    with TemporaryDirectory() as temporary:
        fresh = Path(temporary)
        save(fresh, report, scored)
        found = [
            name
            for name in ("engine.csv", "baseline.csv")
            if (fresh / name).read_bytes() != (folder / name).read_bytes()
        ]
        same = without_run(load(fresh / "report.json")) == without_run(load(folder / "report.json"))
    return found if same else [*found, "report.json"]


def same_mapping(folder: Path, report: dict) -> list[str]:
    saved, found = load(folder / "mapping.json"), []
    for part in ("totals", "unseen_layouts"):
        for book, methods in report[part].items():
            for method, result in methods.items():
                if saved[part][book][method] != result:
                    found.append(f"mapping.json {part} {book} {method}")
    return found
