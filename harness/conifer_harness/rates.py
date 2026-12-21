"""The risk-free rate used in Sharpe ratios: the RBI policy repo rate.

Read from RBI's home page once a day; if that fails, the configured rate is used and the report
says so.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date

import httpx

RBI_URL = "https://website.rbi.org.in/web/rbi"
_REPO = re.compile(r"Policy Repo Rate\s*:\s*(\d{1,2}(?:\.\d{1,2})?)\s*%", re.I)


@dataclass(frozen=True)
class RiskFreeRate:
    rate: float  # e.g. 0.06
    as_of: str  # date the rate was read or configured
    source: str

    def describe(self) -> str:
        return f"RBI policy repo rate, {self.rate:.2%} ({self.source}, {self.as_of})"


def parse_repo_rate(page: str) -> float | None:
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))
    m = _REPO.search(text)
    if not m:
        return None
    rate = float(m.group(1)) / 100
    return rate if 0.01 <= rate <= 0.2 else None


def fetch_repo_rate(client: httpx.Client | None = None) -> float | None:
    try:
        http = client or httpx.Client(
            timeout=15, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}
        )
        r = http.get(RBI_URL)
        return parse_repo_rate(r.text) if r.status_code == 200 else None
    except httpx.HTTPError:
        return None


def current_rate(fallback: float, fallback_as_of: str, today: date, fetch=fetch_repo_rate) -> RiskFreeRate:
    live = fetch()
    if live is not None:
        return RiskFreeRate(live, today.isoformat(), "read from rbi.org.in")
    return RiskFreeRate(fallback, fallback_as_of, "configured; rbi.org.in couldn't be read")
