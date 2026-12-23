import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

from simulator.writers import write_dataset

SAMPLE = Path(__file__).parents[3] / "sample"


def write_sample(folder: Path) -> list[Path]:
    settings = tomllib.loads((SAMPLE / "sample.toml").read_text(encoding="utf-8"))
    seed, files = settings["seed"], settings["file"]
    with TemporaryDirectory() as temporary:
        for layout in sorted({file["layout"] for file in files}):
            write_dataset(seed, layout, Path(temporary))
        found = [(source_of(Path(temporary), seed, file), folder / file["name"]) for file in files]
        return [Path(shutil.copyfile(source, target)) for source, target in found]


def source_of(folder: Path, seed: int, file: dict) -> Path:
    return folder / f"seed-{seed}-{file['layout']}" / "files" / file["name"]


if __name__ == "__main__":
    for path in write_sample(SAMPLE):
        print(path.name)
