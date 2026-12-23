import ast
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
PROJECTS = ("backend", "simulator", "evaluation")
FOLDERS = [ROOT / name / part for name in PROJECTS for part in ("src", "tests")] + [
    ROOT / "backend" / "migrations"
]
OWN_SOURCES = [path for folder in FOLDERS for path in sorted(folder.rglob("*.py"))]


def name_of(path: Path) -> str:
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", OWN_SOURCES, ids=name_of)
def test_code_has_no_comments_or_docstrings(path):
    with path.open("rb") as file:
        assert not [token for token in tokenize.tokenize(file.readline) if token.type == tokenize.COMMENT]
    nodes = [node for node in ast.walk(ast.parse(path.read_text())) if hasattr(node, "body")]
    documented = (ast.Module, ast.ClassDef, ast.FunctionDef)
    assert not [node for node in nodes if isinstance(node, documented) and ast.get_docstring(node)]


@pytest.mark.parametrize("path", OWN_SOURCES, ids=name_of)
def test_code_never_calls_float(path):
    calls = [node for node in ast.walk(ast.parse(path.read_text())) if isinstance(node, ast.Call)]
    assert not [call for call in calls if getattr(call.func, "id", "") == "float"]


def test_all_three_projects_are_checked():
    assert {name_of(path).split("/")[0] for path in OWN_SOURCES} == set(PROJECTS)


def test_backend_never_mentions_the_simulator_or_the_answers():
    for path in (ROOT / "backend" / "src").rglob("*.py"):
        assert "simulator" not in path.read_text()
        assert "answers" not in path.read_text()
    assert "simulator" not in (ROOT / "backend" / "pyproject.toml").read_text()
