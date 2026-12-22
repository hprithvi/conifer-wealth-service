"""Data quality checks for price and NAV series.

Every series is checked before it feeds a simulation. A series that fails a blocking check
is excluded and the report says why, so a bad feed never silently distorts results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import pandas as pd

from conifer.engine.returns import MAX_RETURN_GAP_DAYS


class Severity(StrEnum):
    BLOCK = "block"  # series must not be used
    WARN = "warn"  # usable, but the report should say so


@dataclass(frozen=True)
class Issue:
    check: str
    severity: Severity
    detail: str


@dataclass
class QualityReport:
    asset_id: str
    rows: int
    issues: list[Issue] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not any(i.severity is Severity.BLOCK for i in self.issues)


@dataclass(frozen=True)
class QualityRules:
    min_history_days: int = 252  # about one year of trading days
    max_daily_move: float = 0.20  # a 20% one-day move is checked, not trusted
    max_gap_calendar_days: int = MAX_RETURN_GAP_DAYS  # returns across a longer gap are left out
    max_flat_run: int = 5  # identical consecutive prices suggest a stale feed
    max_missing_share: float = 0.05


def check_series(asset_id: str, prices: pd.Series, rules: QualityRules | None = None) -> QualityReport:
    """Check one price or NAV series indexed by date."""
    rules = rules or QualityRules()
    report = QualityReport(asset_id=asset_id, rows=len(prices))
    add = report.issues.append

    if not isinstance(prices.index, pd.DatetimeIndex):
        add(Issue("date_index", Severity.BLOCK, "index is not a date index"))
        return report

    if prices.index.has_duplicates:
        n = int(prices.index.duplicated().sum())
        add(Issue("duplicate_dates", Severity.BLOCK, f"{n} duplicate dates"))

    if not prices.index.is_monotonic_increasing:
        add(Issue("unsorted_dates", Severity.BLOCK, "dates are not in ascending order"))

    missing = int(prices.isna().sum())
    if len(prices) and missing / len(prices) > rules.max_missing_share:
        add(Issue("missing_values", Severity.BLOCK, f"{missing} of {len(prices)} values missing"))
    elif missing:
        add(Issue("missing_values", Severity.WARN, f"{missing} values missing"))

    clean = prices.dropna()
    if (clean <= 0).any():
        add(Issue("non_positive_price", Severity.BLOCK, "zero or negative prices present"))

    if len(clean) < rules.min_history_days:
        add(Issue("short_history", Severity.BLOCK,
                  f"{len(clean)} days of history; need {rules.min_history_days}"))

    if len(clean) > 1 and (clean > 0).all():
        moves = clean.pct_change().dropna().abs()
        big = moves[moves > rules.max_daily_move]
        if not big.empty:
            dates = ", ".join(d.strftime("%Y-%m-%d") for d in big.index[:3])
            add(Issue("extreme_move", Severity.WARN,
                      f"{len(big)} daily moves above {rules.max_daily_move:.0%} (e.g. {dates}); "
                      "check for splits, bonuses or bad ticks"))

        gaps = clean.index.to_series().diff().dt.days.dropna()
        long_gaps = gaps[gaps > rules.max_gap_calendar_days]
        if not long_gaps.empty:
            # name each gap by its last price before and first price after: "2026-03-03 to 2026-03-20"
            pos = clean.index.get_indexer(long_gaps.index)
            spans = ", ".join(f"{clean.index[i - 1]:%Y-%m-%d} to {clean.index[i]:%Y-%m-%d}" for i in pos[:3])
            add(Issue("date_gap", Severity.WARN,
                      f"{len(long_gaps)} gaps longer than {rules.max_gap_calendar_days} days: {spans}"))

        run = longest_flat_run(clean)
        if run > rules.max_flat_run:
            add(Issue("stale_prices", Severity.WARN, f"{run} identical prices in a row"))

    return report


def longest_flat_run(prices: pd.Series) -> int:
    """Length of the longest run of identical consecutive values."""
    if prices.empty:
        return 0
    same = prices.diff().fillna(1).eq(0)
    longest = current = 1
    for flag in same.iloc[1:]:
        current = current + 1 if flag else 1
        longest = max(longest, current)
    return longest
