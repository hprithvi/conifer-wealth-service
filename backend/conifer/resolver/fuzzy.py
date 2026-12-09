"""Resolve free-text fund or stock names to a single instrument (by ISIN).

Fund names differ across sources ("Aditya Birla SL Mfg. Equity Fund(G)-Direct Plan" vs the AMFI
name). Matching is done on normalised names with rapidfuzz, and two hard rules apply:

1. Plan (Direct/Regular) and option (Growth/IDCW) must agree when the query states them.
   Picking the wrong option changes returns, so a near-identical name is not good enough.
2. Below the confidence threshold, nothing is auto-selected: the user picks from candidates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process

ABBREVIATIONS = {
    r"\bsl\b": "sun life",
    r"\bmfg\b": "manufacturing",
    r"\bpru\b": "prudential",
    r"\bgr\b": "growth",
    r"\bg\b": "growth",
    r"\bdir\b": "direct",
    r"\breg\b": "regular",
    r"\bidcw\b": "idcw",
    r"\bdividend\b": "idcw",
    r"\bdiv\b": "idcw",
    r"\bpayout\b": "payout",
    r"\breinvestment\b": "reinvest",
    r"\breinv\b": "reinvest",
    r"&": " and ",
}
NOISE = re.compile(r"\b(fund|plan|option|scheme|the|formerly known as.*)\b")


@dataclass(frozen=True)
class Instrument:
    isin: str
    name: str
    plan: str | None = None  # "direct" | "regular" | None for stocks and ETFs
    option: str | None = None  # "growth" | "idcw" | None


@dataclass(frozen=True)
class Candidate:
    instrument: Instrument
    score: float


@dataclass(frozen=True)
class Resolution:
    query: str
    match: Instrument | None  # set only when confident and unambiguous
    candidates: list[Candidate]


def normalise(name: str) -> str:
    s = name.lower()
    s = re.sub(r"[()\[\]\-_/.,]", " ", s)
    for pattern, repl in ABBREVIATIONS.items():
        s = re.sub(pattern, repl, s)
    s = NOISE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def detect_plan(name: str) -> str | None:
    n = normalise(name)
    if "direct" in n:
        return "direct"
    if "regular" in n:
        return "regular"
    return None


def detect_option(name: str) -> str | None:
    n = normalise(name)
    if "growth" in n:
        return "growth"
    if "idcw" in n:
        return "idcw"
    return None


def match_score(a: str, b: str, **_: object) -> float:
    """Average of token-set and token-sort similarity.

    Token-set alone scores 100 whenever one name's words are a subset of the other's, so
    "Kotak Emerging Equity" would perfectly match "Kotak Global Emerging Market Overseas Equity
    FoF". Averaging with token-sort penalises the extra words.
    """
    return (fuzz.token_set_ratio(a, b) + fuzz.token_sort_ratio(a, b)) / 2


class Resolver:
    def __init__(self, instruments: list[Instrument], threshold: float = 90.0,
                 ambiguity_gap: float = 3.0, limit: int = 5):
        self.instruments = instruments
        self.threshold = threshold
        self.ambiguity_gap = ambiguity_gap
        self.limit = limit
        self._by_isin = {i.isin: i for i in instruments}
        self._names = [normalise(i.name) for i in instruments]

    def resolve(self, query: str) -> Resolution:
        q = query.strip()
        if q.upper() in self._by_isin:  # exact ISIN wins outright
            inst = self._by_isin[q.upper()]
            return Resolution(query, inst, [Candidate(inst, 100.0)])

        plan, option = detect_plan(q), detect_option(q)
        pool = [
            (idx, inst) for idx, inst in enumerate(self.instruments)
            if (plan is None or inst.plan in (None, plan))
            and (option is None or inst.option in (None, option))
        ]
        if not pool:
            return Resolution(query, None, [])

        choices = {idx: self._names[idx] for idx, _ in pool}
        hits = process.extract(normalise(q), choices, scorer=match_score, limit=self.limit)
        candidates = [Candidate(self.instruments[idx], float(score)) for _, score, idx in hits]

        match = None
        if candidates and candidates[0].score >= self.threshold:
            gap = candidates[0].score - (candidates[1].score if len(candidates) > 1 else 0.0)
            # Ambiguous plan/option on a fund: never auto-pick between variants.
            top = candidates[0].instrument
            variant_unspecified = top.plan is not None and (plan is None or option is None)
            if gap >= self.ambiguity_gap and not variant_unspecified:
                match = top
        return Resolution(query, match, candidates)
