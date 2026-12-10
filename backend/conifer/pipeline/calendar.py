"""NSE capital-market trading calendar.

Holidays come from NSE's annual circular plus any later changes. Add each new year when NSE
publishes it (usually mid-December). For a year with no list, only weekends are known; the
runner then treats an unpublished file on a weekday as "missing", which alerts and is safe.
"""

from __future__ import annotations

from datetime import date, timedelta

# NSE circular NSE/CMTR/71775 (Dec 2025): 15 weekday trading holidays for 2026.
# NSE/CMTR/72260 (12 Jan 2026) added 15 Jan 2026 (Maharashtra municipal elections).
HOLIDAYS: dict[int, frozenset[date]] = {
    2026: frozenset(
        date(2026, m, d)
        for m, d in [
            (1, 15),
            (1, 26),
            (3, 3),
            (3, 26),
            (3, 31),
            (4, 3),
            (4, 14),
            (5, 1),
            (5, 28),
            (6, 26),
            (9, 14),
            (10, 2),
            (10, 20),
            (11, 10),
            (11, 24),
            (12, 25),
        ]
    ),
}
# Weekend days with a trading session (Muhurat trading on Diwali, 8 Nov 2026).
SPECIAL_SESSIONS: frozenset[date] = frozenset({date(2026, 11, 8)})


def known_year(d: date) -> bool:
    return d.year in HOLIDAYS


def is_trading_day(d: date) -> bool:
    if d in SPECIAL_SESSIONS:
        return True
    if d.weekday() >= 5:
        return False
    return d not in HOLIDAYS.get(d.year, frozenset())


def trading_days(start: date, end: date) -> list[date]:
    """Trading days from start to end, both included."""
    out, d = [], start
    while d <= end:
        if is_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def trading_days_between(earlier: date, later: date) -> int:
    """How many trading days come after `earlier`, up to and including `later`."""
    if later <= earlier:
        return 0
    return len(trading_days(earlier + timedelta(days=1), later))
