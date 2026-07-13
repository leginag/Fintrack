"""Application configuration from environment variables."""
import os
import secrets
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR", "./data")).resolve()
DB_PATH = DATA_DIR / "fintrack.db"
OVERRIDES_PATH = DATA_DIR / "overrides" / "holdings.json"

TIMEZONE = os.environ.get("TZ", "Europe/Berlin")

# Shared family password. If unset or empty, authentication is disabled.
PASSWORD = os.environ.get("FINTRACK_PASSWORD", "").strip()

# Refresh cadence (can be tuned without code changes)
QUOTES_INTERVAL_HOURS = int(os.environ.get("FINTRACK_QUOTES_INTERVAL_HOURS", "2"))
MARKET_OPEN_HOUR = int(os.environ.get("FINTRACK_MARKET_OPEN_HOUR", "9"))
MARKET_CLOSE_HOUR = int(os.environ.get("FINTRACK_MARKET_CLOSE_HOUR", "18"))

SESSION_COOKIE = "fintrack_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


def get_secret() -> str:
    """Cookie-signing secret: env var, else persisted random value in DATA_DIR."""
    env = os.environ.get("FINTRACK_SECRET", "").strip()
    if env:
        return env
    secret_file = DATA_DIR / ".secret"
    try:
        if secret_file.exists():
            return secret_file.read_text().strip()
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        value = secrets.token_hex(32)
        secret_file.write_text(value)
        secret_file.chmod(0o600)
        return value
    except OSError:
        # Fall back to a per-process secret (sessions reset on restart)
        return secrets.token_hex(32)
