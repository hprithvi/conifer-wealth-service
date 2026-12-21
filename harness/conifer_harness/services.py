"""Where the app gets its clients. Tests replace these functions with in-memory fakes."""

from __future__ import annotations

from functools import lru_cache

from conifer_harness.prices import PostgresPrices, PriceSource
from conifer_harness.settings import get_settings
from conifer_harness.store import PortfolioStore
from conifer_harness.supa import AuthClient, Rest, Session


def auth() -> AuthClient:
    s = get_settings()
    return AuthClient(s.supabase_url, s.supabase_anon_key.get_secret_value(), allow_signup=s.allow_signup)


def store(session: Session) -> PortfolioStore:
    s = get_settings()
    return PortfolioStore(Rest(s.supabase_url, s.supabase_anon_key.get_secret_value(), session))


@lru_cache(maxsize=1)
def prices() -> PriceSource:
    return PostgresPrices(get_settings().prices_database_url.get_secret_value())


def idle_timeout_seconds() -> int:
    return get_settings().session_idle_timeout_seconds


def risk_free_rate() -> float:
    return get_settings().risk_free_rate_annual
