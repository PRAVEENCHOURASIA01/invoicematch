from pathlib import Path

ROOT = Path(__file__).parents[3]
RULES = ROOT / "config" / "rules.toml"
SEEDS = ROOT / "evaluation" / "seeds.toml"
DATA = ROOT / "data"
RESULTS = ROOT / "evaluation" / "results"
