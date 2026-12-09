"""Shared fixtures. All synthetic data is generated from fixed seeds so tests are repeatable."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent / "golden"


def make_prices(
    seed: int, days: int = 750, drift: float = 0.0004, vol: float = 0.012, start: float = 100.0
) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2023-01-02", periods=days)
    rets = rng.normal(drift, vol, size=days)
    return pd.Series(start * np.cumprod(1 + rets), index=idx)


@pytest.fixture
def prices() -> pd.DataFrame:
    """Three synthetic assets with different volatility, partly correlated."""
    a = make_prices(1)
    b = make_prices(2, vol=0.018)
    rng = np.random.default_rng(3)
    c_rets = 0.6 * a.pct_change().fillna(0) + 0.4 * rng.normal(0.0003, 0.01, len(a))
    c = pd.Series(100 * np.cumprod(1 + c_rets.to_numpy()), index=a.index)
    return pd.DataFrame({"FUND_A": a, "FUND_B": b, "FUND_C": c})


@pytest.fixture
def returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change().dropna()


@pytest.fixture
def weights() -> dict[str, float]:
    return {"FUND_A": 0.5, "FUND_B": 0.3, "FUND_C": 0.2}


MASTER_ROWS_SCHEME = [
    # name, isin, amfi, sebi_category
    (
        "PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN GROWTH",
        "INF879O01027",
        "122639",
        "Equity Scheme - Flexi Cap Fund",
    ),
    ("PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN - IDCW PAYOUT", "INF879O01290", "122640", None),
    ("SBI SMALL CAP FUND REGULAR GROWTH", "INF200K01T28", "125494", "Equity Scheme - Small Cap Fund"),
    ("SBI SMALL CAP FUND REGULAR IDCW PAYOUT", "INF200K01T36", "125495", "Equity Scheme - Small Cap Fund"),
    ("SBI SMALL CAP FUND - DIRECT PLAN - GROWTH", "INF200K01T51", "125497", "Equity Scheme - Small Cap Fund"),
    ("HDFC GOLD ETF", "INF179K01CN1", "113434", None),
    ("ICICI PRUDENTIAL GOLD ETF FOF - GROWTH", "INF109K01TK8", "115920", "Other Scheme - FoF Domestic"),
    ("NEW SCHEME WITHOUT CATEGORY - DIRECT PLAN - GROWTH", "INF000X01001", "999001", None),
]
MASTER_ROWS_ISIN = [
    # isin, name, issuer, type, status, symbol
    (
        "INE040A01034",
        "HDFC BANK LIMITED EQ NEW FV RE. 1/-",
        "HDFC BANK LIMITED",
        "EQUITY SHARES",
        "ACTIVE",
        "HDFCBANK",
    ),
    ("INE009A01021", "INFOSYS LIMITED EQ FV RS 5", "INFOSYS LIMITED", "EQUITY SHARES", "ACTIVE", "INFY"),
    ("INE001A07SC1", "SOME BANK NCD 2030", "SOME BANK", "DEBENTURE", "ACTIVE", None),
]


@pytest.fixture
def master(tmp_path):
    """A tiny instrument master with the same schema as casparser-isin's database."""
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
        MASTER_ROWS_SCHEME,
    )
    db.executemany("insert into isin values (?,?,?,?,?,?,'NSE','2026-06-09')", MASTER_ROWS_ISIN)
    db.commit()
    db.close()
    return InstrumentMaster(path)
