"""Risk and return metrics computed from daily returns."""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def annual_volatility(daily_returns: pd.Series) -> float:
    return float(daily_returns.dropna().std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))


def annual_return(daily_returns: pd.Series) -> float:
    """Compound annual growth rate implied by the daily returns."""
    r = daily_returns.dropna()
    growth = float(np.prod(1.0 + r.to_numpy()))
    years = len(r) / TRADING_DAYS_PER_YEAR
    return growth ** (1.0 / years) - 1.0


def max_drawdown(daily_returns: pd.Series) -> float:
    """Largest peak-to-trough fall, as a positive fraction."""
    wealth = (1.0 + daily_returns.dropna()).cumprod()
    return float((1.0 - wealth / wealth.cummax()).max())


def sharpe_ratio(annual_ret: float, annual_vol: float, risk_free_annual: float) -> float:
    if annual_vol <= 0:
        raise ValueError("volatility must be positive")
    return (annual_ret - risk_free_annual) / annual_vol


def projected_sharpe(median_total_return: float, horizon_months: int, annual_vol: float,
                     risk_free_annual: float) -> float:
    """Sharpe ratio using the simulation's median return, annualised.

    It is derived from history and labelled as such in the report: it is not a forecast.
    """
    annualised = (1.0 + median_total_return) ** (12.0 / horizon_months) - 1.0
    return sharpe_ratio(annualised, annual_vol, risk_free_annual)


def risk_shares(asset_returns: pd.DataFrame, weights: dict[str, float]) -> dict[str, float]:
    """Each holding's share of the portfolio's volatility, adding up to 1.

    weight x covariance with the portfolio / portfolio variance. A holding that tends to rise when
    the rest falls has a negative share: it takes risk away.
    """
    cols = list(weights)
    w = np.array([weights[c] for c in cols], dtype=float)
    returns = asset_returns[cols].dropna().to_numpy()
    centred = returns - returns.mean(axis=0)
    portfolio = centred @ w
    variance = float(portfolio @ portfolio)
    if variance <= 0:
        raise ValueError("portfolio volatility is zero")
    shares = w * (centred.T @ portfolio) / variance
    return {c: float(s) for c, s in zip(cols, shares, strict=True)}
