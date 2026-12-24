"""Application settings. All values come from environment / backend/.env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
DEFAULT_PROMPTS_DIR = BACKEND_DIR / "prompts" if (BACKEND_DIR / "prompts").is_dir() else REPO_DIR / "prompts"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    env: str = "development"
    llm_provider: str = "mock"  # mock | gemini
    gemini_api_key: str = ""
    gemini_model_light: str = "gemini-3.5-flash-lite"
    gemini_model_strong: str = "gemini-3.5-flash-lite"
    gemini_fallback_models: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash,gemini-3.6-flash"
    gemini_thinking_level: str = "MEDIUM"  # LOW | MEDIUM | HIGH | "" (disabled)
    # USD per 1M tokens (input, output). Override from env when provider prices change.
    price_light_in: float = 0.30
    price_light_out: float = 2.50
    price_strong_in: float = 1.25
    price_strong_out: float = 10.0

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"
    data_dir: Path = BACKEND_DIR / "data"
    prompts_dir: Path = DEFAULT_PROMPTS_DIR

    internal_token: str = "dev-internal-token-change-me"
    ip_hmac_secret: str = "dev-ip-secret-change-me"

    max_upload_bytes: int = 10 * 1024 * 1024
    max_json_body_bytes: int = 256 * 1024
    max_pixels: int = 40_000_000
    upload_ttl_seconds: int = 3600
    saved_ttl_seconds: int = 86400  # 1 day (24h) archive retention for free accounts
    cleanup_interval_seconds: int = 300

    burst_heavy_per_min: int = 30
    burst_general_per_min: int = 120
    burst_ip_safety_multiplier: int = 4
    max_concurrent_heavy_per_client: int = 4
    max_concurrent_vision: int = 4

    guest_daily_limit: int = 5
    user_daily_limit: int = 50
    guest_extract_daily_limit: int = 15
    user_extract_daily_limit: int = 150
    guest_chat_daily_limit: int = 25
    user_chat_daily_limit: int = 150
    daily_budget_usd: float = 5.0
    budget_warn_ratio: float = 0.8
    budget_webhook_url: str = ""

    mock_delay_ms: int = 250
    llm_timeout_seconds: float = 90.0
    sympy_timeout_seconds: float = 5.0

    admin_emails: str = ""


def normalize_database_url(url: str) -> str:
    """Ensure Render/Neon postgres:// and postgresql:// URLs use the psycopg v3 SQLAlchemy dialect."""
    u = (url or "").strip()
    if u.startswith("postgres://"):
        return "postgresql+psycopg://" + u.removeprefix("postgres://")
    if u.startswith("postgresql://"):
        return "postgresql+psycopg://" + u.removeprefix("postgresql://")
    return u


def validate_production_settings(settings: Settings) -> None:
    """Fail fast in production if critical secrets remain at insecure development defaults."""
    if settings.env.lower() != "production":
        return
    bad: list[str] = []
    if not settings.internal_token or settings.internal_token.startswith("dev-"):
        bad.append("INTERNAL_TOKEN")
    if not settings.ip_hmac_secret or settings.ip_hmac_secret.startswith("dev-"):
        bad.append("IP_HMAC_SECRET")
    if settings.llm_provider == "gemini" and not settings.gemini_api_key:
        bad.append("GEMINI_API_KEY")
    if bad:
        raise RuntimeError(f"Insecure or missing production settings: {', '.join(bad)}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
