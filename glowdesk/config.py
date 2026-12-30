import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_env()
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))
DB_PATH = Path(os.environ.get("DB_PATH") or ROOT / "instance" / "academy.sqlite3")
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "false").lower() == "true"


def app_secret():
    value = os.environ.get("APP_SECRET", "")
    if len(value) >= 16 and not value.startswith("replace-"):
        return value.encode()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    path = DB_PATH.parent / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().encode()


SMTP = {key: os.environ.get("SMTP_" + key.upper(), "") for key in ("host", "port", "user", "password", "from")}
