"""The landing page's try-it-yourself portfolio: prices for its short list of holdings, ready to
analyse any mix of them without another trip to the database."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from conifer_harness.analysis import (
    MAX_FILL_DAYS,
    AnalysisError,
    PortfolioAnalysis,
    _usable_columns,
    adjust_for_splits,
    analyse_portfolio,
)
from conifer_harness.landing import MIX_START, MixHolding
from conifer_harness.prices import HISTORY_YEARS, FramePrices, PriceSource

LATE_START_DAYS = 30  # a holding whose prices begin later than this would shorten everyone's history


@dataclass
class MixPrices:
    prices: FramePrices
    offered: list[int]  # positions in the short list that have good enough prices


def load(holdings: list[MixHolding], source: PriceSource, as_of: date) -> MixPrices:
    """Prices for the whole list, on the days when every offered holding has one. Sharing the days
    means the starting portfolio's figures stay the same whatever it is compared with."""
    isins = [h.isin for h in holdings]
    mapping = source.resolve(isins)
    closes = source.closes(set(mapping.values()), as_of - timedelta(days=365 * HISTORY_YEARS))
    if closes.empty:
        raise AnalysisError("None of the holdings have prices in the database.")
    closes = closes[closes.index <= pd.Timestamp(as_of)].copy()
    for col in closes.columns:
        if col.startswith("INE"):
            closes[col] = adjust_for_splits(closes[col])[0].reindex(closes.index)
    usable, _, _ = _usable_columns(closes, dict.fromkeys(isins, 1.0), mapping)
    latest_start = closes.index.min() + pd.Timedelta(days=LATE_START_DAYS)
    cols = [c for c in usable if closes[c].first_valid_index() <= latest_start]
    offered = [k for k, isin in enumerate(isins) if mapping.get(isin) in cols]
    if not set(MIX_START) <= set(offered):
        raise AnalysisError("A holding in the starting portfolio has no usable prices.")
    frame = closes[cols].ffill(limit=MAX_FILL_DAYS).dropna()
    return MixPrices(FramePrices(frame, [], aliases=mapping), offered)


def analyse_mix(
    holdings: list[MixHolding], mix: Collection[int], loaded: MixPrices, seed: int, risk_free: float
) -> PortfolioAnalysis:
    """The chosen holdings in equal parts. The order they were picked in makes no difference."""
    weights = {holdings[k].isin: 1 / len(mix) for k in sorted(mix)}
    return analyse_portfolio(weights, loaded.prices, seed=seed, risk_free=risk_free).current
