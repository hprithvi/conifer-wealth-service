"""Daily returns from prices, leaving out moves that span a gap in a holding's prices.

A return measured across a long gap (a trading suspension, or days missing from the price data)
packs many days of movement into one "day". Kept in the bootstrap pool it would be drawn as if it
were an ordinary day and inflate both tails, so it is dropped. On a date where any holding's
return is dropped, the whole row is dropped: the holdings' returns stay on the same days, which
keeps the way they move together honest.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

MAX_RETURN_GAP_DAYS = 7  # calendar days; Indian market holidays rarely make a longer break


@dataclass
class GapSafeReturns:
    returns: pd.DataFrame  # one row per kept date
    dropped_rows: int = 0
    # column -> dates (the first price after each gap) whose move was left out
    dropped: dict[str, list[pd.Timestamp]] = field(default_factory=dict)


def gap_safe_returns(
    closes: pd.DataFrame, fill_days: int = 0, max_gap_days: int = MAX_RETURN_GAP_DAYS
) -> GapSafeReturns:
    """Simple daily returns of each column on the dates where every column has a price (a price may
    be carried forward up to fill_days rows), without any row where some column's move spans more
    than max_gap_days calendar days since its previous real price."""
    real = closes.notna()
    filled = closes.ffill(limit=fill_days) if fill_days else closes
    keep = filled.notna().all(axis=1)
    prices = filled[keep]
    # the date of the real price each (possibly carried-forward) value came from
    stamp = pd.DataFrame(
        {c: pd.Series(closes.index.where(real[c]), index=closes.index).ffill() for c in closes.columns},
        index=closes.index,
    )[keep]
    returns = prices.pct_change().iloc[1:]
    span = (stamp - stamp.shift(1)).iloc[1:]
    bad = span > pd.Timedelta(days=max_gap_days)
    dropped = {c: list(returns.index[bad[c]]) for c in closes.columns if bad[c].any()}
    rows = bad.any(axis=1)
    return GapSafeReturns(returns[~rows].dropna(), int(rows.sum()), dropped)
