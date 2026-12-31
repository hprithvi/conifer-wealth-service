"""Every number the report shows, which way is better, and the one-line meaning for the glossary.

The screen and the PDF both read from here, so the highlighting and the explanations can't drift
apart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from conifer.engine.returns import MAX_RETURN_GAP_DAYS

from conifer_harness.analysis import PERCENTILE_ROWS, PortfolioAnalysis, Report

HIGHER, LOWER = "higher", "lower"


def pct(x: float, signed: bool = False, places: int = 1) -> str:
    shown = f"{x:+.{places}%}" if signed else f"{x:.{places}%}"
    return shown if signed or shown.strip("-0.%") else shown.lstrip("-")  # no "-0.0%"


@dataclass(frozen=True)
class Measure:
    key: str
    label: str
    better: str  # HIGHER or LOWER
    get: Callable[[PortfolioAnalysis], float]
    show: Callable[[float], str]
    meaning: str

    def better_text(self) -> str:
        return "Larger is better." if self.better == HIGHER else "Smaller is better."

    def winner(self, a: float, b: float, tolerance: float = 1e-9) -> int:
        """1 if b is better than a, -1 if worse, 0 if level."""
        if abs(a - b) <= tolerance:
            return 0
        b_higher = b > a
        return 1 if b_higher == (self.better == HIGHER) else -1


VOLATILITY = [
    Measure(
        "daily_vol",
        "Daily volatility",
        LOWER,
        lambda a: a.daily_volatility,
        lambda x: pct(x, places=2),
        "How much the value typically moves in a day.",
    ),
    Measure(
        "annual_vol",
        "Annual volatility",
        LOWER,
        lambda a: a.annual_volatility,
        pct,
        "How much the value typically swings over a year. 0-15% is low, 15-25% moderate, above 25% high.",
    ),
]

# (from, to, name) in percent a year. The top of the last band is where the gauge ends.
VOL_BANDS = [(0, 15, "Low"), (15, 25, "Moderate"), (25, 50, "High")]


def vol_band(annual_volatility: float) -> tuple[str, str]:
    """The band's name and what it covers. Judged on the figure as shown, so they always agree."""
    shown = round(annual_volatility * 100, 1)
    (_, low, first), (_, high, middle), (_, _, last) = VOL_BANDS
    if shown < low:
        return first, f"under {low}%"
    return (middle, f"{low}% to {high}%") if shown <= high else (last, f"above {high}%")


OTHER = [
    Measure(
        "annual_return",
        "Past annual return",
        HIGHER,
        lambda a: a.annual_return,
        lambda x: pct(x, signed=True),
        "The yearly growth rate over the history used. Past returns don't guarantee future ones.",
    ),
    Measure(
        "max_drawdown",
        "Largest past fall (max drawdown)",
        LOWER,
        lambda a: a.max_drawdown,
        pct,
        "The biggest drop from a peak to a later low in the history used.",
    ),
    Measure(
        "sharpe",
        "Sharpe ratio (past)",
        HIGHER,
        lambda a: a.historical_sharpe,
        lambda x: f"{x:.2f}",
        "Return earned above the risk-free rate for each unit of volatility.",
    ),
    Measure(
        "projected_sharpe",
        "Sharpe ratio (simulated)",
        HIGHER,
        lambda a: a.projected_sharpe,
        lambda x: f"{x:.2f}",
        "The same ratio using the simulated median return instead of the past return.",
    ),
    Measure(
        "spread",
        "Spread (0-100)",
        HIGHER,
        lambda a: a.diversification["spread"],
        lambda x: f"{x:.0f}",
        "How evenly money is spread across holdings, rather than piled into a few.",
    ),
    Measure(
        "independence",
        "Independence (0-100)",
        HIGHER,
        lambda a: a.diversification["independence"],
        lambda x: f"{x:.0f}",
        "How differently the holdings move from each other day to day.",
    ),
    Measure(
        "offset",
        "Offset (0-100)",
        HIGHER,
        lambda a: a.diversification["offset"],
        lambda x: f"{x:.0f}",
        "How often some holdings rise on days others fall, cushioning the bad days.",
    ),
]


def return_measures(months: int) -> list[Measure]:
    """Rows of the possible-returns table for one horizon; every one is larger-is-better."""

    return [
        Measure(
            f"{label}@{months}",
            f"{label} ({months} m)",
            HIGHER,
            lambda a, label=label, months=months: a.horizons[months][label],
            lambda x: pct(x, signed=True),
            "",
        )
        for label, _ in PERCENTILE_ROWS
    ]


RISK_SHARE = "Share of risk"

EXTRA_GLOSSARY = [
    (
        "Possible returns (bottom 10%, median, top 10%)",
        "Out of 10,000 simulated futures: the return that only the worst 10% did worse than (the bad "
        "case), the middle one (median), the average (mean), and the return that only the best 10% "
        "beat (the good case). Larger is better for every row.",
    ),
    (
        "Chance of a loss",
        "The share of the 10,000 simulated futures that end below zero over the period. Smaller is better.",
    ),
    (
        RISK_SHARE,
        "How much of the portfolio's ups and downs come from one holding, out of 100%. A share well above "
        "the holding's weight means it adds more than its part of the risk. A negative share means it "
        "tends to rise when the rest falls, which steadies the portfolio.",
    ),
    (
        "Fan chart",
        "The shaded band runs from the bottom 10% to the top 10% of simulated paths (the middle 80%); "
        "the line is the median. A narrower fan means a more predictable outcome.",
    ),
    (
        "Correlation",
        "From -1 to 1: how closely two holdings move together. Smaller is better for "
        "diversification; near 1 means they rise and fall together.",
    ),
    (
        "Simulation",
        "Each simulated year is stitched together from blocks of 20 real consecutive trading days "
        "from the history used (block bootstrap), so real crashes and the way holdings move together "
        "are kept. Days whose move spans a price gap of more than "
        f"{MAX_RETURN_GAP_DAYS} days are left out first. Every report uses your fixed seed, so the "
        "same prices give the same numbers.",
    ),
]


def glossary(report: Report, risk_free_text: str) -> list[tuple[str, str]]:
    rows = [(m.label, f"{m.meaning} {m.better_text()}") for m in VOLATILITY + OTHER]
    rows += EXTRA_GLOSSARY
    rows.append(("Risk-free rate", f"Used in the Sharpe ratios: {risk_free_text}."))
    if getattr(report, "gap_days_left_out", 0) or any(
        "gaps longer than" in w for a in report.portfolios for w in a.warnings
    ):
        rows.append(PRICE_GAPS)
    return rows


PRICE_GAPS = (
    "Price gaps",
    f"A holding with no prices for more than {MAX_RETURN_GAP_DAYS} days in a row: a trading "
    "suspension, or days missing from the price data. The move across the gap would count weeks of "
    "change as one day and exaggerate both good and bad outcomes, so that day is left out of the "
    "history for every holding (keeping how they move together intact). The holding is still included.",
)


@dataclass(frozen=True)
class Row:
    label: str
    values: list[str]
    winner: int  # for a comparison: 1 model better, -1 current better, 0 level or single


def rows_for(report: Report, measures: list[Measure]) -> list[Row]:
    out = []
    for m in measures:
        vals = [m.get(a) for a in report.portfolios]
        shown = [m.show(v) for v in vals]
        win = m.winner(vals[0], vals[1]) if report.is_comparison and shown[0] != shown[1] else 0
        out.append(Row(m.label, shown, win))
    return out


GLANCE = [  # (label, how to read it, larger is better)
    ("Median return", "Median", True),
    ("Bad case (bottom 10%)", "Bottom 10%", True),
    ("Good case (top 10%)", "Top 10%", True),
    ("Chance of a loss", None, False),
]


def at_a_glance(report) -> list[tuple[str, list[str], int | None]]:
    """The 'At a glance' figures over the main horizon: (label, one value per portfolio, index of the
    better portfolio or None when there is only one or they tie)."""
    import numpy as np

    m = report.horizon_months
    out = []
    for label, key, larger in GLANCE:
        if key is None:
            raw = [float(np.mean(a.fan.finals < 0)) for a in report.portfolios]
            shown = [pct(x, places=0) for x in raw]
        else:
            raw = [a.horizons[m][key] for a in report.portfolios]
            shown = [pct(x, True) for x in raw]
        best = None
        if len(raw) == 2 and shown[0] != shown[1]:
            best = int(raw[1] > raw[0]) if larger else int(raw[1] < raw[0])
        out.append((label, shown, best))
    return out


def key_figures(report: Report) -> list[tuple[str, list[str], int | None]]:
    """The strip at the top of the report: the at-a-glance figures, then two about the past."""
    out = at_a_glance(report)
    for label, key in (("Annual volatility", "annual_vol"), ("Largest past fall", "max_drawdown")):
        [row] = rows_for(report, [m for m in VOLATILITY + OTHER if m.key == key])
        out.append((label, row.values, {1: 1, -1: 0}.get(row.winner)))
    return out


def risk_measures() -> list[Measure]:
    """The measures shown beside each holding's share of the risk; the appendix has them all."""
    keys = ("annual_vol", "max_drawdown", "spread", "independence", "offset")
    return [m for m in VOLATILITY + OTHER if m.key in keys]


def glossary_term(label: str) -> str | None:
    """The glossary entry a metric name links to, or None."""
    if label in {m.label for m in VOLATILITY + OTHER} or label in ("Chance of a loss", RISK_SHARE):
        return label
    if label in {m.label.split(" (")[0] for m in risk_measures()}:  # the short names used in section 2
        return next(m.label for m in risk_measures() if m.label.split(" (")[0] == label)
    returns = {label for label, _ in PERCENTILE_ROWS}
    if label in returns or label in {g[0] for g in GLANCE[:3]}:
        return EXTRA_GLOSSARY[0][0]
    return None


def anchor(term: str) -> str:
    """A stable id for a glossary entry: 'Sharpe ratio (past)' -> 'sharpe-ratio-past'."""
    import re

    return re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
