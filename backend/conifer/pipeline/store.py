"""Where loaded prices and the load log live.

The same SQL runs on SQLite (tests and local runs) and Postgres (Supabase). Every write is an
upsert keyed by source, instrument and date, so re-running a day replaces it instead of
duplicating it, and a day's prices and its log entry are committed together or not at all.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from conifer.pipeline.sources import PriceRow

SCHEMA = Path(__file__).parents[1] / "db" / "market_data.sql"


class Store:
    def __init__(self, conn: Any, dialect: str):
        if dialect not in ("sqlite", "postgres"):
            raise ValueError("dialect must be sqlite or postgres")
        self.conn, self.dialect = conn, dialect

    # -- construction -----------------------------------------------------------------------
    @classmethod
    def sqlite(cls, path: str | Path = ":memory:") -> Store:
        conn = sqlite3.connect(str(path), check_same_thread=False)  # API handlers run in a thread pool
        ddl = "\n".join(
            ln for ln in SCHEMA.read_text().splitlines() if not ln.lower().startswith("alter table")
        )  # no row-level security in SQLite
        conn.executescript(
            ddl.replace("timestamptz", "text")
            .replace("default now()", "default ''")
            .replace("double precision", "real")
        )
        return cls(conn, "sqlite")

    @classmethod
    def postgres(cls, url: str) -> Store:  # pragma: no cover - exercised against Supabase
        import psycopg

        return cls(psycopg.connect(url), "postgres")

    @classmethod
    def from_url(cls, url: str) -> Store:
        if url.startswith("sqlite:///"):
            return cls.sqlite(url.removeprefix("sqlite:///"))
        if url.startswith(("postgres://", "postgresql://")):
            return cls.postgres(url)  # pragma: no cover
        raise ValueError("database URL must start with sqlite:/// or postgresql://")

    # -- helpers ----------------------------------------------------------------------------
    def _sql(self, q: str) -> str:
        return q.replace("?", "%s") if self.dialect == "postgres" else q

    def _d(self, d: date) -> Any:
        return d.isoformat() if self.dialect == "sqlite" else d

    @staticmethod
    def _to_date(v: Any) -> date | None:
        if v is None:
            return None
        return v if isinstance(v, date) else date.fromisoformat(str(v))

    def _now(self) -> Any:
        now = datetime.now(timezone.utc)  # noqa: UP017
        return now.isoformat() if self.dialect == "sqlite" else now

    def _one(self, q: str, *args: Any) -> Any:
        cur = self.conn.cursor()
        cur.execute(self._sql(q), args)
        return cur.fetchone()

    # -- reads ------------------------------------------------------------------------------
    def log_entry(self, source: str, d: date) -> tuple[str, int] | None:
        row = self._one(
            "select status, runs from load_log where source = ? and trade_date = ?", source, self._d(d)
        )
        return (row[0], int(row[1])) if row else None

    def last_ok(self, source: str) -> date | None:
        row = self._one("select max(trade_date) from load_log where source = ? and status = 'ok'", source)
        return self._to_date(row[0]) if row else None

    def last_ok_count(self, source: str, before: date) -> int | None:
        row = self._one(
            "select rows_loaded from load_log where source = ? and status = 'ok' and trade_date < ? "
            "order by trade_date desc limit 1",
            source,
            self._d(before),
        )
        return int(row[0]) if row else None

    def previous_closes(self, source: str, before: date) -> dict[str, float]:
        row = self._one(
            "select max(trade_date) from daily_prices where source = ? and trade_date < ?",
            source,
            self._d(before),
        )
        if not row or row[0] is None:
            return {}
        cur = self.conn.cursor()
        cur.execute(
            self._sql("select instrument, close from daily_prices where source = ? and trade_date = ?"),
            (source, row[0]),
        )
        return {i: float(c) for i, c in cur.fetchall()}

    def count_prices(self, source: str, d: date) -> int:
        return int(
            self._one(
                "select count(*) from daily_prices where source = ? and trade_date = ?", source, self._d(d)
            )[0]
        )

    # -- writes -----------------------------------------------------------------------------
    def _log(self, cur: Any, source: str, d: date, status: str, rows: int, runs: int, message: str) -> None:
        cur.execute(
            self._sql(
                "insert into load_log (source, trade_date, status, rows_loaded, runs, message, updated_at) "
                "values (?, ?, ?, ?, ?, ?, ?) on conflict (source, trade_date) do update set "
                "status = excluded.status, rows_loaded = excluded.rows_loaded, runs = excluded.runs, "
                "message = excluded.message, updated_at = excluded.updated_at"
            ),
            (source, self._d(d), status, rows, runs, message[:500], self._now()),
        )

    def record(self, source: str, d: date, status: str, runs: int, message: str = "") -> None:
        cur = self.conn.cursor()
        self._log(cur, source, d, status, 0, runs, message)
        self.conn.commit()

    def load_day(self, source: str, d: date, rows: Iterable[PriceRow], runs: int, message: str = "") -> int:
        """Replace this source's prices for the day and mark it ok, in one transaction."""
        rows = list(rows)
        cur = self.conn.cursor()
        try:
            cur.execute(
                self._sql("delete from daily_prices where source = ? and trade_date = ?"),
                (source, self._d(d)),
            )
            cur.executemany(
                self._sql(
                    "insert into daily_prices (source, instrument, trade_date, close, div_yield, loaded_at) "
                    "values (?, ?, ?, ?, ?, ?)"
                ),
                [
                    (source, r.instrument, self._d(r.trade_date), r.close, r.div_yield, self._now())
                    for r in rows
                ],
            )
            self._log(cur, source, d, "ok", len(rows), runs, message)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return len(rows)

    def quarantine(self, source: str, d: date, sha256: str, size: int, reasons: list[str], runs: int) -> None:
        cur = self.conn.cursor()
        cur.execute(
            self._sql(
                "insert into quarantine (source, trade_date, received_at, sha256, size_bytes, reasons) "
                "values (?, ?, ?, ?, ?, ?) on conflict (source, trade_date, sha256) do nothing"
            ),
            (source, self._d(d), self._now(), sha256, size, "; ".join(reasons)),
        )
        self._log(cur, source, d, "quarantined", 0, runs, "; ".join(reasons))
        self.conn.commit()
