"""Rule-based comparison of two portfolios' risk, with fixed wording.

No generative AI: the same inputs always give the same verdict and sentence, the reasons can be
shown, and the wording never drifts into advice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Verdict(StrEnum):
    MORE = "more risky"
    LESS = "less risky"
    SIMILAR = "about equally risky"


@dataclass(frozen=True)
class RiskProfile:
    annual_volatility: float  # e.g. 0.18
    p10_return: float  # simulated 10th-percentile total return, e.g. -0.12
    max_drawdown: float  # positive fraction, e.g. 0.30
    diversification: float  # 0-100, higher is better


@dataclass(frozen=True)
class Comparison:
    verdict: Verdict
    worse_on: list[str] = field(default_factory=list)
    better_on: list[str] = field(default_factory=list)
    sentence: str = ""


# A metric counts as worse or better only when it moves by more than this share of its value.
RELATIVE_MARGIN = 0.05
# Minimum count of metrics that must agree before the verdict leaves "about equally risky".
MAJORITY = 3


def _riskier(metric: str, model: float, current: float) -> int:
    """+1 if model is riskier on this metric, -1 if safer, 0 if within the margin."""
    if metric == "diversification":  # higher score = less risk
        model, current = -model, -current
    if metric == "p10_return":  # a lower 10th-percentile return = more risk
        model, current = -model, -current
    base = max(abs(current), 1e-9)
    change = (model - current) / base
    if change > RELATIVE_MARGIN:
        return 1
    if change < -RELATIVE_MARGIN:
        return -1
    return 0


LABELS = {
    "annual_volatility": "volatility",
    "p10_return": "bad-case (10th percentile) return",
    "max_drawdown": "largest past fall",
    "diversification": "diversification",
}


def compare(model: RiskProfile, current: RiskProfile, worst_case_only: bool = False) -> Comparison:
    """Compare a model portfolio with the current one.

    With worst_case_only, the verdict uses only the 10th-percentile return, as the user can
    choose in settings.
    """
    metrics = ["p10_return"] if worst_case_only else list(LABELS)
    votes = {m: _riskier(m, getattr(model, m), getattr(current, m)) for m in metrics}
    worse = [LABELS[m] for m, v in votes.items() if v > 0]
    better = [LABELS[m] for m, v in votes.items() if v < 0]

    needed = 1 if worst_case_only else MAJORITY
    if len(worse) >= needed:
        verdict = Verdict.MORE
    elif len(better) >= needed:
        verdict = Verdict.LESS
    else:
        verdict = Verdict.SIMILAR

    level = "about as risky as" if verdict is Verdict.SIMILAR else f"{verdict.value} than"
    sentence = f"Based on past data, the model portfolio is {level} the current one."
    if verdict is Verdict.MORE:
        sentence += f" It scores worse on {_join(worse)}."
    elif verdict is Verdict.LESS:
        sentence += f" It scores better on {_join(better)}."
    elif worse or better:
        sentence += " The measures point in different directions."
    sentence += " This is analysis, not investment advice."
    return Comparison(verdict=verdict, worse_on=worse, better_on=better, sentence=sentence)


def _join(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]
