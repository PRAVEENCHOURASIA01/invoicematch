from pathlib import Path

ROOT = Path(__file__).parents[3]
RULES = ROOT / "config" / "rules.toml"
STATES = ROOT / "config" / "states.toml"
LIMITS = ROOT / "config" / "limits.toml"
COLUMNS = ROOT / "config" / "columns.toml"
WORDING = ROOT / "config" / "wording.toml"
SEEDS = ROOT / "evaluation" / "seeds.toml"
DATA = ROOT / "data"
RESULTS = ROOT / "evaluation" / "results"
