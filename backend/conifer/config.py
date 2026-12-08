"""Settings loaded from the environment.

Secrets have no defaults on purpose: the app refuses to start without them rather than
falling back to a value that might end up in the repository.
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Reads .env from the repo root whether the app runs from the root or from backend/.
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: SecretStr
    supabase_url: str
    supabase_anon_key: SecretStr
    supabase_service_role_key: SecretStr
    posthog_api_key: SecretStr | None = None
    posthog_host: str = "https://eu.i.posthog.com"

    otp_expiry_seconds: int = Field(600, ge=60)
    otp_resend_cooldown_seconds: int = Field(60, ge=10)
    session_idle_timeout_seconds: int = Field(3600, ge=300)
    session_idle_warning_seconds: int = Field(300, ge=30)

    feedback_email: str = "contact@coniferwealth.in"
    risk_free_rate_annual: float = Field(0.065, ge=0, le=0.25)
    default_simulations: int = Field(10_000, ge=1_000, le=100_000)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
