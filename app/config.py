import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)


def _bool_env(name, default=False):
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _normalize_postgres_url(url: str) -> str:
    """Accept DATABASE_URL as postgres:// or postgresql:// and use psycopg (v3) driver."""
    u = url.strip()
    if u.startswith("postgres://"):
        u = "postgresql://" + u[len("postgres://") :]
    scheme, sep, rest = u.partition("://")
    if not sep:
        return u
    if scheme == "postgresql" and "+" not in scheme:
        return f"postgresql+psycopg://{rest}"
    return u


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-change-me-in-production")
    BAKONG_TOKEN = os.getenv("BAKONG_TOKEN", "")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool_env("SESSION_COOKIE_SECURE", False)

    MEDIA_DIR = Path(os.getenv("MEDIA_DIR", BASE_DIR / "media"))

    _database_url = os.getenv("DATABASE_URL", "").strip()
    if _database_url:
        SQLALCHEMY_DATABASE_URI = _normalize_postgres_url(_database_url)
    else:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{INSTANCE_DIR / 'app.db'}"

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    TRUST_PROXY_HEADERS = _bool_env("TRUST_PROXY_HEADERS", False)
    IP_BLOCK_EXEMPT_PREFIXES = ("/api/v1/health",)
