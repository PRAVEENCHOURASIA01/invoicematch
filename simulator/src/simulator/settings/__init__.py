import tomllib
from decimal import Decimal
from functools import cache
from pathlib import Path

FOLDER = Path(__file__).parent


@cache
def read_settings(name: str) -> dict:
    with (FOLDER / f"{name}.toml").open("rb") as file:
        return tomllib.load(file, parse_float=Decimal)


def layout_names() -> list[str]:
    return sorted(path.stem for path in (FOLDER / "layouts").glob("*.toml"))
