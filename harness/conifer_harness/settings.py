"""Settings for the harness, read from the repo-root .env (never committed)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class HarnessSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    supabase_url: str
    supabase_anon_key: SecretStr
    # Only the scripts use the service-role key (creating test users, fetching their codes).
    # The app itself never does: everything a user sees goes through their own login.
    supabase_service_role_key: SecretStr | None = None
    # The new Conifer database, used only to apply the schema.
    database_url: SecretStr | None = None
    # The old portfolio_analyzer database. Opened read-only, for prices only.
    prices_database_url: SecretStr

    # Logged out after this long without a click; warned this many seconds before.
    session_idle_timeout_seconds: int = Field(1800, ge=300)
    idle_warning_seconds: int = Field(300, ge=30)
    # Fallback when rbi.org.in can't be read: the RBI policy repo rate and the date it was checked.
    repo_rate_fallback: float = Field(0.06, ge=0, le=0.25)
    repo_rate_fallback_as_of: str = "2026-12-21"
    test_user_domain: str = "example.com"
    # False: only invited addresses get a code (see scripts/invite_testers.py).
    allow_signup: bool = False


@lru_cache
def get_settings() -> HarnessSettings:
    return HarnessSettings()  # type: ignore[call-arg]
