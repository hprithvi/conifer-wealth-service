"""Three diversification scores, each 0-100 where higher is always better.

- Spread: is the money split across many holdings or piled into a few?
  100 x (1 - sum of squared weights). One holding scores 0, four equal holdings 75, ten 90.
  Uses fund weights, not the stocks inside funds, and the report says so.
- Independence: do the holdings rise and fall on different days, or together?
  100 x (1 - position-weighted average pairwise correlation), clipped to 0-100.
- Offset: how much of the holdings' ups and downs cancel out?
  100 x (1 - portfolio volatility / weighted average volatility of the holdings).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DiversificationScores:
    spread: float
    independence: float
    offset: float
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


def _clip(score: float) -> float:
    return round(min(100.0, max(0.0, score)), 4)


def spread_score(weights: dict[str, float]) -> tuple[float, float]:
    """Score and effective number of holdings (1 / HHI)."""
    w = _weights_vector(weights, list(weights))
    hhi = float((w ** 2).sum())
    return _clip(100.0 * (1.0 - hhi)), 1.0 / hhi


def average_correlation(corr: np.ndarray, w: np.ndarray) -> float:
    """Position-weighted average of the off-diagonal correlations."""
    pair_w = np.outer(w, w)
    np.fill_diagonal(pair_w, 0.0)
    return float((pair_w * corr).sum() / pair_w.sum())


def independence_score(asset_returns: pd.DataFrame, weights: dict[str, float]) -> tuple[float, float]:
    """Score and position-weighted average pairwise correlation. One holding scores 0."""
    cols = list(weights)
    w = _weights_vector(weights, cols)
    if len(cols) == 1:
        return 0.0, 1.0
    avg = average_correlation(asset_returns[cols].dropna().corr().to_numpy(), w)
    return _clip(100.0 * (1.0 - avg)), avg


def offset_score(asset_returns: pd.DataFrame, weights: dict[str, float]) -> tuple[float, float]:
    """Score and diversification ratio (weighted average volatility / portfolio volatility)."""
    cols = list(weights)
    w = _weights_vector(weights, cols)
    cov = asset_returns[cols].dropna().cov().to_numpy()
    asset_vol = np.sqrt(np.diag(cov))
    port_vol = float(np.sqrt(w @ cov @ w))
    if port_vol <= 0:
        raise ValueError("portfolio volatility is zero")
    avg_vol = float(w @ asset_vol)
    return _clip(100.0 * (1.0 - port_vol / avg_vol)), avg_vol / port_vol


def score_portfolio(asset_returns: pd.DataFrame, weights: dict[str, float]) -> DiversificationScores:
    spread, eff_n = spread_score(weights)
    indep, avg = independence_score(asset_returns, weights)
    offset, ratio = offset_score(asset_returns, weights)
    return DiversificationScores(
        spread=spread,
        independence=indep,
        offset=offset,
        effective_holdings=round(eff_n, 4),
        diversification_ratio=round(ratio, 6),
        avg_correlation=round(avg, 6),
    )
