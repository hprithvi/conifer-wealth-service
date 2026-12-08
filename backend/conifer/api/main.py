"""HTTP API.

This first slice exposes the analysis engine over prices supplied in the request. Every /v1 route
requires a valid Supabase access token. Saved portfolios and data fetching come in later slices.
"""

from __future__ import annotations

import math

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from conifer import __version__
from conifer.api.auth import CurrentUser, require_user
from conifer.engine import compare as cmp
from conifer.engine import metrics
from conifer.engine.diversification import score_portfolio
from conifer.engine.quality import check_series
from conifer.engine.simulation import portfolio_daily_returns, simulate

app = FastAPI(title="Conifer API", version=__version__)


class AnalyzeRequest(BaseModel):
    weights: dict[str, float] = Field(..., min_length=1)
    prices: dict[str, dict[str, float]]  # asset id -> {ISO date -> price}
    horizon_months: int = Field(12, ge=1, le=60)
    simulations: int = Field(10_000, ge=1_000, le=50_000)
    seed: int | None = Field(None, ge=0, lt=2**32)
    risk_free_annual: float = Field(0.065, ge=0, le=0.25)

    @field_validator("weights")
    @classmethod
    def weights_sum_to_one(cls, w: dict[str, float]) -> dict[str, float]:
        if any(v <= 0 for v in w.values()):
            raise ValueError("weights must be positive")
        if not math.isclose(sum(w.values()), 1.0, abs_tol=1e-6):
            raise ValueError("weights must sum to 1")
        return w


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.post("/v1/analyze")
def analyze(req: AnalyzeRequest, user: CurrentUser = Depends(require_user)) -> dict:  # noqa: B008
    missing = set(req.weights) - set(req.prices)
    if missing:
        raise HTTPException(422, f"no prices for: {sorted(missing)}")

    series, quality = {}, {}
    for asset in req.weights:
        s = pd.Series(req.prices[asset])
        s.index = pd.to_datetime(s.index)
        s = s.sort_index()
        report = check_series(asset, s)
        quality[asset] = {"usable": report.usable,
                          "issues": [{"check": i.check, "severity": i.severity, "detail": i.detail}
                                     for i in report.issues]}
        series[asset] = s
    unusable = [a for a, q in quality.items() if not q["usable"]]
    if unusable:
        raise HTTPException(422, {"message": "data quality checks failed", "assets": unusable,
                                  "quality": quality})

    returns = pd.DataFrame(series).pct_change().dropna()
    port = portfolio_daily_returns(returns, req.weights)
    sim = simulate(port, req.horizon_months, req.simulations, seed=req.seed)
    vol = metrics.annual_volatility(port)
    return {
        "engine_version": __version__,
        "diversification": score_portfolio(returns, req.weights).to_dict(),
        "simulation": sim.to_dict(),
        "annual_volatility": vol,
        "max_drawdown": metrics.max_drawdown(port),
        "historical_sharpe": metrics.sharpe_ratio(metrics.annual_return(port), vol,
                                                  req.risk_free_annual),
        "projected_sharpe": metrics.projected_sharpe(sim.p50, req.horizon_months, vol,
                                                     req.risk_free_annual),
        "quality": quality,
    }


class CompareRequest(BaseModel):
    model: cmp.RiskProfile
    current: cmp.RiskProfile
    worst_case_only: bool = False


@app.post("/v1/compare")
def compare(req: CompareRequest, user: CurrentUser = Depends(require_user)) -> dict:  # noqa: B008
    result = cmp.compare(req.model, req.current, req.worst_case_only)
    return {"verdict": result.verdict.value, "worse_on": result.worse_on,
            "better_on": result.better_on, "sentence": result.sentence}
