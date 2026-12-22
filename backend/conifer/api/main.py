"""HTTP API.

Exposes the analysis engine over prices supplied in the request, and CAS upload. Every /v1 route
requires a valid Supabase access token. Saved portfolios and data fetching come in later slices.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from conifer import __version__
from conifer.api.auth import CurrentUser, require_user
from conifer.engine import compare as cmp
from conifer.engine import metrics
from conifer.engine.diversification import score_portfolio
from conifer.engine.quality import check_series
from conifer.engine.returns import gap_safe_returns
from conifer.engine.simulation import portfolio_daily_returns, simulate
from conifer.ingest.cas import MAX_CAS_BYTES, CasParseError, _default_reader, parse_cas
from conifer.ingest.master import InstrumentMaster, get_master
from conifer.pipeline.freshness import freshness
from conifer.pipeline.store import Store

app = FastAPI(title="Conifer API", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,https://coniferwealth.in,https://www.coniferwealth.in"
    ).split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def get_cas_master() -> InstrumentMaster:
    return get_master()


def get_cas_reader() -> Callable[[bytes, str], Any]:
    return _default_reader


def get_market_store() -> Store:  # pragma: no cover - needs DATABASE_URL
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(503, "market data is not configured")
    return Store.from_url(url)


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

    returns = gap_safe_returns(pd.DataFrame(series)).returns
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


@app.post("/v1/cas")
async def upload_cas(
    response: Response,
    file: UploadFile = File(...),  # noqa: B008
    password: str = Form("", max_length=64),
    user: CurrentUser = Depends(require_user),  # noqa: B008
    master: InstrumentMaster = Depends(get_cas_master),  # noqa: B008
    reader: Callable[[bytes, str], Any] = Depends(get_cas_reader),  # noqa: B008
) -> dict:
    """Read a CAS in memory and return holdings only. Nothing from the upload is stored or logged."""
    response.headers["Cache-Control"] = "no-store"
    data = await file.read(MAX_CAS_BYTES + 1)
    try:
        result = await run_in_threadpool(parse_cas, data, password, master, reader)
    except CasParseError as exc:
        raise HTTPException(422, {"error": exc.kind.value}) from None  # no chained detail in logs
    finally:
        del data
        await file.close()
    return result.to_dict()


@app.get("/v1/data/freshness")
def data_freshness(
    user: CurrentUser = Depends(require_user),  # noqa: B008
    store: Store = Depends(get_market_store),  # noqa: B008
) -> dict:
    """How current each price source is, so every report can say "prices up to <date>"."""
    from conifer.pipeline.__main__ import today_ist

    return {"sources": freshness(store, today_ist())}
