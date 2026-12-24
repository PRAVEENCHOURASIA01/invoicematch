import os
from pathlib import Path

ROOT = Path(__file__).parents[3]
LOCAL_DATABASE = f"sqlite:///{ROOT / 'data' / 'invoicematch.db'}"


def config_folder() -> Path:
    return Path(os.environ.get("CONFIG_FOLDER") or ROOT / "config")


def sample_folder() -> Path:
    return Path(os.environ.get("SAMPLE_FOLDER") or ROOT / "sample")


def database_url(for_migrations: bool = False) -> str:
    direct = os.environ.get("DATABASE_URL_UNPOOLED") if for_migrations else None
    return direct or os.environ.get("DATABASE_URL") or LOCAL_DATABASE


def address_header() -> str | None:
    return "x-vercel-forwarded-for" if os.environ.get("VERCEL") else None


def cleanup_secret() -> str:
    return os.environ.get("CRON_SECRET", "")


def llm_environment() -> dict[str, str]:
    names = ("LLM_PROVIDER", "LLM_MODEL", "OLLAMA_URL", "GROQ_API_KEY")
    return {name: os.environ.get(name, "") for name in names}


def cookie_must_be_secure() -> bool:
    return os.environ.get("COOKIE_SECURE", "true").lower() != "false"
