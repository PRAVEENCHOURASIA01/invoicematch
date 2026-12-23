import os
from pathlib import Path

ROOT = Path(__file__).parents[3]
LOCAL_DATABASE = f"sqlite:///{ROOT / 'data' / 'invoicematch.db'}"


def config_folder() -> Path:
    return Path(os.environ.get("CONFIG_FOLDER") or ROOT / "config")


def database_url(for_migrations: bool = False) -> str:
    direct = os.environ.get("DATABASE_URL_UNPOOLED") if for_migrations else None
    return direct or os.environ.get("DATABASE_URL") or LOCAL_DATABASE


def cookie_must_be_secure() -> bool:
    return os.environ.get("COOKIE_SECURE", "true").lower() != "false"
