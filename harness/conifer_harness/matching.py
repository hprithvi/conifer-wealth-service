"""The instrument list used to match statement lines, with the prices database as a fallback.

casparser's ISIN list doesn't yet have many newer ETF ISINs (Nippon India Nifty BeES
INF204KB14I2, HDFC Gold ETF INF179KC1981, ...). A statement holding one would show it under
"Lines that need a match" with nothing to pick. The prices database lists them, with the AMFI
category that says they're ETFs, so an ISIN the list doesn't know is looked up there before the
line is given up on. Lookups are read-only, and a database error just means no fallback.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from conifer.ingest.master import Instrument, InstrumentMaster, _etf_group, classify_fund, short_category

from conifer_harness.prices import Listing


def instrument_from_listing(listing: Listing) -> Instrument:
    if listing.kind == "stock":
        return Instrument(listing.isin, listing.name, "stock", None, None, "Stocks", listing.symbol)
    if listing.kind == "etf":
        group = short_category(listing.category) or _etf_group(listing.name)
        return Instrument(listing.isin, listing.name, "etf", None, None, group, listing.symbol)
    return classify_fund(listing.isin, listing.name, listing.category)


class WithPricesFallback:
    """An InstrumentMaster that also asks the prices database about ISINs it doesn't know."""

    def __init__(self, master: InstrumentMaster, names: Callable[[list[str]], dict[str, Listing]]):
        self._master, self._names = master, names
        self._cache: dict[str, Instrument | None] = {}

    def lookup(self, isin: str | None) -> Instrument | None:
        found = self._master.lookup(isin)
        if found is not None or not isin:
            return found
        key = isin.strip().upper()
        if key not in self._cache:
            try:
                listing = self._names([key]).get(key)
            except Exception:  # noqa: BLE001 - the database being away must not break reading a CAS
                listing = None
            self._cache[key] = instrument_from_listing(listing) if listing else None
        return self._cache[key]

    def __getattr__(self, name: str) -> Any:  # outside_kind, resolver, ...
        return getattr(self._master, name)
