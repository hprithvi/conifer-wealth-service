"""Three diversification scores, each on a 0-100 scale where higher means more diversified.

- Concentration: based on the Herfindahl-Hirschman index of holding weights. For the pilot it
  uses fund weights, not the stocks inside funds, and the report labels it that way.
- Volatility: how much portfolio volatility is below the weighted average volatility of its
  holdings (the diversification ratio).
- Correlation: how weakly the holdings move together, weighted by position size.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DiversificationScores:
    concentration: float
    volatility: float
    correlation: float
    effective_holdings: float
    diversification_ratio: float
    avg_correlation: float

    def to_dict(self) -> dict:
        return asdict(self)


def _weights_vector(weights: dict[str, float], columns: list[str]) -> np.ndarray:
    w = np.array([weights[c] for c in columns], dtype=float)
    if (w < 0).any():
        raise ValueError("weights cannot be negative")
    if not np.isclose(w.sum(), 1.0, atol=1e-6):
        raise ValueError(f"weights sum to {w.sum():.6f}, not 1")
    return w


def concentration_score(weights: dict[str, float]) -> tuple[float, float]:
    """Score and effective number of holdings (1 / HHI)."""
    w = _weights_vector(weights, list(weights))
    hhi = float((w ** 2).sum())
    n = len(w)
    score = 0.0 if n == 1 else 100.0 * (1.0 - hhi) / (1.0 - 1.0 / n)
    return round(score, 4), 1.0 / hhi


def volatility_score(asset_returns: pd.DataFrame, weights: dict[str, float]) -> tuple[float, float]:
    """Score and diversification ratio (weighted average volatility / portfolio volatility)."""
    cols = list(weights)
    w = _weights_vector(weights, cols)
    cov = asset_returns[cols].dropna().cov().to_numpy()
    asset_vol = np.sqrt(np.diag(cov))
    port_vol = float(np.sqrt(w @ cov @ w))
    if port_vol <= 0:
        raise ValueError("portfolio volatility is zero")
    ratio = float(w @ asset_vol) / port_vol
    return round(100.0 * (1.0 - 1.0 / ratio), 4), ratio


def correlation_score(asset_returns: pd.DataFrame, weights: dict[str, float]) -> tuple[float, float]:
    """Score and position-weighted average pairwise correlation."""
    cols = list(weights)
    w = _weights_vector(weights, cols)
    if len(cols) == 1:
        return 0.0, 1.0
    corr = asset_returns[cols].dropna().corr().to_numpy()
    pair_w = np.outer(w, w)
    np.fill_diagonal(pair_w, 0.0)
    avg = float((pair_w * corr).sum() / pair_w.sum())
    return round(50.0 * (1.0 - avg), 4), avg


def score_portfolio(asset_returns: pd.DataFrame, weights: dict[str, float]) -> DiversificationScores:
    conc, eff_n = concentration_score(weights)
    vol, ratio = volatility_score(asset_returns, weights)
    cor, avg = correlation_score(asset_returns, weights)
    return DiversificationScores(
        concentration=conc,
        volatility=vol,
        correlation=cor,
        effective_holdings=round(eff_n, 4),
        diversification_ratio=round(ratio, 6),
        avg_correlation=round(avg, 6),
    )
