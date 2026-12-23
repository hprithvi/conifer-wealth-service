"""Where the app gets its clients. Tests replace these functions with in-memory fakes."""

from __future__ import annotations

import time
from datetime import date
from functools import lru_cache

import streamlit as st

from conifer_harness.interest import InterestClient
from conifer_harness.logins import COOKIE, Logins
from conifer_harness.prices import PostgresPrices, PriceSource
from conifer_harness.rates import RiskFreeRate, current_rate
from conifer_harness.settings import get_settings
from conifer_harness.store import PortfolioStore
from conifer_harness.supa import AuthClient, Rest, Session


def auth() -> AuthClient:
    s = get_settings()
    return AuthClient(s.supabase_url, s.supabase_anon_key.get_secret_value(), allow_signup=s.allow_signup)


@lru_cache(maxsize=1)
def interest() -> InterestClient:
    s = get_settings()
    return InterestClient(s.supabase_url, s.supabase_anon_key.get_secret_value())


@lru_cache(maxsize=1)
def logins() -> Logins:
    """One for the whole server, so a refreshed page or a new tab finds its login."""
    return Logins()


def login_cookie() -> str | None:
    """The login id this tab's browser sent when the page was opened."""
    return st.context.cookies.get(COOKIE)


def store(session: Session) -> PortfolioStore:
    s = get_settings()
    return PortfolioStore(Rest(s.supabase_url, s.supabase_anon_key.get_secret_value(), session))


@lru_cache(maxsize=1)
def prices() -> PriceSource:
    return PostgresPrices(get_settings().prices_database_url.get_secret_value())


def idle_timeout_seconds() -> int:
    return get_settings().session_idle_timeout_seconds


def idle_warning_seconds() -> int:
    """Seconds of warning before an idle logout; always shorter than the timeout itself."""
    return min(get_settings().idle_warning_seconds, idle_timeout_seconds() - 30)


def now() -> float:
    """The clock the idle checks use (tests replace it)."""
    return time.time()


@lru_cache(maxsize=4)
def _risk_free_on(day: date) -> RiskFreeRate:
    s = get_settings()
    return current_rate(s.repo_rate_fallback, s.repo_rate_fallback_as_of, day)


def configured_rate() -> float:
    """The repo rate from the settings, for when nothing that depends on it is shown."""
    return get_settings().repo_rate_fallback


def risk_free() -> RiskFreeRate:
    """The RBI repo rate, read at most once a day."""
    return _risk_free_on(date.today())
