import pytest

from conifer_harness.analysis import AnalysisError, compare_portfolios
from tests.conftest import AS_OF

CURRENT = {"INF879O01027": 0.6, "INE040A01034": 0.4}
MODEL = {"INF879O01027": 0.3, "INF200K01T51": 0.2, "INF179K01CN1": 0.2, "INE009A01021": 0.3}


def run(prices, current=CURRENT, model=MODEL, **kw):
    kw.setdefault("seed", 11)
    return compare_portfolios(current, model, prices, horizon_months=12, simulations=2_000, as_of=AS_OF, **kw)


def test_comparison_is_reproducible_with_its_seed(prices):
    a, b = run(prices), run(prices)
    assert a.seed == b.seed == 11
    assert a.current.simulation == b.current.simulation and a.model.simulation == b.model.simulation
    assert a.sentence == b.sentence


def test_both_sides_share_seed_and_history(prices):
    r = run(prices)
    for side in (r.current, r.model):
        assert side.simulation["seed"] == r.seed
        assert (side.simulation["history_start"], side.simulation["history_end"]) == (
            r.history_start,
            r.history_end,
        )
        assert side.simulation["p10"] < side.simulation["p50"] < side.simulation["p90"]
        assert 0 <= side.diversification["spread"] <= 100
        assert side.annual_volatility > 0 and 0 <= side.max_drawdown < 1
    assert r.prices_as_of == str(AS_OF)
    assert r.verdict in ("more risky", "less risky", "about equally risky")
    assert r.sentence.endswith("This is analysis, not investment advice.")


def test_more_holdings_spread_better(prices):
    r = run(prices)
    assert r.model.diversification["spread"] > r.current.diversification["spread"]


def test_holding_without_prices_is_left_out_and_reported(prices):
    r = run(prices, current={"INF879O01027": 0.5, "INE040A01034": 0.25, "INE999X99999": 0.25})
    assert r.current.coverage == pytest.approx(0.75)
    assert [e.isin for e in r.current.excluded] == ["INE999X99999"]
    assert sum(r.current.weights.values()) == pytest.approx(1.0)
    assert "left out" in r.current.warnings[0]


def test_alias_isin_uses_the_schemes_prices(prices):
    r = run(prices, current={"INF879O01290": 1.0})
    assert r.current.coverage == 1.0 and r.current.excluded == []


def test_nothing_priced_is_an_error(prices):
    with pytest.raises(AnalysisError, match="usable prices|no prices|None of"):
        run(prices, current={"INE999X99999": 1.0})


def test_short_shared_history_is_an_error(prices):
    prices.frame = prices.frame.iloc[-200:]
    with pytest.raises(AnalysisError):
        run(prices)


def test_worst_case_only_verdict(prices):
    r = run(prices, worst_case_only=True)
    assert set(r.worse_on + r.better_on) <= {"bad-case (10th percentile) return"}


def test_unadjusted_bonus_is_scaled_and_noted(prices):
    f = prices.frame.copy()
    day = f.index[500]
    f.loc[f.index >= day, "INE040A01034"] /= 2  # a 1:1 bonus the feed didn't adjust for
    prices.frame = f
    r = run(prices)
    note = [w for w in r.current.warnings if "1:1 bonus" in w]
    assert note and str(day.date()) in note[0]
    clean = run(
        type(prices)(
            prices.frame.assign(INE040A01034=f["INE040A01034"].where(f.index >= day, f["INE040A01034"] / 2)),
            list(prices.listings.values()),
        )
    )
    assert r.current.max_drawdown == pytest.approx(clean.current.max_drawdown, rel=1e-9)
    assert r.current.max_drawdown < 0.45


def test_ordinary_fall_is_not_treated_as_a_split():
    import pandas as pd

    from conifer_harness.analysis import adjust_for_splits

    s = pd.Series([100.0, 100.0, 62.0, 61.0], index=pd.bdate_range("2026-01-01", periods=4))
    out, notes = adjust_for_splits(s)
    assert notes == [] and out.equals(s)


def test_holding_whose_prices_stopped_is_left_out(prices):
    f = prices.frame.copy()
    f.loc[f.index > f.index[-40], "INF200K01T51"] = float("nan")
    prices.frame = f
    r = run(prices)
    [e] = r.model.excluded
    assert e.isin == "INF200K01T51" and "prices stop on" in e.reason
    assert r.history_end == str(AS_OF)
