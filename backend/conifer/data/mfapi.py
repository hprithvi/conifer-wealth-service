"""Mutual fund NAV history from mfapi.in (ported from portfolio_analyzer).

Changes from the original: a timeout on every request, strict parsing that drops bad rows
instead of crashing, and the HTTP client injected so tests never touch the network.
"""

from __future__ import annotations

import httpx
import pandas as pd

BASE_URL = "https://api.mfapi.in/mf"


def parse_nav_payload(payload: dict) -> pd.Series:
    """Turn an mfapi.in JSON payload into a NAV series indexed by date, oldest first."""
    rows = payload.get("data")
    if not rows:
        raise ValueError("payload has no NAV data")
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df = df.dropna(subset=["date", "nav"]).drop_duplicates("date").sort_values("date")
    return pd.Series(df["nav"].to_numpy(), index=pd.DatetimeIndex(df["date"]), name="nav")


def fetch_nav_history(scheme_code: str, client: httpx.Client | None = None,
                      timeout: float = 15.0) -> pd.Series:
    if not scheme_code.isdigit():
        raise ValueError("scheme code must be numeric")
    own = client is None
    client = client or httpx.Client(timeout=timeout)
    try:
        resp = client.get(f"{BASE_URL}/{scheme_code}")
        resp.raise_for_status()
        return parse_nav_payload(resp.json())
    finally:
        if own:
            client.close()
