import tomllib

from invoicematch.ingest.files import load_file_limits, read_sheet
from simulator.sample import SAMPLE, write_sample

from evaluation.paths import LIMITS, SEEDS


def test_sample_files_are_what_the_generator_writes(tmp_path):
    limits = load_file_limits(LIMITS)
    for path in write_sample(tmp_path):
        saved = SAMPLE / path.name
        assert read_sheet(path.name, path.read_bytes(), limits) == read_sheet(
            saved.name, saved.read_bytes(), limits
        )


def test_sample_uses_no_evaluation_seed_and_no_held_out_layout():
    sample = tomllib.loads((SAMPLE / "sample.toml").read_text())
    splits = tomllib.loads(SEEDS.read_text())
    assert not [name for name, split in splits.items() if sample["seed"] in split["seeds"]]
    assert {file["layout"] for file in sample["file"]} <= set(splits["development"]["layouts"])
