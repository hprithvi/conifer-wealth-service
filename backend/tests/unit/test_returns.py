"""Moves across a price gap are left out of the returns the simulation draws from."""

import numpy as np
import pandas as pd

from conifer.engine.returns import MAX_RETURN_GAP_DAYS, gap_safe_returns


def _prices(days=120, seed=1):
    idx = pd.bdate_range("2025-01-01", periods=days)
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, days)), index=idx)


def test_a_jump_after_a_15_day_gap_is_not_in_the_pool():
    s = _prices()
    s = s.drop(s.index[50:61])  # 11 trading days missing: about 15 calendar days
    s.iloc[50:] *= 1.4  # and the price is 40% higher when it comes back
    r = gap_safe_returns(s.to_frame("A"))
    assert r.returns["A"].max() < 0.1  # the +40% move is gone
    assert r.dropped_rows == 1 and len(r.dropped["A"]) == 1
    assert (r.dropped["A"][0] - s.index[49]).days > MAX_RETURN_GAP_DAYS


def test_a_4_day_holiday_gap_is_kept():
    s = _prices()
    s = s.drop(s.index[50:52])  # Thursday and Friday off: 4 calendar days
    r = gap_safe_returns(s.to_frame("A"))
    assert r.dropped_rows == 0 and len(r.returns) == len(s) - 1


def test_one_holdings_gap_drops_the_whole_row():
    a, b = _prices(seed=1), _prices(seed=2)
    b = b.drop(b.index[50:61])
    closes = pd.concat({"A": a, "B": b}, axis=1)
    r = gap_safe_returns(closes, fill_days=5)
    # B's prices stop for longer than can be carried forward, so A's move across those dates goes too
    assert r.dropped_rows == 1 and "B" in r.dropped
    assert r.dropped["B"][0] not in r.returns.index  # A's return that day is gone too
    assert not r.returns.isna().any().any()
    # A's own returns away from the gap are untouched
    common = r.returns.index
    assert np.allclose(r.returns["A"], a.pct_change().reindex(common))


def test_without_gaps_it_matches_plain_returns():
    s = _prices()
    r = gap_safe_returns(s.to_frame("A"))
    assert np.allclose(r.returns["A"], s.pct_change().dropna())
