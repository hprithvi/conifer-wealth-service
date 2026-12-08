"""Monte Carlo simulation of portfolio returns by block bootstrap.

Instead of drawing returns from a normal distribution (which understates crash risk), each
simulated path is stitched together from blocks of real consecutive historical days. Fat tails
and the correlation between holdings are kept because whole days are resampled together.

Every run records its seed, so any result can be reproduced exactly.
"""

from __future__ import annotations

import math
import secrets
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

TRADING_DAYS_PER_MONTH = 21
MIN_HORIZON_MONTHS = 1
MAX_HORIZON_MONTHS = 60


@dataclass(frozen=True)
class SimulationResult:
    horizon_months: int
    simulations: int
    block_days: int
    seed: int
    p10: float
    p50: float
    p90: float
    mean: float
    history_start: str
    history_end: str
    method: str = "block_bootstrap"

    def to_dict(self) -> dict:
        return asdict(self)


def portfolio_daily_returns(asset_returns: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    """Weighted daily portfolio returns, rebalanced daily. Weights must sum to 1."""
    missing = set(weights) - set(asset_returns.columns)
    if missing:
        raise ValueError(f"no returns for: {sorted(missing)}")
    total = sum(weights.values())
    if not math.isclose(total, 1.0, abs_tol=1e-6):
        raise ValueError(f"weights sum to {total:.6f}, not 1")
    cols = list(weights)
    w = np.array([weights[c] for c in cols])
    aligned = asset_returns[cols].dropna()
    return pd.Series(aligned.to_numpy() @ w, index=aligned.index, name="portfolio")


def new_seed() -> int:
    """A fresh 32-bit seed, recorded with the run so it can be replayed."""
    return secrets.randbits(32)


def simulate(
    daily_returns: pd.Series,
    horizon_months: int,
    simulations: int = 10_000,
    block_days: int = 20,
    seed: int | None = None,
    chunk: int = 2_000,
) -> SimulationResult:
    """Simulate total returns over the horizon and return the 10th, 50th and 90th percentiles."""
    if not MIN_HORIZON_MONTHS <= horizon_months <= MAX_HORIZON_MONTHS:
        raise ValueError(f"horizon must be {MIN_HORIZON_MONTHS}-{MAX_HORIZON_MONTHS} months")
    if simulations < 100:
        raise ValueError("need at least 100 simulations")
    r = daily_returns.dropna().to_numpy(dtype=float)
    if len(r) < block_days * 2:
        raise ValueError(f"need at least {block_days * 2} days of returns, got {len(r)}")

    seed = new_seed() if seed is None else int(seed)
    rng = np.random.default_rng(seed)
    days = horizon_months * TRADING_DAYS_PER_MONTH
    blocks = math.ceil(days / block_days)
    offsets = np.arange(block_days)

    finals = np.empty(simulations)
    done = 0
    while done < simulations:
        n = min(chunk, simulations - done)
        starts = rng.integers(0, len(r) - block_days + 1, size=(n, blocks))
        idx = (starts[:, :, None] + offsets).reshape(n, -1)[:, :days]
        finals[done:done + n] = np.prod(1.0 + r[idx], axis=1) - 1.0
        done += n

    p10, p50, p90 = np.percentile(finals, [10, 50, 90])
    index = daily_returns.dropna().index
    return SimulationResult(
        horizon_months=horizon_months,
        simulations=simulations,
        block_days=block_days,
        seed=seed,
        p10=float(p10),
        p50=float(p50),
        p90=float(p90),
        mean=float(finals.mean()),
        history_start=str(pd.Timestamp(index[0]).date()),
        history_end=str(pd.Timestamp(index[-1]).date()),
    )
