import tomllib
from pathlib import Path

import pytest

from simulator.dataset import build_dataset

ROOT = Path(__file__).parents[2]


def read_toml(path: str) -> dict:
    return tomllib.loads((ROOT / path).read_text())


@pytest.fixture(scope="session")
def seed_plan():
    return read_toml("evaluation/seeds.toml")


@pytest.fixture(scope="session")
def rules():
    return read_toml("config/rules.toml")


@pytest.fixture(scope="session")
def datasets(seed_plan):
    return [build_dataset(seed) for seed in seed_plan["development"]["seeds"]]
