"""What to look at first in one portfolio: holdings that move together, and holdings that held its
returns back.

Fixed thresholds and fixed wording, with no generative AI. Every line is a fact about past prices.
None of them says to buy, sell or change anything: that is the investor's decision.
"""

from __future__ import annotations

from conifer_harness.analysis import PastPeriod, PortfolioAnalysis
from conifer_harness.findings import ALIKE, Finding, Line, short_names
from conifer_harness.measures import pct

MAX_LINES = 5  # named on each card; the rest are counted, and the full table has them all
MIN_PULL = 0.005  # a holding is named when it took at least half a point off the return

TITLE = "What to look at first"
NOTE = (
    "Facts from past prices, for you to weigh up. They aren't recommendations to buy, sell or hold "
    "anything, and past returns don't tell you what comes next."
)
PAIR_NOTE = (
    "Correlation runs from -1 to 1. At 0.80 or more, two holdings mostly rise and fall on the same days, "
    "so holding both spreads your money less than it seems."
)
PULL_NOTE = (
    "Points taken off the portfolio's return, compared with the holding matching it. A steady holding "
    "such as a debt fund can appear here after a strong year for shares, and still cushion a fall."
)


def pulls(a: PortfolioAnalysis, period: PastPeriod) -> list[tuple[str, float]]:
    """(ISIN, effect on the portfolio's return), the biggest drag first. The effect is weight x (the
    holding's return - the portfolio's): what the portfolio would have gained had the holding matched
    it. The effects add up to zero."""
    out = [(i, w * (period.returns[i] - period.portfolio)) for i, w in a.analysed.items()]
    return sorted(out, key=lambda t: t[1])


def drags(a: PortfolioAnalysis, period: PastPeriod) -> list[tuple[str, float]]:
    return [(i, x) for i, x in pulls(a, period) if x <= -MIN_PULL]


def _names(a: PortfolioAnalysis, names: dict[str, str]) -> dict[str, str]:
    return short_names(dict.fromkeys([*a.saved, *a.weights]), names)


def _points(x: float) -> str:
    return f"{x * 100:+.1f} pts"


def _more(count: int, one: str, many: str) -> str:
    left = count - MAX_LINES
    return f"{left} more {one if left == 1 else many} below. " if left > 0 else ""


def close_pairs(a: PortfolioAnalysis, names: dict[str, str]) -> Finding:
    found = [p for p in a.pairs if p.correlation >= ALIKE]
    if not found:
        text = "There is only one holding, so there are no pairs to compare."
        if a.most_alike:
            text = (
                f"No two holdings reach {ALIKE:.2f}. The closest pair is at {a.most_alike.correlation:.2f}."
            )
        return Finding("No holdings move closely together", [], text, 0.0)
    brief = _names(a, names)
    lines = [
        Line(
            f"{brief[p.a]} and {brief[p.b]}, {pct(a.weights[p.a] + a.weights[p.b], places=0)} of the "
            "portfolio together",
            f"{p.correlation:.2f}",
        )
        for p in found[:MAX_LINES]
    ]
    count = "1 pair moves" if len(found) == 1 else f"{len(found)} pairs move"
    note = _more(len(found), "pair is", "pairs are") + PAIR_NOTE
    return Finding(f"{count} closely together", lines, note, 1.0)


def held_back(a: PortfolioAnalysis, names: dict[str, str], period: PastPeriod) -> Finding:
    found = drags(a, period)
    whole = f"The portfolio returned {pct(period.portfolio, signed=True)} over {period.label}."
    if not found:
        text = f"No holding took {MIN_PULL * 100:.1f} points or more off it."
        return Finding(f"Nothing held returns back over {period.label}", [], f"{whole} {text}", 0.0)
    brief = _names(a, names)
    lines = []
    for i, pull in found[:MAX_LINES]:
        r = period.returns[i]
        did = f"lost {pct(-r)}" if r < 0 else f"returned {pct(r)}"
        lines.append(
            Line(f"{brief[i]}, {pct(a.analysed[i], places=0)} of the portfolio, {did}", _points(pull))
        )
    note = f"{whole} {_more(len(found), 'holding is', 'holdings are')}{PULL_NOTE}"
    return Finding(f"What held returns back over {period.label}", lines, note, 1.0)


def issues(a: PortfolioAnalysis, names: dict[str, str]) -> list[Finding]:
    return [close_pairs(a, names), *(held_back(a, names, p) for p in a.past)]


def basis(a: PortfolioAnalysis) -> str:
    """How the past returns were worked out, for under the cards."""
    spans = " and ".join(f"{p.start} to {p.end}" for p in a.past)
    return (
        f"Returns are for {spans}, as if you had bought today's weights at the start and left them alone. "
        "They aren't your own returns, which depend on when you invested. Stock prices leave out dividends, "
        "and an IDCW fund's NAV falls when it pays out."
    )


def pairs_table(a: PortfolioAnalysis, names: dict[str, str]) -> tuple[list[str], list[list[str]]]:
    """Every pair at or above the threshold."""
    rows = [
        [names.get(p.a, p.a), names.get(p.b, p.b), f"{p.correlation:.2f}"]
        for p in a.pairs
        if p.correlation >= ALIKE
    ]
    return ["Holding", "Moves with", "Correlation"], rows


def returns_table(a: PortfolioAnalysis, names: dict[str, str]) -> tuple[list[str], list[list[str]]]:
    """Every holding: weight, then its return and effect over each period, the biggest drag first."""
    header = ["Holding", "Weight"]
    for p in a.past:
        short = p.label.removeprefix("the last ").replace(" ", "\u00a0")
        header += [f"Return\n{short}", f"Effect\n{short}"]
    effect = [dict(pulls(a, p)) for p in a.past]
    rows = []
    for i in sorted(a.analysed, key=lambda i: effect[0][i]):
        row = [names.get(i, i), pct(a.analysed[i])]
        for p, e in zip(a.past, effect, strict=True):
            row += [pct(p.returns[i], signed=True), _points(e[i])]
        rows.append(row)
    return header, rows
