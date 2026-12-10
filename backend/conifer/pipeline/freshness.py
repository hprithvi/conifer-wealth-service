"""How current the market data is, for the app to show next to every report."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

from conifer.pipeline.calendar import trading_days_between
from conifer.pipeline.sources import SOURCES
from conifer.pipeline.store import Store

STALE_AFTER_TRADING_DAYS = 3


@dataclass(frozen=True)
class Freshness:
    source: str
    prices_up_to: str | None  # ISO date of the latest loaded day
    trading_days_behind: int | None
    stale: bool


def freshness(store: Store, today: date) -> list[dict]:
    out = []
    for name in SOURCES:
        last = store.last_ok(name)
        # Today's file arrives in the evening, so being one day behind during the day is normal.
        behind = None if last is None else max(0, trading_days_between(last, today) - 1)
        stale = last is None or behind > STALE_AFTER_TRADING_DAYS
        out.append(asdict(Freshness(name, last.isoformat() if last else None, behind, stale)))
    return out
