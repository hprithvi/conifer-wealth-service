import numpy as np
import pandas as pd
import pytest

from conifer.engine import metrics
from conifer.engine.diversification import (
    average_correlation,
    independence_score,
    offset_score,
    score_portfolio,
    spread_score,
)

# Correlations from the Streamlit sample report (gold FoF, large, small, mid cap), 25% each.
SAMPLE_CORR = np.array([
    [1, 0.16, 0.114, 0.089],
    [0.16, 1, 0.767, 0.719],
    [0.114, 0.767, 1, 0.741],
    [0.089, 0.719, 0.741, 1],
])


@pytest.mark.parametrize(("n", "expected"), [(1, 0.0), (2, 50.0), (4, 75.0), (10, 90.0)])
def test_spread_of_equal_holdings(n, expected):
    score, eff = spread_score({str(i): 1 / n for i in range(n)})
    assert score == pytest.approx(expected)
    assert eff == pytest.approx(n)


def test_spread_does_not_reward_few_equal_holdings_with_100():
    score, _ = spread_score({"A": 0.5, "B": 0.5})
    assert score == pytest.approx(50.0)


def test_lumpy_portfolio_spreads_less():
    even, _ = spread_score({"A": 0.4, "B": 0.3, "C": 0.3})
    lumpy, _ = spread_score({"A": 0.8, "B": 0.1, "C": 0.1})
    assert lumpy < even


def test_independence_of_sample_report_portfolio():
    avg = average_correlation(SAMPLE_CORR, np.full(4, 0.25))
    assert avg == pytest.approx(0.431667, abs=1e-6)
    assert 100 * (1 - avg) == pytest.approx(56.83, abs=0.01)


def test_identical_assets_have_zero_independence_and_zero_offset():
    r = pd.Series(np.random.default_rng(1).normal(0, 0.01, 500))
    df = pd.DataFrame({"A": r, "B": r})
    indep, avg = independence_score(df, {"A": 0.5, "B": 0.5})
    offset, ratio = offset_score(df, {"A": 0.5, "B": 0.5})
    assert avg == pytest.approx(1.0)
    assert indep == pytest.approx(0.0, abs=1e-6)
    assert ratio == pytest.approx(1.0)
    assert offset == pytest.approx(0.0, abs=1e-6)


def test_uncorrelated_assets_are_nearly_fully_independent():
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"A": rng.normal(0, 0.01, 4000), "B": rng.normal(0, 0.01, 4000)})
    indep, avg = independence_score(df, {"A": 0.5, "B": 0.5})
    assert abs(avg) < 0.05
    assert indep == pytest.approx(100.0, abs=5)


def test_negatively_correlated_assets_cap_at_100():
    r = pd.Series(np.random.default_rng(3).normal(0, 0.01, 500))
    df = pd.DataFrame({"A": r, "B": -r + 1e-5})
    indep, _ = independence_score(df, {"A": 0.5, "B": 0.5})
    assert indep == 100.0


def test_two_equal_uncorrelated_assets_offset_about_29():
    # Equal vols, zero correlation: portfolio vol = avg vol / sqrt(2), so offset = 1 - 1/sqrt(2).
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"A": rng.normal(0, 0.01, 20000), "B": rng.normal(0, 0.01, 20000)})
    offset, _ = offset_score(df, {"A": 0.5, "B": 0.5})
    assert offset == pytest.approx(100 * (1 - 1 / np.sqrt(2)), abs=2)


def test_single_holding_scores_zero_everywhere(returns):
    col = returns.columns[0]
    s = score_portfolio(returns[[col]], {col: 1.0})
    assert (s.spread, s.independence, s.offset) == (0.0, 0.0, 0.0)


def test_negative_weights_rejected():
    with pytest.raises(ValueError, match="negative"):
        spread_score({"A": 1.2, "B": -0.2})


def test_score_portfolio_returns_all_three_higher_is_better(returns, weights):
    s = score_portfolio(returns, weights)
    for v in (s.spread, s.independence, s.offset):
        assert 0 <= v <= 100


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


def test_risk_shares_of_independent_holdings_follow_weight_times_volatility_squared():
    # Uncorrelated, equal weights, B twice as volatile as A: variances 1 and 4, so 20% and 80%.
    r = pd.DataFrame({"A": [1, 1, -1, -1], "B": [2, -2, 2, -2]}) / 100
    assert metrics.risk_shares(r, {"A": 0.5, "B": 0.5}) == pytest.approx({"A": 0.2, "B": 0.8})


def test_risk_shares_add_to_one_and_an_offsetting_holding_is_negative():
    r = pd.DataFrame({"A": [0.02, -0.02, 0.01, -0.01], "B": [-0.01, 0.01, -0.005, 0.005]})
    shares = metrics.risk_shares(r, {"A": 0.8, "B": 0.2})
    assert sum(shares.values()) == pytest.approx(1.0)
    assert shares["B"] < 0 < 1 < shares["A"]


def test_risk_shares_need_some_movement():
    with pytest.raises(ValueError, match="volatility is zero"):
        metrics.risk_shares(pd.DataFrame({"A": [0.0] * 5}), {"A": 1.0})
