import numpy as np
import pandas as pd
import pytest

from conifer.engine import metrics
from conifer.engine.diversification import (
    concentration_score,
    correlation_score,
    score_portfolio,
    volatility_score,
)


def test_equal_weights_score_100_on_concentration():
    score, eff = concentration_score({"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.25})
    assert score == pytest.approx(100.0)
    assert eff == pytest.approx(4.0)


def test_single_holding_scores_zero_on_concentration():
    score, eff = concentration_score({"A": 1.0})
    assert score == 0.0
    assert eff == 1.0


def test_concentrated_portfolio_scores_lower():
    spread, _ = concentration_score({"A": 0.4, "B": 0.3, "C": 0.3})
    lumpy, _ = concentration_score({"A": 0.8, "B": 0.1, "C": 0.1})
    assert lumpy < spread


def test_identical_assets_have_no_volatility_benefit():
    r = pd.Series(np.random.default_rng(1).normal(0, 0.01, 500))
    df = pd.DataFrame({"A": r, "B": r})
    score, ratio = volatility_score(df, {"A": 0.5, "B": 0.5})
    assert ratio == pytest.approx(1.0)
    assert score == pytest.approx(0.0, abs=1e-6)


def test_uncorrelated_assets_score_higher_on_correlation():
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"A": rng.normal(0, 0.01, 2000), "B": rng.normal(0, 0.01, 2000)})
    score, avg = correlation_score(df, {"A": 0.5, "B": 0.5})
    assert abs(avg) < 0.1
    assert score == pytest.approx(50.0, abs=5)


def test_negative_weights_rejected():
    with pytest.raises(ValueError, match="negative"):
        concentration_score({"A": 1.2, "B": -0.2})


def test_score_portfolio_returns_all_three(returns, weights):
    s = score_portfolio(returns, weights)
    assert 0 <= s.concentration <= 100
    assert 0 <= s.volatility <= 100
    assert 0 <= s.correlation <= 100


def test_max_drawdown_known_value():
    r = pd.Series([0.10, -0.50, 0.20])  # 1.0 -> 1.1 -> 0.55 -> 0.66
    assert metrics.max_drawdown(r) == pytest.approx(0.5)


def test_annual_return_of_flat_series_is_zero():
    assert metrics.annual_return(pd.Series([0.0] * 252)) == pytest.approx(0.0)


def test_sharpe_requires_positive_volatility():
    with pytest.raises(ValueError):
        metrics.sharpe_ratio(0.1, 0.0, 0.065)


def test_projected_sharpe_known_value():
    # 12-month median return of 10%, volatility 20%, risk-free 5% -> (0.10 - 0.05) / 0.20
    assert metrics.projected_sharpe(0.10, 12, 0.20, 0.05) == pytest.approx(0.25)
