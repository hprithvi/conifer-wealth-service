"""Prices and analysis behind the landing page's try-it-yourself portfolio."""

import numpy as np
import pytest

from conifer_harness import landing, playground
from conifer_harness.analysis import AnalysisError
from conifer_harness.prices import FramePrices
from tests.conftest import AS_OF, synthetic_closes

LIST = landing.MIX_HOLDINGS


@pytest.fixture
def closes():
    return synthetic_closes([h.isin for h in LIST])


def mix(loaded, *picks):
    return playground.analyse_mix(LIST, picks, loaded, seed=1, risk_free=0.06)


def test_equal_parts_and_order_makes_no_difference(closes):
    loaded = playground.load(LIST, FramePrices(closes, []), AS_OF)
    assert loaded.offered == list(range(len(LIST)))
    a, b = mix(loaded, 0, 4, 7), mix(loaded, 7, 0, 4)
    assert a.simulation == b.simulation and set(a.weights.values()) == {1 / 3}


def test_a_holding_with_old_or_short_prices_is_not_offered(closes):
    closes.loc[closes.index[-30] :, LIST[8].isin] = np.nan  # stopped trading
    closes.loc[: closes.index[-300], LIST[9].isin] = np.nan  # listed late
    loaded = playground.load(LIST, FramePrices(closes.drop(columns=LIST[10].isin), []), AS_OF)
    assert not {8, 9, 10} & set(loaded.offered) and len(loaded.offered) == len(LIST) - 3
    assert loaded.prices.frame.index.max() == closes.index.max()  # the others keep all their days
    assert len(loaded.prices.frame) > 700


def test_every_mix_uses_the_same_days(closes):
    closes.loc[closes.index[100:120], LIST[12].isin] = np.nan
    loaded = playground.load(LIST, FramePrices(closes, []), AS_OF)
    assert not loaded.prices.frame.isna().any().any()


def test_no_widget_without_the_starting_portfolio(closes):
    with pytest.raises(AnalysisError):
        playground.load(LIST, FramePrices(closes.drop(columns=LIST[0].isin), []), AS_OF)
