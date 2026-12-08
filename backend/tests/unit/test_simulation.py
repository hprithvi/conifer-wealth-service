import pandas as pd
import pytest

from conifer.engine.simulation import portfolio_daily_returns, simulate


def test_same_seed_gives_identical_results(returns, weights):
    port = portfolio_daily_returns(returns, weights)
    a = simulate(port, 12, 2_000, seed=42)
    b = simulate(port, 12, 2_000, seed=42)
    assert a == b


def test_different_seeds_differ(returns, weights):
    port = portfolio_daily_returns(returns, weights)
    assert simulate(port, 12, 2_000, seed=1).p50 != simulate(port, 12, 2_000, seed=2).p50


def test_seed_is_recorded_when_not_given(returns, weights):
    port = portfolio_daily_returns(returns, weights)
    result = simulate(port, 6, 1_000)
    assert 0 <= result.seed < 2**32
    replay = simulate(port, 6, 1_000, seed=result.seed)
    assert replay.p50 == result.p50


def test_percentiles_are_ordered(returns, weights):
    r = simulate(portfolio_daily_returns(returns, weights), 24, 2_000, seed=7)
    assert r.p10 < r.p50 < r.p90


def test_longer_horizon_widens_range(returns, weights):
    port = portfolio_daily_returns(returns, weights)
    short = simulate(port, 3, 2_000, seed=7)
    long = simulate(port, 36, 2_000, seed=7)
    assert (long.p90 - long.p10) > (short.p90 - short.p10)


def test_chunking_does_not_change_results(returns, weights):
    port = portfolio_daily_returns(returns, weights)
    assert simulate(port, 12, 3_000, seed=5, chunk=500) == simulate(port, 12, 3_000, seed=5, chunk=3_000)


@pytest.mark.parametrize("months", [0, 61])
def test_horizon_limits(returns, weights, months):
    with pytest.raises(ValueError, match="horizon"):
        simulate(portfolio_daily_returns(returns, weights), months, 1_000, seed=1)


def test_too_few_simulations_rejected(returns, weights):
    with pytest.raises(ValueError, match="simulations"):
        simulate(portfolio_daily_returns(returns, weights), 12, 50, seed=1)


def test_too_little_history_rejected():
    s = pd.Series([0.01] * 10, index=pd.bdate_range("2024-01-01", periods=10))
    with pytest.raises(ValueError, match="days of returns"):
        simulate(s, 1, 1_000, seed=1)


def test_weights_must_sum_to_one(returns):
    with pytest.raises(ValueError, match="sum"):
        portfolio_daily_returns(returns, {"FUND_A": 0.5, "FUND_B": 0.3})


def test_unknown_asset_rejected(returns):
    with pytest.raises(ValueError, match="no returns"):
        portfolio_daily_returns(returns, {"MISSING": 1.0})


def test_history_dates_recorded(returns, weights):
    r = simulate(portfolio_daily_returns(returns, weights), 12, 1_000, seed=1)
    assert r.history_start == str(returns.index[0].date())
    assert r.history_end == str(returns.index[-1].date())
