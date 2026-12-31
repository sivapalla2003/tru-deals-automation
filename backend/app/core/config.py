"""Application configuration powered by environment variables (Pydantic Settings).

Secrets are ONLY read from environment variables / local .env — never committed to git
or exposed to frontend bundles.
"""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
_BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_ENV), str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Core application
    app_env: str = "development"
    app_name: str = "Tru_deals"
    app_timezone: str = "Asia/Kolkata"
    app_currency: str = "INR"
    public_base_url: str = "http://localhost:8000"

    # Database
    database_url: str = ""

    # Security
    secret_key: str = ""
    cors_origins: str = "http://localhost:5173,http://localhost:8000"
    session_cookie_name: str = "trudeals_session"
    csrf_cookie_name: str = "trudeals_csrf"
    session_cookie_secure: bool = False
    session_ttl_hours: int = 24

    # First-run admin setup (no hardcoded default password)
    admin_email: str = ""
    admin_initial_password: str = ""
    first_run_setup_token: str = ""

    # Amazon Associates India
    amazon_associate_tag: str = "genztrudeals-21"
    amazon_marketplace: str = "IN"
    amazon_marketplace_domain: str = "www.amazon.in"

    # Amazon Creators API (OAuth 2.0)
    amazon_creators_api_credential_id: str = ""
    amazon_creators_api_credential_secret: str = ""
    amazon_creators_api_version: str = "3.2"  # 3.2 LwA (current) or 2.2 Cognito (legacy)

    # Telegram Bot API
    telegram_bot_name: str = ""
    telegram_bot_username: str = ""
    telegram_bot_token: str = ""
    telegram_destination_channel: str = "@tru_deals"
    telegram_webhook_secret: str = ""

    # Authorized source channel (disabled until explicit permission confirmed)
    telegram_source_channel: str = "@iamprasadtech"
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session: str = ""

    # Optional Gemini API
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-lite-latest"

    # Safety & compliance gates (ALL default OFF/False)
    auto_post_enabled: bool = False
    source_permission_confirmed: bool = False
    destination_approval_confirmed: bool = False

    # Operational defaults
    post_languages: str = "en,te"
    default_posting_mode: str = "manual_approval"
    daily_post_limit: int = 20
    min_post_delay_seconds: int = 60
    duplicate_cooldown_hours: int = 72
    affiliate_disclosure: str = "As an Amazon Associate I earn from qualifying purchases."

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str | None) -> str:
        if not value:
            return ""
        v = value.strip()
        # Normalize Heroku/Render style postgres:// to SQLAlchemy psycopg v3 driver
        if v.startswith("postgres://"):
            return "postgresql+psycopg://" + v[len("postgres://") :]
        if v.startswith("postgresql://") and "+psycopg" not in v and "+asyncpg" not in v:
            return "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        if self.is_production:
            # Never silently fall back to ephemeral SQLite in production!
            raise RuntimeError(
                "DATABASE_URL must be configured with a persistent PostgreSQL database in production."
            )
        return "sqlite:///./tru_deals_dev.db"

    @property
    def resolved_secret_key(self) -> str:
        if self.secret_key and len(self.secret_key) >= 16:
            return self.secret_key
        if self.is_production:
            raise RuntimeError("SECRET_KEY (min 16 chars) must be set in production.")
        # Ephemeral dev-only secret cached per process
        return _DEV_EPHEMERAL_SECRET

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def is_testing(self) -> bool:
        return self.app_env.lower() == "testing"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def amazon_creators_configured(self) -> bool:
        return bool(
            self.amazon_creators_api_credential_id.strip()
            and self.amazon_creators_api_credential_secret.strip()
        )

    @property
    def telegram_bot_configured(self) -> bool:
        return bool(self.telegram_bot_token.strip())

    @property
    def telegram_mtproto_configured(self) -> bool:
        return bool(
            self.telegram_api_id.strip()
            and self.telegram_api_hash.strip()
            and self.telegram_session.strip()
        )

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())


_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(48)


@lru_cache
def get_settings() -> Settings:
    return Settings()
