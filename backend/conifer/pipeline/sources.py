"""The three daily sources: where each file lives, how to read it, and what makes it trustworthy.

A file that fails validation is quarantined, never loaded: late data is better than wrong data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from conifer.data.amfi import parse_nav_text
from conifer.data.nse import parse_bhav_csv
from conifer.data.nse_index import BENCHMARKS, parse_index_csv

MAX_DAILY_MOVE = 0.5  # a price moving more than 50% in a day is suspicious...
MAX_SUSPICIOUS_SHARE = 0.02  # ...and if more than 2% of a file does, the file is suspect


@dataclass(frozen=True)
class PriceRow:
    instrument: str  # ISIN for funds, NSE symbol for stocks and ETFs, index name for indices
    trade_date: date
    close: float
    div_yield: float | None = None


@dataclass
class Parsed:
    rows: list[PriceRow]
    dropped: int = 0  # rows the parser could not read
    notes: list[str] = field(default_factory=list)


class Source:
    name: str
    min_rows: int

    def url(self, d: date) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def parse(self, text: str, d: date) -> Parsed:  # pragma: no cover - overridden
        raise NotImplementedError

    def validate(
        self, parsed: Parsed, d: date, prev_count: int | None, prev_close: dict[str, float]
    ) -> list[str]:
        """Reasons to reject the file. Empty means it is safe to load."""
        problems: list[str] = []
        rows = parsed.rows
        if len(rows) < self.min_rows:
            problems.append(f"only {len(rows)} rows (expected at least {self.min_rows})")
        if prev_count and len(rows) < 0.8 * prev_count:
            problems.append(f"{len(rows)} rows is under 80% of the last good file ({prev_count})")
        wrong_dates = {r.trade_date for r in rows if r.trade_date != d}
        if wrong_dates:
            problems.append(f"file contains other dates: {sorted(str(x) for x in wrong_dates)[:3]}")
        total = len(rows) + parsed.dropped
        if total and parsed.dropped / total > 0.05:
            problems.append(f"{parsed.dropped} of {total} rows unreadable")
        keys = [r.instrument for r in rows]
        if len(keys) != len(set(keys)):
            problems.append("duplicate instruments in file")
        compared = [r for r in rows if r.instrument in prev_close and prev_close[r.instrument] > 0]
        if compared:
            jumps = sum(abs(r.close / prev_close[r.instrument] - 1) > MAX_DAILY_MOVE for r in compared)
            if jumps / len(compared) > MAX_SUSPICIOUS_SHARE:
                problems.append(f"{jumps} of {len(compared)} prices moved more than 50% in a day")
        return problems


class AmfiNav(Source):
    """Every open-ended scheme's NAV, from AMFI's NAV history report for one day."""

    name = "amfi_nav"
    min_rows = 5000

    def url(self, d: date) -> str:
        day = d.strftime("%d-%b-%Y")
        return f"https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?tp=1&frmdt={day}&todt={day}"

    def parse(self, text: str, d: date) -> Parsed:
        f = parse_nav_text(text)
        seen: dict[str, PriceRow] = {}
        for r in f.rows:
            for isin in r.isins:  # payout and reinvestment ISINs share one NAV
                seen[isin] = PriceRow(isin, r.nav_date, r.nav)
        notes = [f"{f.bad_values} NAVs unreadable"] if f.bad_values else []
        return Parsed(list(seen.values()), f.bad_values, notes)


class NseBhav(Source):
    """Closing prices of every NSE stock and ETF (EQ and BE series)."""

    name = "nse_bhav"
    min_rows = 1000

    def url(self, d: date) -> str:
        return f"https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv"

    def parse(self, text: str, d: date) -> Parsed:
        df = parse_bhav_csv(text)
        # A symbol can trade in EQ and BE on the same day only across a series change; prefer EQ.
        df = df.sort_values("series", key=lambda s: s != "EQ").drop_duplicates("symbol")
        rows = [
            PriceRow(s, t.date(), float(c))
            for s, t, c in zip(df["symbol"], df["date"], df["close_price"], strict=True)
        ]
        return Parsed(rows)


class NseIndices(Source):
    """NIFTY 50 and NIFTY 500 closes and dividend yields."""

    name = "nse_index"
    min_rows = len(BENCHMARKS)

    def url(self, d: date) -> str:
        return f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{d:%d%m%Y}.csv"

    def parse(self, text: str, d: date) -> Parsed:
        df = parse_index_csv(text)
        df = df[df["index_name"].isin(BENCHMARKS)]
        rows = [
            PriceRow(n, t, float(c), None if y != y else float(y))  # y != y is NaN
            for n, t, c, y in zip(
                df["index_name"], df["trade_date"], df["close"], df["div_yield"], strict=True
            )
        ]
        return Parsed(rows)

    def validate(self, parsed, d, prev_count, prev_close):
        problems = super().validate(parsed, d, prev_count, prev_close)
        missing = set(BENCHMARKS) - {r.instrument for r in parsed.rows}
        if missing:
            problems.append(f"benchmarks missing: {sorted(missing)}")
        return problems


SOURCES: dict[str, Source] = {s.name: s for s in (AmfiNav(), NseBhav(), NseIndices())}
