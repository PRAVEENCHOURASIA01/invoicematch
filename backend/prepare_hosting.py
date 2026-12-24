import os
import shutil
from pathlib import Path

from alembic import command
from alembic.config import Config

HERE = Path(__file__).parent
SHARED = ("config", "sample")


def copy_shared_folders() -> None:
    for name in SHARED:
        shutil.copytree(HERE.parent / name, HERE / name, dirs_exist_ok=True)


def update_database() -> None:
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is not set, so this version cannot go live.")
    command.upgrade(Config(HERE / "alembic.ini"), "head")


if __name__ == "__main__":
    copy_shared_folders()
    if os.environ.get("VERCEL_ENV") == "production":
        update_database()
