"""What stands out in a report, in a few sentences for the top of page 1.

Fixed wording and fixed thresholds, with no generative AI: the same figures always give the same
sentences. They describe the portfolio and never say what to do about it.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from conifer_harness.analysis import PortfolioAnalysis, Report
from conifer_harness.measures import at_a_glance, pct

MAX_FINDINGS = 4
# Starting points, to be tuned on real portfolios.
RISK_RATIO = 1.5  # a holding stands out when its share of risk is this many times its weight...
RISK_GAP = 0.10  # ...and at least this far above it
ALIKE = 0.80  # correlation from which two holdings are said to move closely together


@dataclass(frozen=True)
class Line:
    """One row of a finding: what it is about, and its figure."""

    text: str
    figure: str
    portfolio: int | None = None  # which portfolio, in a comparison


@dataclass(frozen=True)
class Finding:
    title: str
    lines: list[Line]
    note: str  # how to read the figures
    size: float  # how much of the portfolio it concerns, 0 to 1: the largest comes first
    always: bool = False  # shown however many others there are


_PLAN = re.compile(
    r"[\s\-\u2013(]+(direct|regular)(\s*plan\b.*|[\s\-\u2013]+(growth|idcw|dividend)\b.*|\)?\s*)$"
    r"|[\s\-\u2013]+growth( option)?\s*$",
    re.I,
)


def short_names(keys: Iterable[str], names: dict[str, str], limit: int = 48) -> dict[str, str]:
    """Names without 'Direct Plan - Growth', for sentences and charts, and never two the same: the
    direct and regular plans of one fund keep that part of the name."""
    full = {k: names.get(k, k) for k in keys}
    # twice, for names that put the option before the plan: 'Gold Fund Growth - Direct'
    brief = {k: cut_middle(_PLAN.sub("", _PLAN.sub("", n)).strip() or n, limit) for k, n in full.items()}
    seen = Counter(brief.values())
    out: dict[str, str] = {}
    for k, n in brief.items():
        name = n if seen[n] == 1 else cut_middle(full[k], limit)
        copies = sum(1 for x in out.values() if x == name or x.startswith(f"{name} ("))
        out[k] = f"{name} ({copies + 1})" if copies else name
    return out


def cut_middle(name: str, limit: int) -> str:
    """Shortened in the middle: the start names the fund house, the end tells its funds apart."""
    if len(name) <= limit:
        return name
    end = (limit - 3) * 2 // 5
    return f"{name[: limit - 3 - end].rstrip()}...{name[-end:].lstrip()}"


def findings(report: Report, names: dict[str, str]) -> list[Finding]:
    """At most MAX_FINDINGS, largest first. The range of outcomes and any weight left out are always
    among them, so a reader never misses that part of the portfolio isn't in the figures."""
    about_holdings = [*_only_one(report, names), *_risky(report, names), *_alike(report, names)]
    if not about_holdings:
        about_holdings = [
            Finding(
                "Nothing stands out among the holdings",
                [],
                "No holding's share of risk is far above its weight, and no two holdings move closely "
                "together.",
                0.0,
            )
        ]
    found = [_outcomes(report), *_left_out(report), *about_holdings]
    found.sort(key=lambda f: (not f.always, -f.size))
    return sorted(found[:MAX_FINDINGS], key=lambda f: -f.size)


def _portfolios(report: Report) -> list[tuple[int | None, PortfolioAnalysis]]:
    return [(i if report.is_comparison else None, a) for i, a in enumerate(report.portfolios)]


def _short(a: PortfolioAnalysis, names: dict[str, str]) -> dict[str, str]:
    return short_names(dict.fromkeys([*a.saved, *a.weights]), names)


def _finding(title: str, hits: list[tuple[float, Line]], note: str, always: bool = False) -> list[Finding]:
    """One finding for every portfolio it holds for, or none. hits: (size, line)."""
    if not hits:
        return []
    return [Finding(title, [line for _, line in hits], note, max(size for size, _ in hits), always)]


def _only_one(report: Report, names: dict[str, str]) -> list[Finding]:
    hits = []
    for i, a in _portfolios(report):
        if len(a.weights) == 1:
            only = next(iter(a.weights))
            hits.append((1.0, Line(_short(a, names)[only], "100%", i)))
    return _finding("All of the risk is in one holding", hits, "It is the only holding analysed.")


def _risky(report: Report, names: dict[str, str]) -> list[Finding]:
    """The holding furthest above its weight."""
    hits = []
    for i, a in _portfolios(report):
        top = max(a.risk_share, key=lambda isin, a=a: a.risk_share[isin] - a.analysed[isin])
        share, weight = a.risk_share[top], a.analysed[top]
        if share >= RISK_RATIO * weight and share - weight >= RISK_GAP:
            text = f"{_short(a, names)[top]}, {pct(weight, places=0)} of the money"
            hits.append((share - weight, Line(text, f"{pct(share, places=0)} of risk", i)))
    return _finding(
        "More risk than its weight", hits, "Share of risk: how much of the ups and downs it accounts for."
    )


def _alike(report: Report, names: dict[str, str]) -> list[Finding]:
    """The two holdings that move most alike."""
    hits = []
    for i, a in _portfolios(report):
        pair, short = a.most_alike, _short(a, names)
        if pair and pair.correlation >= ALIKE:
            doubled_up = min(a.weights[pair.a], a.weights[pair.b])
            text = f"{short[pair.a]} and {short[pair.b]}"
            hits.append((doubled_up, Line(text, f"{pair.correlation:.2f}", i)))
    return _finding("Holdings that move closely together", hits, "Correlation: 1 means always together.")


def _outcomes(report: Report) -> Finding:
    glance = {label: shown for label, shown, _ in at_a_glance(report)}
    bad, loss = glance["Bad case (bottom 10%)"], glance["Chance of a loss"]
    hits = [
        (
            max(0.0, -a.horizons[report.horizon_months]["Bottom 10%"]),
            Line(f"{loss[n]} chance of a loss", bad[n], i),
        )
        for n, (i, a) in enumerate(_portfolios(report))
    ]
    months = "1 month" if report.horizon_months == 1 else f"{report.horizon_months} months"
    [found] = _finding(
        f"Bad case over {months}", hits, "One in ten simulations did worse than the bad case.", always=True
    )
    return found


def _left_out(report: Report) -> list[Finding]:
    hits = []
    for i, a in _portfolios(report):
        if a.excluded:
            share = sum(e.weight for e in a.excluded) / sum(a.saved.values())
            count = "1 holding" if len(a.excluded) == 1 else f"{len(a.excluded)} holdings"
            hits.append((share, Line(f"{count} without usable prices", pct(share), i)))
    return _finding(
        "Left out of the analysis", hits, "The figures cover the rest, scaled up to 100%.", always=True
    )
