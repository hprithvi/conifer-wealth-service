"""Instrument master: what each ISIN in a CAS is, and how to label and group it.

Backed by the ISIN database that ships with casparser (casparser-isin, MIT). It is opened
read-only and never written. Funds come from its `scheme` table (name, SEBI category), stocks
and other securities from its `isin` table (issuer, type, NSE symbol).

Rules that matter for the analysis:
- Plan and option are read from the scheme name. A pre-2013 scheme name without "Direct" is a
  Regular plan.
- About a third of schemes have no SEBI category. We borrow it from a sibling plan of the same
  fund (same name once plan and option are removed); if none has one, it is left uncategorised.
- Exchange-traded funds are funds whose name says ETF and is not a fund of funds.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from conifer.resolver.fuzzy import Instrument as ResolverInstrument
from conifer.resolver.fuzzy import Resolver, detect_option

KINDS = ("mutual_fund", "etf", "stock")
AUTO_MATCH_THRESHOLD = 97.0
AUTO_MATCH_GAP = 5.0


@dataclass(frozen=True)
class Instrument:
    isin: str
    name: str
    kind: str  # one of KINDS
    plan: str | None  # "direct" | "regular" for funds, None for stocks and ETFs
    option: str | None  # "growth" | "idcw" for funds, None otherwise
    group: str  # fund category ("Small cap") or "Stocks" until NSE industries are loaded
    symbol: str | None = None

    @property
    def variant(self) -> str:
        parts = [p.capitalize() if p != "idcw" else "IDCW" for p in (self.plan, self.option) if p]
        return " · ".join(parts)


_PLAN_OPTION = re.compile(
    r"\b(direct|regular|retail|institutional|plan|option|growth|idcw|dividend|payout|"
    r"reinvestment|reinvest|transfer|monthly|quarterly|half yearly|annual|daily|weekly|"
    r"fortnightly|bonus)\b"
)


def base_name(name: str) -> str:
    """Fund name with plan and option words removed, for finding sibling plans."""
    s = re.sub(r"[^a-z0-9 ]", " ", name.lower())
    s = _PLAN_OPTION.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


def short_category(sebi_category: str | None) -> str | None:
    """'Equity Scheme - Small Cap Fund' -> 'Small cap'; 'Other Scheme - FoF Domestic' -> 'FoF domestic'."""
    if not sebi_category:
        return None
    tail = sebi_category.split(" - ", 1)[-1].strip()
    tail = re.sub(r"\s+fund$", "", tail, flags=re.I)
    tail = re.sub(r"\s+", " ", tail).lower()
    tail = re.sub(r"\bfof\b", "FoF", tail)
    tail = re.sub(r"\betfs?\b", lambda m: m.group(0).upper().replace("S", "s"), tail)
    return tail[:1].upper() + tail[1:]


def _etf_group(name: str) -> str:
    n = name.lower()
    if "gold" in n:
        return "Gold"
    if "silver" in n:
        return "Silver"
    if any(w in n for w in ("liquid", "gilt", "bond", "g-sec", "gsec", "sdl", "bharat bond")):
        return "Debt ETF"
    return "Equity ETF"


def classify_fund(isin: str, name: str, category: str | None) -> Instrument:
    lower = name.lower()
    is_etf = "etf" in lower.split() or " etf" in lower
    is_fof = "fof" in lower or "fund of fund" in lower
    if is_etf and not is_fof:
        return Instrument(isin, name, "etf", None, None, short_category(category) or _etf_group(name))
    plan = "direct" if "direct" in lower else "regular"
    option = detect_option(name) or ("growth" if "bonus" not in lower else None)
    return Instrument(isin, name, "mutual_fund", plan, option, short_category(category) or "Uncategorised")


def default_db_path() -> Path:
    import casparser_isin

    return Path(casparser_isin.__file__).with_name("isin.db")


class InstrumentMaster:
    def __init__(self, db_path: Path | str):
        uri = f"file:{Path(db_path).as_posix()}?mode=ro"
        self._db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self._sibling_category: dict[str, str] | None = None
        self._resolver: Resolver | None = None

    def _siblings(self) -> dict[str, str]:
        if self._sibling_category is None:
            rows = self._db.execute("select name, sebi_category from scheme where sebi_category is not null")
            self._sibling_category = {base_name(n): c for n, c in rows}
        return self._sibling_category

    def lookup(self, isin: str | None) -> Instrument | None:
        if not isin:
            return None
        isin = isin.strip().upper()
        row = self._db.execute(
            "select name, sebi_category from scheme where isin = ? order by last_seen desc limit 1", (isin,)
        ).fetchone()
        if row:
            name, category = row
            return classify_fund(isin, name, category or self._siblings().get(base_name(name)))
        row = self._db.execute(
            "select name, issuer, type, symbol from isin where isin = ?", (isin,)
        ).fetchone()
        if not row:
            return None
        name, issuer, kind, symbol = row
        if kind == "EQUITY SHARES":
            return Instrument(isin, issuer or name, "stock", None, None, "Stocks", symbol)
        if isin.startswith("INF"):  # a fund listed on an exchange but missing from the scheme table
            return classify_fund(isin, name, None)
        return None  # bonds, debentures, AIFs, government securities: outside the analysis

    def outside_kind(self, isin: str | None) -> str | None:
        """For an ISIN the database knows but the analysis leaves out: "bond" for debentures,
        bonds and government securities, "other" for anything else. None if unknown."""
        if not isin:
            return None
        row = self._db.execute("select type from isin where isin = ?", (isin.strip().upper(),)).fetchone()
        if not row:
            return None
        kind = (row[0] or "").upper()
        return (
            "bond" if any(w in kind for w in ("DEBENTURE", "BOND", "GOVERNMENT", "G-SEC", "NCD")) else "other"
        )

    def resolver(self) -> Resolver:
        """Fuzzy matcher over every fund scheme, for CAS lines that arrive without an ISIN."""
        if self._resolver is None:
            items = []
            for isin, name, category in self._db.execute("select isin, name, sebi_category from scheme"):
                inst = classify_fund(isin, name, category)
                items.append(ResolverInstrument(isin, name, inst.plan, inst.option))
            # Strict: CAMS/KFintech lines normally carry an ISIN, so name matching is a fallback,
            # and renamed funds ("Bluechip" -> "Large Cap") make near-misses look convincing.
            self._resolver = Resolver(items, threshold=AUTO_MATCH_THRESHOLD, ambiguity_gap=AUTO_MATCH_GAP)
        return self._resolver


@lru_cache(maxsize=1)
def get_master() -> InstrumentMaster:
    return InstrumentMaster(default_db_path())
