import ast
import tokenize
from pathlib import Path

import pytest

SOURCES = sorted(Path(__file__).parents[1].glob("*/**/*.py"))
OWN_SOURCES = [path for path in SOURCES if ".venv" not in path.parts]


@pytest.mark.parametrize("path", OWN_SOURCES, ids=lambda path: path.name)
def test_code_has_no_comments_or_docstrings(path):
    with path.open("rb") as file:
        assert not [token for token in tokenize.tokenize(file.readline) if token.type == tokenize.COMMENT]
    nodes = [node for node in ast.walk(ast.parse(path.read_text())) if hasattr(node, "body")]
    documented = (ast.Module, ast.ClassDef, ast.FunctionDef)
    assert not [node for node in nodes if isinstance(node, documented) and ast.get_docstring(node)]


@pytest.mark.parametrize("path", OWN_SOURCES, ids=lambda path: path.name)
def test_code_never_calls_float(path):
    calls = [node for node in ast.walk(ast.parse(path.read_text())) if isinstance(node, ast.Call)]
    assert not [call for call in calls if getattr(call.func, "id", "") == "float"]
