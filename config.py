import os
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env if present (safe when using container env vars)
load_dotenv(Path(__file__).with_name(".env"))


def _get_int_env(name: str, default: int) -> int:
    """Parse an integer environment variable with a safe fallback."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got: {raw!r}") from exc


BASE_URL = os.getenv("BASE_URL", "https://openrouter.ai/api/v1").strip()
API_KEY = os.getenv("API_KEY", "").strip()
MODEL = os.getenv("MODEL", "openrouter/free").strip()
EMBED_MODEL = os.getenv("EMBED_MODEL", "").strip()

MAX_STEPS = _get_int_env("MAX_STEPS", 10)
TARGET_VERIFIED_NOTES = _get_int_env("TARGET_VERIFIED_NOTES", 2)
MAX_RETRIES = _get_int_env("MAX_RETRIES", 3)
TIMEOUT = _get_int_env("TIMEOUT", 60)
HTTP_TIMEOUT = _get_int_env("HTTP_TIMEOUT", 15)
MAX_TOPIC_LENGTH = _get_int_env("MAX_TOPIC_LENGTH", 5000)

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()
HOST = os.getenv("HOST", "0.0.0.0").strip()
PORT = _get_int_env("PORT", 8000)


def validate_config() -> list[str]:
    """Validate critical runtime settings and return any non-fatal warnings."""
    warnings: list[str] = []
    if not API_KEY:
        warnings.append("API_KEY is not set; LLM requests will fail until configured.")
    if not MODEL:
        warnings.append("MODEL is not set.")
    if MAX_STEPS < 1:
        raise ValueError("MAX_STEPS must be at least 1.")
    if MAX_RETRIES < 1:
        raise ValueError("MAX_RETRIES must be at least 1.")
    if TIMEOUT < 1:
        raise ValueError("TIMEOUT must be at least 1.")
    if HTTP_TIMEOUT < 1:
        raise ValueError("HTTP_TIMEOUT must be at least 1.")
    return warnings
