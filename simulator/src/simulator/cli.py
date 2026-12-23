import json
from argparse import ArgumentParser
from pathlib import Path

from simulator.settings import layout_names
from simulator.writers import write_dataset


def main() -> None:
    parser = ArgumentParser(prog="simulator", description="Create one simulated dataset and its answers")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--layout", choices=layout_names(), required=True)
    parser.add_argument("--output", type=Path, default=Path("../data"))
    options = parser.parse_args()
    print(json.dumps(write_dataset(options.seed, options.layout, options.output), indent=2))
