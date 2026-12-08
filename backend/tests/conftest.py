"""Shared fixtures. All synthetic data is generated from fixed seeds so tests are repeatable."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = Path(__file__).parent / "golden"


def make_prices(seed: int, days: int = 750, drift: float = 0.0004, vol: float = 0.012,
                start: float = 100.0) -> pd.Series:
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
