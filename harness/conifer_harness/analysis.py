"""Run the Conifer engine on saved portfolios, with prices from the old database.

Both portfolios in a comparison use the same days of history and the same random seed, so any
difference between them comes from the holdings and not from the sample.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

import pandas as pd
from conifer import __version__ as ENGINE_VERSION
from conifer.engine import compare as cmp
from conifer.engine import metrics
from conifer.engine.diversification import score_portfolio
from conifer.engine.quality import check_series
from conifer.engine.simulation import new_seed, portfolio_daily_returns, simulate

from conifer_harness.prices import HISTORY_YEARS, PriceSource

MAX_FILL_DAYS = 5  # a fund that skips a day or two (holiday NAVs) keeps its last price


class AnalysisError(Exception):
    """The portfolio can't be analysed; the message says why and is safe to show."""


@dataclass
class Excluded:
    isin: str
    weight: float
    reason: str


@dataclass
class PortfolioAnalysis:
    weights: dict[str, float]  # as analysed, after leaving out holdings without usable prices
    coverage: float  # share of the saved weight that was analysed
    excluded: list[Excluded]
    diversification: dict
    simulation: dict
    annual_volatility: float
    max_drawdown: float
    historical_sharpe: float
    projected_sharpe: float
    warnings: list[str] = field(default_factory=list)

    @property
    def diversification_overall(self) -> float:
        d = self.diversification
        return (d["spread"] + d["independence"] + d["offset"]) / 3.0

    def risk_profile(self) -> cmp.RiskProfile:
        return cmp.RiskProfile(
            annual_volatility=self.annual_volatility,
            p10_return=self.simulation["p10"],
            max_drawdown=self.max_drawdown,
            diversification=self.diversification_overall,
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ComparisonResult:
    current: PortfolioAnalysis
    model: PortfolioAnalysis
    verdict: str
    sentence: str
    worse_on: list[str]
    better_on: list[str]
    seed: int
    horizon_months: int
    prices_as_of: str
    history_start: str
    history_end: str
    engine_version: str = ENGINE_VERSION


# A one-day fall this close to a simple ratio is almost always a split or bonus issue that the
# price feed didn't adjust for (e.g. a 1:1 bonus halves the price overnight).
SPLIT_RATIOS = {
    0.5: "1:1 bonus or 2-for-1 split",
    1 / 3: "2:1 bonus or 3-for-1 split",
    0.25: "3:1 bonus or 4-for-1 split",
    0.2: "5-for-1 split",
    0.1: "10-for-1 split",
    2 / 3: "1:2 bonus or 3-for-2 split",
}
SPLIT_TOLERANCE = 0.03
STALE_DAYS = 10  # a holding whose prices stop this long before the others is left out


def adjust_for_splits(prices: pd.Series) -> tuple[pd.Series, list[str]]:
    """Scale prices before a probable unadjusted split or bonus so the series is continuous.
    Only for listed shares (ISINs starting INE); fund NAVs never split."""
    s = prices.dropna().copy()
    notes = []
    ratio = s / s.shift(1)
    for day, r in ratio[ratio < 0.7].items():
        for target, label in SPLIT_RATIOS.items():
            if abs(r / target - 1) <= SPLIT_TOLERANCE:
                s.loc[s.index < day] *= target
                notes.append(f"prices before {day.date()} scaled by {target:.3g} for a probable {label}")
                break
    return s, notes


def _usable_columns(
    closes: pd.DataFrame, weights: dict[str, float], mapping: dict[str, str]
) -> tuple[dict[str, float], list[Excluded], list[str]]:
    """Weights keyed by price column, plus what was left out and why."""
    excluded, warnings = [], []
    by_col: dict[str, float] = {}
    latest = closes.index.max()
    for isin, w in weights.items():
        col = mapping.get(isin)
        if col is None or col not in closes.columns:
            excluded.append(Excluded(isin, w, "no prices in the database"))
            continue
        last = closes[col].last_valid_index()
        if last is None or (latest - last).days > STALE_DAYS:
            when = "never" if last is None else f"on {last.date()}"
            excluded.append(Excluded(isin, w, f"prices stop {when}, before the others ({latest.date()})"))
            continue
        report = check_series(isin, closes[col].dropna())
        if not report.usable:
            reason = "; ".join(i.detail for i in report.issues if i.severity == "block")
            excluded.append(Excluded(isin, w, f"price data failed checks: {reason}"))
            continue
        warnings += [f"{isin}: {i.detail}" for i in report.issues if i.severity == "warn"]
        by_col[col] = by_col.get(col, 0.0) + w
    return by_col, excluded, warnings


def _analyse(
    returns: pd.DataFrame,
    weights: dict[str, float],
    saved: dict[str, float],
    excluded: list[Excluded],
    warnings: list[str],
    horizon_months: int,
    simulations: int,
    seed: int,
    risk_free: float,
) -> PortfolioAnalysis:
    total = sum(weights.values())
    w = {k: v / total for k, v in weights.items()}
    coverage = total / sum(saved.values())
    if coverage < 0.999:
        warnings = [
            f"{(1 - coverage):.1%} of the portfolio has no usable prices and was left out; "
            "the rest was scaled up to 100%."
        ] + warnings
    port = portfolio_daily_returns(returns, w)
    sim = simulate(port, horizon_months, simulations, seed=seed)
    vol = metrics.annual_volatility(port)
    if len(w) == 1:  # correlation scores need two holdings; the engine scores one holding as 0
        warnings.append("Only one holding: independence and offset are 0 by definition.")
    return PortfolioAnalysis(
        weights=w,
        coverage=coverage,
        excluded=excluded,
        diversification=score_portfolio(returns, w).to_dict(),
        simulation=sim.to_dict(),
        annual_volatility=vol,
        max_drawdown=metrics.max_drawdown(port),
        historical_sharpe=metrics.sharpe_ratio(metrics.annual_return(port), vol, risk_free),
        projected_sharpe=metrics.projected_sharpe(sim.p50, horizon_months, vol, risk_free),
        warnings=warnings,
    )


def compare_portfolios(
    current: dict[str, float],
    model: dict[str, float],
    prices: PriceSource,
    horizon_months: int = 12,
    simulations: int = 10_000,
    seed: int | None = None,
    risk_free: float = 0.065,
    as_of: date | None = None,
    worst_case_only: bool = False,
) -> ComparisonResult:
    if not current or not model:
        raise AnalysisError("Both portfolios need at least one holding.")
    as_of = as_of or date.today()
    start = as_of - timedelta(days=365 * HISTORY_YEARS)
    mapping = prices.resolve(set(current) | set(model))
    closes = prices.closes(set(mapping.values()), start)
    if closes.empty:
        raise AnalysisError("None of the holdings have prices in the database.")
    closes = closes[closes.index <= pd.Timestamp(as_of)].copy()
    split_notes: dict[str, list[str]] = {}
    for col in closes.columns:
        if col.startswith("INE"):
            adjusted, notes = adjust_for_splits(closes[col])
            if notes:
                closes[col] = adjusted.reindex(closes.index)
                split_notes[col] = notes

    cur_w, cur_ex, cur_warn = _usable_columns(closes, current, mapping)
    mod_w, mod_ex, mod_warn = _usable_columns(closes, model, mapping)
    for weights, warn in ((cur_w, cur_warn), (mod_w, mod_warn)):
        warn[:0] = [f"{col}: {n}" for col in weights for n in split_notes.get(col, [])]
    for name, w in (("current", cur_w), ("model", mod_w)):
        if not w:
            raise AnalysisError(f"No holding in the {name} portfolio has usable prices.")

    cols = sorted(set(cur_w) | set(mod_w))
    aligned = closes[cols].ffill(limit=MAX_FILL_DAYS).dropna()
    returns = aligned.pct_change().dropna()
    if len(returns) < 252:
        raise AnalysisError(
            f"Only {len(returns)} days where every holding has a price; need 252. "
            "A recently launched holding shortens the shared history."
        )

    seed = new_seed() if seed is None else seed
    cur = _analyse(returns, cur_w, current, cur_ex, cur_warn, horizon_months, simulations, seed, risk_free)
    mod = _analyse(returns, mod_w, model, mod_ex, mod_warn, horizon_months, simulations, seed, risk_free)
    result = cmp.compare(mod.risk_profile(), cur.risk_profile(), worst_case_only)
    return ComparisonResult(
        current=cur,
        model=mod,
        verdict=result.verdict.value,
        sentence=result.sentence,
        worse_on=result.worse_on,
        better_on=result.better_on,
        seed=seed,
        horizon_months=horizon_months,
        prices_as_of=str(closes.index.max().date()),
        history_start=str(returns.index.min().date()),
        history_end=str(returns.index.max().date()),
    )
