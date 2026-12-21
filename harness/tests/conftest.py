"""Fixtures for the harness tests. All data is made up; no real statement or person appears."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HARNESS = Path(__file__).resolve().parents[1]
ROOT = HARNESS.parent
sys.path.insert(0, str(HARNESS))

_spec = importlib.util.spec_from_file_location("backend_conftest", ROOT / "backend" / "tests" / "conftest.py")
backend_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(backend_conftest)

from conifer_harness.prices import FramePrices, Listing  # noqa: E402

AS_OF = date(2026, 12, 18)


@pytest.fixture
def master(tmp_path):
    """The backend's tiny instrument master, with AMFI codes."""
    import sqlite3

    from conifer.ingest.master import InstrumentMaster

    path = tmp_path / "isin.db"
    db = sqlite3.connect(path)
    db.execute(
        "create table scheme(id integer primary key, name, isin, amfi_code, type, rta, rta_code, "
        "amc_code, sebi_category, last_seen)"
    )
    db.execute(
        "create table isin(isin not null primary key, name, issuer, type, status, symbol, exchange, "
        "last_seen)"
    )
    db.executemany(
        "insert into scheme(name, isin, amfi_code, sebi_category, last_seen) values (?,?,?,?,'2026-06-09')",
        backend_conftest.MASTER_ROWS_SCHEME,
    )
    db.executemany(
        "insert into isin values (?,?,?,?,?,?,'NSE','2026-06-09')", backend_conftest.MASTER_ROWS_ISIN
    )
    db.commit()
    db.close()
    m = InstrumentMaster(path)
    m.path = str(path)
    return m


def synthetic_closes(isins: list[str], days: int = 800, end: date = AS_OF) -> pd.DataFrame:
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=days)
    rng = np.random.default_rng(42)
    market = rng.normal(0.0004, 0.009, days)
    cols = {}
    for n, isin in enumerate(isins):
        own = rng.normal(0.0002 * (n % 3), 0.006 + 0.004 * (n % 4), days)
        beta = [1.0, 0.4, 0.0, 1.3, 0.8][n % 5]
        cols[isin] = 100 * np.cumprod(1 + beta * market + own)
    return pd.DataFrame(cols, index=idx)


ISINS = {
    "INF879O01027": ("mutual_fund", "PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN GROWTH"),
    "INF200K01T51": ("mutual_fund", "SBI SMALL CAP FUND - DIRECT PLAN - GROWTH"),
    "INF179K01CN1": ("etf", "HDFC GOLD ETF"),
    "INE040A01034": ("stock", "HDFC Bank Limited"),
    "INE009A01021": ("stock", "Infosys Limited"),
}


@pytest.fixture
def prices() -> FramePrices:
    listings = [Listing(i, k, None, n) for i, (k, n) in ISINS.items()]
    return FramePrices(synthetic_closes(list(ISINS)), listings, aliases={"INF879O01290": "INF879O01027"})
