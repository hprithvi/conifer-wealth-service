"""Every number the report shows, which way is better, and the one-line meaning for the glossary.

The screen and the PDF both read from here, so the highlighting and the explanations can't drift
apart.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from conifer_harness.analysis import PortfolioAnalysis, Report

HIGHER, LOWER = "higher", "lower"


def pct(x: float, signed: bool = False, places: int = 1) -> str:
    return f"{x:+.{places}%}" if signed else f"{x:.{places}%}"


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
    from conifer_harness.analysis import PERCENTILE_ROWS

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


EXTRA_GLOSSARY = [
    (
        "Possible returns (bottom 5% ... top 5%)",
        "Out of 10,000 simulated futures, the return that only 5% (or 10%) did worse than, the middle "
        "one (median), the average (mean), and the returns only the best 20% or 5% beat. "
        "Larger is better for every row.",
    ),
    (
        "Chance of a loss",
        "The share of the 10,000 simulated futures that end below zero over the period. Smaller is better.",
    ),
    (
        "Fan chart",
        "The shaded bands hold the middle 50% and the middle 90% of simulated paths; the line is the "
        "median. A narrower fan means a more predictable outcome.",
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
        "are kept. Every report uses your fixed seed, so the same prices give the same numbers.",
    ),
]


def glossary(report: Report, risk_free_text: str) -> list[tuple[str, str]]:
    rows = [(m.label, f"{m.meaning} {m.better_text()}") for m in VOLATILITY + OTHER]
    rows += EXTRA_GLOSSARY
    rows.append(("Risk-free rate", f"Used in the Sharpe ratios: {risk_free_text}."))
    return rows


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
    ("Bad case (bottom 5%)", "Bottom 5%", True),
    ("Good case (top 5%)", "Top 5%", True),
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


def glossary_term(label: str) -> str | None:
    """The glossary entry a metric name links to, or None."""
    if label in {m.label for m in VOLATILITY + OTHER} or label == "Chance of a loss":
        return label
    returns = {"Bottom 5%", "Bottom 10%", "Median", "Mean", "Top 20%", "Top 5%"}
    if label in returns or label in {g[0] for g in GLANCE[:3]}:
        return EXTRA_GLOSSARY[0][0]
    return None


def anchor(term: str) -> str:
    """A stable id for a glossary entry: 'Sharpe ratio (past)' -> 'sharpe-ratio-past'."""
    import re

    return re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
