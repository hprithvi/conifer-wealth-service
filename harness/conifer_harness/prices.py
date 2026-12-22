"""Prices from the old portfolio_analyzer database, strictly read-only.

Every connection is put in read-only mode twice over: the session default and psycopg's
per-transaction READ ONLY. Postgres then refuses any INSERT, UPDATE, DELETE or DDL, so a bug here
cannot change the old database.

Mutual funds there are keyed by one ISIN per AMFI scheme code. A CAS can carry the scheme's other
ISIN (for example the IDCW-reinvestment one), so an ISIN without prices is looked up again by its
AMFI code from the instrument master.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

import pandas as pd

HISTORY_YEARS = 3

# The prices database files exchange-traded funds that came from the AMFI scheme list under
# asset_type 'mutual_fund'; their AMFI sub-category ("Other Scheme - Gold ETF", "Other Scheme -
# Other  ETFs") says what they are. Funds of funds that hold ETFs are "FoF ...", so they stay funds.
_ETF_CATEGORY = re.compile(r"\bETFs?\b", re.I)


def instrument_kind(asset_type: str | None, category: str | None) -> str:
    """mutual_fund | etf | stock, correcting ETFs that the database lists as mutual funds."""
    kind = asset_type or "mutual_fund"
    if kind == "mutual_fund" and category and _ETF_CATEGORY.search(category):
        return "etf"
    return kind


def _listing(
    isin: str,
    asset_type: str | None,
    symbol: str | None,
    name: str,
    category: str | None,
    scheme_name: str | None = None,
) -> Listing:
    kind = instrument_kind(asset_type, category)
    # ETF names in assets are exchange codes ("NIPINDETFNIFTYBEES"); AMFI's scheme name reads better.
    if kind == "etf" and scheme_name:
        name = scheme_name
    return Listing(isin, kind, symbol, name, category)


@dataclass(frozen=True)
class Listing:
    isin: str
    kind: str  # mutual_fund | etf | stock
    symbol: str | None
    name: str
    category: str | None = None  # AMFI sub-category for funds, e.g. "Debt Scheme - Liquid Fund"


class PriceSource(Protocol):
    def search(self, text: str, limit: int = 25) -> list[Listing]: ...
    def names(self, isins: Iterable[str]) -> dict[str, Listing]: ...
    def resolve(self, isins: Iterable[str]) -> dict[str, str]: ...
    def closes(self, isins: Iterable[str], start: date) -> pd.DataFrame: ...
    def date_range(self) -> tuple[date, date]: ...


def read_only_connect(url: str) -> Any:  # pragma: no cover - needs a database
    import psycopg

    conn = psycopg.connect(url, connect_timeout=15)
    configure_read_only(conn)
    return conn


def configure_read_only(conn: Any) -> None:
    conn.read_only = True  # psycopg starts every transaction with BEGIN READ ONLY
    with conn.cursor() as cur:
        cur.execute("set session characteristics as transaction read only")
        cur.execute("set statement_timeout = '60s'")
    conn.commit()


class PostgresPrices:
    def __init__(
        self, url: str, master_db: str | None = None, connect: Callable[[str], Any] = read_only_connect
    ):
        self.url, self._connect, self.master_db = url, connect, master_db
        self._conn: Any = None

    def _rows(self, sql: str, params: tuple) -> list[tuple]:
        if self._conn is None or getattr(self._conn, "closed", False):
            self._conn = self._connect(self.url)
        try:
            with self._conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
            self._conn.rollback()  # end the read-only transaction; there is nothing to commit
            return rows
        except Exception:
            self._conn.rollback()
            raise

    def search(self, text: str, limit: int = 25) -> list[Listing]:
        text = " ".join(text.split())[:60]
        if len(text) < 2:
            return []
        # Every word must appear in the name or symbol, in any order ("gold etf nippon" works).
        words = [w.replace("\\", "").replace("%", "").replace("_", "\\_") for w in text.split()[:6]]
        words = [w for w in words if w]
        if not words:
            return []
        word_sql = " and ".join(["(a.name ilike %s or a.symbol ilike %s)"] * len(words))
        params: list[Any] = [p for w in words for p in (f"%{w}%", f"%{w}%")]
        squashed = "".join(text.split()).upper()
        # word_sql holds only "%s" placeholders; every value is passed as a parameter.
        query = (
            "select a.isin, a.asset_type, a.symbol, a.name, mf.sub_category, mf.scheme_name from assets a "  # noqa: S608
            "left join mutual_funds mf on mf.isin = a.isin "
            f"where a.is_active is not false and (({word_sql}) or a.isin = %s) "
            "order by (upper(a.symbol) = %s) desc, (a.name ilike %s) desc, length(a.name), a.name limit %s"
        )
        rows = self._rows(query, (*params, squashed, squashed, f"{words[0]}%", limit))
        return [_listing(*r) for r in rows]

    def names(self, isins: Iterable[str]) -> dict[str, Listing]:
        isins = sorted(set(isins))
        if not isins:
            return {}
        rows = self._rows(
            "select a.isin, a.asset_type, a.symbol, a.name, mf.sub_category, mf.scheme_name from assets a "
            "left join mutual_funds mf on mf.isin = a.isin where a.isin = any(%s)",
            (isins,),
        )
        return {r[0]: _listing(*r) for r in rows}

    def date_range(self) -> tuple[date, date]:
        """Earliest and latest end-of-day price in the database."""
        (row,) = self._rows("select min(date), max(date) from price_history", ())
        return row[0], row[1]

    def resolve(self, isins: Iterable[str]) -> dict[str, str]:
        """Map each ISIN to the ISIN its prices are stored under (itself when it has prices)."""
        isins = sorted(set(isins))
        if not isins:
            return {}
        known = {r[0] for r in self._rows("select isin from assets where isin = any(%s)", (isins,))}
        out = {i: i for i in known}
        missing = [i for i in isins if i not in known]
        codes = amfi_codes(missing, self.master_db) if missing else {}
        if codes:
            rows = self._rows(
                "select scheme_code, isin from mutual_funds where scheme_code = any(%s)",
                (sorted(set(codes.values())),),
            )
            by_code = {str(c): i for c, i in rows}
            out.update({i: by_code[c] for i, c in codes.items() if c in by_code})
        return out

    def closes(self, isins: Iterable[str], start: date) -> pd.DataFrame:
        isins = sorted(set(isins))
        rows = self._rows(
            "select isin, date, close_price from price_history "
            "where isin = any(%s) and date >= %s and close_price > 0 order by date",
            (isins, start),
        )
        return to_frame(rows)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


def to_frame(rows: list[tuple]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["isin", "date", "close"])
    df["date"] = pd.to_datetime(df["date"])
    return df.pivot_table(index="date", columns="isin", values="close", aggfunc="last").sort_index()


def amfi_codes(isins: list[str], master_db: str | None) -> dict[str, str]:
    """AMFI scheme code for each fund ISIN, from casparser's read-only ISIN database."""
    if not master_db:
        from conifer.ingest.master import default_db_path

        master_db = str(default_db_path())
    db = sqlite3.connect(f"file:{master_db}?mode=ro", uri=True)
    try:
        marks = ",".join("?" * len(isins))
        rows = db.execute(
            f"select isin, amfi_code from scheme where isin in ({marks}) and amfi_code is not null",  # noqa: S608
            isins,
        ).fetchall()
    finally:
        db.close()
    return {i: str(c) for i, c in rows}


class FramePrices:
    """In-memory prices for tests and offline demos."""

    def __init__(self, closes: pd.DataFrame, listings: list[Listing], aliases: dict[str, str] | None = None):
        self.frame, self.listings, self.aliases = closes, {x.isin: x for x in listings}, aliases or {}

    def search(self, text: str, limit: int = 25) -> list[Listing]:
        t = text.lower()
        return [x for x in self.listings.values() if t in x.name.lower() or t in (x.symbol or "").lower()][
            :limit
        ]

    def names(self, isins: Iterable[str]) -> dict[str, Listing]:
        return {i: self.listings[i] for i in isins if i in self.listings}

    def resolve(self, isins: Iterable[str]) -> dict[str, str]:
        out = {}
        for i in isins:
            target = self.aliases.get(i, i)
            if target in self.frame.columns:
                out[i] = target
        return out

    def date_range(self) -> tuple[date, date]:
        return self.frame.index.min().date(), self.frame.index.max().date()

    def closes(self, isins: Iterable[str], start: date) -> pd.DataFrame:
        cols = [c for c in sorted(set(isins)) if c in self.frame.columns]
        f = self.frame[cols]
        return f[f.index >= pd.Timestamp(start)]
