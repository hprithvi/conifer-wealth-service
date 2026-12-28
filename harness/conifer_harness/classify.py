"""Broad asset type of a holding, for the report's split by type: from the AMFI sub-category when the
price database has one, otherwise from the name."""

from __future__ import annotations

import re

from conifer_harness.prices import Listing

EQUITY, DEBT, HYBRID, GOLD, INTERNATIONAL, STOCKS, OTHER = (
    "Equity funds",
    "Debt",
    "Hybrid",
    "Gold & silver",
    "International",
    "Stocks",
    "Other",
)
ORDER = [STOCKS, EQUITY, INTERNATIONAL, HYBRID, DEBT, GOLD, OTHER]

_GOLD = re.compile(r"\b(gold|silver)\b", re.I)
_INTL = re.compile(
    r"overseas|international|global|world|\bus\b|u\.s\.|nasdaq|s&p 500|s & p 500|nyse|china|japan|"
    r"europe|emerging|hang seng|taiwan",
    re.I,
)
_DEBT = re.compile(
    r"debt|liquid|overnight|money market|gilt|bond|duration|credit risk|banking and psu|floater|"
    r"\bfmp\b|fixed maturity|treasury|g-?sec|\bsdl\b|psu bond|target maturity|crisil ibx|nifty .*bond",
    re.I,
)
_HYBRID = re.compile(
    r"hybrid|balanced|asset allocation|multi asset|arbitrage|equity savings|retirement|children",
    re.I,
)


def asset_type(listing: Listing | None, name: str = "") -> str:
    if listing is not None and listing.kind == "stock":
        return STOCKS
    category = (listing.category if listing else None) or ""
    text = f"{category} {listing.name if listing else ''} {name}"
    if _GOLD.search(category) or (not category and _GOLD.search(text)):
        return GOLD
    if "fof overseas" in category.lower() or _INTL.search(text):
        return INTERNATIONAL
    if category.lower().startswith("debt") or (
        not category.lower().startswith("equity") and _DEBT.search(text)
    ):
        return DEBT
    if category.lower().startswith("hybrid") or _HYBRID.search(text):
        return HYBRID
    if (
        category.lower().startswith(("equity", "other scheme - index", "other scheme - other  etfs"))
        or text.strip()
    ):
        return EQUITY if (listing is None or listing.kind != "stock") else STOCKS
    return OTHER


def split_by_type(
    weights: dict[str, float], listings: dict[str, Listing], names: dict[str, str] | None = None
) -> dict[str, float]:
    out: dict[str, float] = {}
    for isin, w in weights.items():
        kind = asset_type(listings.get(isin), (names or {}).get(isin, ""))
        out[kind] = out.get(kind, 0.0) + w
    return {k: out[k] for k in ORDER if k in out}
