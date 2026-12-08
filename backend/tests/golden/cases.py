"""Fixed inputs whose outputs are locked in expected.json."""

import numpy as np
import pandas as pd

from conifer.engine import metrics
from conifer.engine.compare import RiskProfile, compare
from conifer.engine.diversification import score_portfolio
from conifer.engine.simulation import portfolio_daily_returns, simulate
from tests.conftest import make_prices

DECIMALS = 10


def _round(obj):
    if isinstance(obj, float):
        return round(obj, DECIMALS)
    if isinstance(obj, dict):
        return {k: _round(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v) for v in obj]
    return obj


def _inputs():
    a = make_prices(1)
    b = make_prices(2, vol=0.018)
    rng = np.random.default_rng(3)
    c_rets = 0.6 * a.pct_change().fillna(0) + 0.4 * rng.normal(0.0003, 0.01, len(a))
    c = pd.Series(100 * np.cumprod(1 + c_rets.to_numpy()), index=a.index)
    prices = pd.DataFrame({"FUND_A": a, "FUND_B": b, "FUND_C": c})
    weights = {"FUND_A": 0.5, "FUND_B": 0.3, "FUND_C": 0.2}
    return prices.pct_change().dropna(), weights


def compute_cases() -> dict:
    returns, weights = _inputs()
    port = portfolio_daily_returns(returns, weights)
    out = {
        "diversification": score_portfolio(returns, weights).to_dict(),
        "annual_volatility": metrics.annual_volatility(port),
        "annual_return": metrics.annual_return(port),
        "max_drawdown": metrics.max_drawdown(port),
    }
    for months in (1, 12, 60):
        out[f"simulation_{months}m"] = simulate(port, months, 5_000, seed=20261209).to_dict()
    model = RiskProfile(0.22, -0.15, 0.35, 45)
    current = RiskProfile(0.18, -0.10, 0.30, 60)
    c = compare(model, current)
    out["comparison"] = {"verdict": c.verdict.value, "sentence": c.sentence}
    return _round(out)
