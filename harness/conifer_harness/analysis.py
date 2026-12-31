"""Run the Conifer engine on saved portfolios, with prices from the old database.

One portfolio gets a full report on its own; two (a client's current portfolio and a model) are
analysed on the same days of history with the same random seed, so any difference between them
comes from the holdings and not from the sample.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd
from conifer import __version__ as ENGINE_VERSION
from conifer.engine import compare as cmp
from conifer.engine import metrics
from conifer.engine.diversification import score_portfolio
from conifer.engine.quality import check_series
from conifer.engine.returns import gap_safe_returns
from conifer.engine.simulation import new_seed, portfolio_daily_returns, simulate_detail

from conifer_harness.prices import HISTORY_YEARS, PriceSource

MAX_FILL_DAYS = 5  # a fund that skips a day or two (holiday NAVs) keeps its last price
TABLE_HORIZONS = (6, 12)  # months shown in the "possible returns" table
DEFAULT_HORIZON = 12
MAX_CORRELATION_ASSETS = 6  # above this the correlation matrix is left out of the report
# Three percentiles everywhere: the bottom 10%, the median and the top 10% (plus the mean).
PERCENTILE_ROWS: list[tuple[str, float | None]] = [
    ("Bottom 10%", 10),
    ("Median", 50),
    ("Mean", None),
    ("Top 10%", 90),
]
FAN_BANDS = (10, 50, 90)
SAMPLE_PATHS = 20


class AnalysisError(Exception):
    """The portfolio can't be analysed; the message says why and is safe to show."""


@dataclass
class Excluded:
    isin: str
    weight: float
    reason: str


@dataclass
class Pair:
    """Two holdings, by price column, and how closely they move together."""

    a: str
    b: str
    correlation: float


@dataclass
class PastPeriod:
    """What each holding returned between two dates, and what that did to the portfolio.

    The portfolio is today's weights bought at the start and left alone, so its return is exactly the
    weighted sum of the holdings' returns."""

    label: str
    start: str
    end: str
    returns: dict[str, float]  # by ISIN, for the holdings analysed
    portfolio: float


@dataclass
class Fan:
    """Simulated paths at the main horizon, for the fan chart and the histogram."""

    horizon_months: int
    bands: dict[int, np.ndarray]  # percentile -> cumulative return per trading day (day 0 = 0)
    sample_paths: np.ndarray  # (k, days + 1)
    finals: np.ndarray  # total return of every simulation


@dataclass
class PortfolioAnalysis:
    label: str
    saved: dict[str, float]  # weights as saved, by ISIN
    weights: dict[str, float]  # as analysed, by price column, after leaving out unusable holdings
    coverage: float  # share of the saved weight that was analysed
    excluded: list[Excluded]
    diversification: dict
    simulation: dict  # engine summary at the main horizon (stored with each run)
    daily_volatility: float
    annual_volatility: float
    annual_return: float  # historical, annualised
    max_drawdown: float
    historical_sharpe: float
    projected_sharpe: float
    horizons: dict[int, dict[str, float]]  # months -> {"Bottom 5%": ..., "Mean": ...}
    fan: Fan
    correlation: pd.DataFrame | None  # None when there are more than MAX_CORRELATION_ASSETS holdings
    warnings: list[str] = field(default_factory=list)
    # By ISIN, for the holdings analysed: weight after scaling up to 100%, and share of the volatility.
    analysed: dict[str, float] = field(default_factory=dict)
    risk_share: dict[str, float] = field(default_factory=dict)
    pairs: list[Pair] = field(default_factory=list)  # every two holdings, the most alike first
    past: list[PastPeriod] = field(default_factory=list)

    @property
    def most_alike(self) -> Pair | None:
        """None with a single holding."""
        return self.pairs[0] if self.pairs else None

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


@dataclass
class Report:
    portfolios: list[PortfolioAnalysis]
    seed: int
    horizon_months: int
    prices_as_of: str
    history_start: str
    history_end: str
    risk_free: float
    engine_version: str = ENGINE_VERSION
    verdict: str | None = None  # only for a comparison
    sentence: str | None = None
    worse_on: list[str] = field(default_factory=list)
    better_on: list[str] = field(default_factory=list)
    gap_days_left_out: int = 0  # history rows dropped because a move spanned a price gap

    @property
    def is_comparison(self) -> bool:
        return len(self.portfolios) == 2

    @property
    def current(self) -> PortfolioAnalysis:
        return self.portfolios[0]

    @property
    def model(self) -> PortfolioAnalysis:
        if not self.is_comparison:
            raise AttributeError("not a comparison")
        return self.portfolios[1]


ComparisonResult = Report  # older name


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


def _horizon_row(finals: np.ndarray) -> dict[str, float]:
    return {
        label: float(finals.mean()) if q is None else float(np.percentile(finals, q))
        for label, q in PERCENTILE_ROWS
    }


def _pairs(returns: pd.DataFrame) -> list[Pair]:
    """Every two holdings with the correlation of their daily returns, highest first."""
    if returns.shape[1] < 2:
        return []
    corr = np.nan_to_num(returns.corr().to_numpy(), nan=-1.0)
    rows, cols = np.triu_indices(len(corr), k=1)
    order = np.argsort(-corr[rows, cols], kind="stable")
    names = list(returns.columns)
    return [Pair(names[rows[k]], names[cols[k]], float(corr[rows[k], cols[k]])) for k in order]


def _past(prices: pd.DataFrame, weights: dict[str, float], mapping: dict[str, str]) -> list[PastPeriod]:
    """The last 12 months, and all the history used when that is at least half a year longer. prices:
    days when every holding has one. weights: by ISIN, adding up to 1."""
    first, end = prices.index[0], prices.index[-1]
    year_ago = end - pd.DateOffset(years=1)
    starts = []
    if first <= year_ago:
        starts.append(("the last 12 months", prices.index[prices.index <= year_ago][-1]))
    if not starts or (year_ago - first).days >= 182:
        years = f"{(end - first).days / 365.25:.1f}".removesuffix(".0")
        starts.append((f"the last {years} years", first))
    out = []
    for label, start in starts:
        grew = prices.loc[end] / prices.loc[start] - 1
        by_isin = {isin: float(grew[mapping[isin]]) for isin in weights}
        total = sum(w * by_isin[isin] for isin, w in weights.items())
        out.append(PastPeriod(label, str(start.date()), str(end.date()), by_isin, total))
    return out


def _analyse(
    label: str,
    returns: pd.DataFrame,
    weights: dict[str, float],
    saved: dict[str, float],
    mapping: dict[str, str],
    excluded: list[Excluded],
    warnings: list[str],
    horizon_months: int,
    simulations: int,
    seed: int,
    risk_free: float,
    prices: pd.DataFrame,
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
    horizons: dict[int, dict[str, float]] = {}
    fan = None
    main = None
    for months in sorted(set(TABLE_HORIZONS) | {horizon_months}):
        d = simulate_detail(
            port, months, simulations, seed=seed, band_percentiles=FAN_BANDS, sample_paths=SAMPLE_PATHS
        )
        if months in TABLE_HORIZONS or months == horizon_months:
            horizons[months] = _horizon_row(d.finals)
        if months == horizon_months:
            main = d.summary
            fan = Fan(months, d.bands, d.sample_paths, d.finals)
    vol = metrics.annual_volatility(port)
    ann_ret = metrics.annual_return(port)
    if len(w) == 1:  # correlation scores need two holdings; the engine scores one holding as 0
        warnings.append("Only one holding: independence and offset are 0 by definition.")
    cols = list(w)
    left_out = {e.isin for e in excluded}
    kept = {isin: x for isin, x in saved.items() if isin not in left_out}
    shares = metrics.risk_shares(returns, w)
    analysed = {isin: x / total for isin, x in kept.items()}
    correlation = returns[cols].corr() if 2 <= len(cols) <= MAX_CORRELATION_ASSETS else None
    return PortfolioAnalysis(
        label=label,
        saved=dict(saved),
        weights=w,
        coverage=coverage,
        excluded=excluded,
        diversification=score_portfolio(returns, w).to_dict(),
        simulation=main.to_dict(),
        daily_volatility=float(port.std()),
        annual_volatility=vol,
        annual_return=ann_ret,
        max_drawdown=metrics.max_drawdown(port),
        historical_sharpe=metrics.sharpe_ratio(ann_ret, vol, risk_free),
        projected_sharpe=metrics.projected_sharpe(main.p50, horizon_months, vol, risk_free),
        horizons=horizons,
        fan=fan,
        correlation=correlation,
        warnings=warnings,
        analysed=analysed,
        # two ISINs can share a price column (an old and a new one): split its share by their weights
        risk_share={isin: shares[mapping[isin]] * x / weights[mapping[isin]] for isin, x in kept.items()},
        pairs=_pairs(returns[cols]),
        past=_past(prices[cols], analysed, mapping),
    )


def analyse(
    portfolios: list[tuple[str, dict[str, float]]],
    prices: PriceSource,
    horizon_months: int = DEFAULT_HORIZON,
    simulations: int = 10_000,
    seed: int | None = None,
    risk_free: float = 0.06,
    as_of: date | None = None,
) -> Report:
    """Analyse one or more portfolios on the same days of history with the same seed."""
    for label, weights in portfolios:
        if not weights:
            raise AnalysisError(f"{label} has no holdings.")
    as_of = as_of or date.today()
    start = as_of - timedelta(days=365 * HISTORY_YEARS)
    every = set().union(*(set(w) for _, w in portfolios))
    mapping = prices.resolve(every)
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

    usable = []
    for label, weights in portfolios:
        w, ex, warn = _usable_columns(closes, weights, mapping)
        warn[:0] = [f"{col}: {n}" for col in w for n in split_notes.get(col, [])]
        if not w:
            raise AnalysisError(f"No holding in {label} has usable prices.")
        usable.append((label, weights, w, ex, warn))

    cols = sorted(set().union(*(set(u[2]) for u in usable)))
    # moves across a price gap of more than MAX_RETURN_GAP_DAYS are left out, for every measure
    safe = gap_safe_returns(closes[cols], fill_days=MAX_FILL_DAYS)
    returns = safe.returns
    every_day = closes[cols].ffill(limit=MAX_FILL_DAYS).dropna()
    if len(returns) < 252:
        raise AnalysisError(
            f"Only {len(returns)} days where every holding has a price; need 252. "
            "A recently launched holding shortens the shared history."
        )

    seed = new_seed() if seed is None else seed
    analysed = [
        _analyse(
            label,
            returns,
            w,
            saved,
            mapping,
            ex,
            warn,
            horizon_months,
            simulations,
            seed,
            risk_free,
            every_day,
        )
        for label, saved, w, ex, warn in usable
    ]
    return Report(
        portfolios=analysed,
        seed=seed,
        horizon_months=horizon_months,
        prices_as_of=str(closes.index.max().date()),
        history_start=str(returns.index.min().date()),
        history_end=str(returns.index.max().date()),
        risk_free=risk_free,
        gap_days_left_out=safe.dropped_rows,
    )


def analyse_portfolio(
    weights: dict[str, float], prices: PriceSource, label: str = "Portfolio", **kw
) -> Report:
    return analyse([(label, weights)], prices, **kw)


def compare_portfolios(
    current: dict[str, float],
    model: dict[str, float],
    prices: PriceSource,
    horizon_months: int = DEFAULT_HORIZON,
    simulations: int = 10_000,
    seed: int | None = None,
    risk_free: float = 0.06,
    as_of: date | None = None,
    worst_case_only: bool = False,
    labels: tuple[str, str] = ("Current", "Model"),
) -> Report:
    if not current or not model:
        raise AnalysisError("Both portfolios need at least one holding.")
    report = analyse(
        [(labels[0], current), (labels[1], model)],
        prices,
        horizon_months,
        simulations,
        seed,
        risk_free,
        as_of,
    )
    result = cmp.compare(report.model.risk_profile(), report.current.risk_profile(), worst_case_only)
    report.verdict = result.verdict.value
    report.sentence = result.sentence
    report.worse_on = result.worse_on
    report.better_on = result.better_on
    return report
