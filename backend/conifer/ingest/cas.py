"""Read a Consolidated Account Statement (CAS) PDF in memory and keep only holdings.

The PDF carries name, PAN, email, phone and address. None of that leaves this module: the
parser output is reduced to ISIN, name, units and value, and the PDF bytes are never written to
disk or storage.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class CasError(StrEnum):
    WRONG_PASSWORD = "wrong_password"  # noqa: S105 (an error label, not a password)
    UNSUPPORTED = "unsupported_statement"
    EMPTY = "no_holdings_found"
    UNREADABLE = "unreadable_file"


class CasParseError(Exception):
    def __init__(self, kind: CasError, message: str):
        super().__init__(message)
        self.kind = kind


PASSWORD_HINTS = {
    "CDSL": "your PAN in capital letters",
    "NSDL": "your 8-digit NSDL client ID",
    "CAMS": "the password you set when requesting the statement",
    "KFINTECH": "the password you set when requesting the statement",
}


@dataclass(frozen=True)
class Holding:
    isin: str | None
    name: str
    units: float
    value: float
    asset_type: str  # "mutual_fund" | "equity" | "etf"


@dataclass(frozen=True)
class ParsedCas:
    holdings: list[Holding]
    unmatched: list[str]  # lines with no ISIN, for the user to fix in the confirm step


def _default_reader(data: bytes, password: str) -> Any:
    import casparser  # imported lazily so tests can inject a fake reader

    return casparser.read_cas_pdf(io.BytesIO(data), password)


def parse_cas(data: bytes, password: str,
              reader: Callable[[bytes, str], Any] = _default_reader) -> ParsedCas:
    """Parse CAS bytes. Raises CasParseError with a kind the UI can explain."""
    if not data.startswith(b"%PDF"):
        raise CasParseError(CasError.UNREADABLE, "the file is not a PDF")
    try:
        raw = reader(data, password)
    except Exception as exc:  # casparser raises several exception types
        text = str(exc).lower()
        if "password" in text or "decrypt" in text:
            raise CasParseError(CasError.WRONG_PASSWORD, "the password did not open the file") from exc
        if "unsupported" in text or "not a valid" in text:
            raise CasParseError(CasError.UNSUPPORTED, "this statement type is not supported") from exc
        raise CasParseError(CasError.UNREADABLE, "the statement could not be read") from exc

    data_dict = raw if isinstance(raw, dict) else getattr(raw, "model_dump", lambda: raw)()
    holdings: list[Holding] = []
    unmatched: list[str] = []

    for folio in data_dict.get("folios", []) or []:
        for scheme in folio.get("schemes", []) or []:
            name = str(scheme.get("scheme", "")).strip()
            isin = scheme.get("isin")
            valuation = scheme.get("valuation") or {}
            units = float(scheme.get("close") or 0)
            value = float(valuation.get("value") or 0)
            if units <= 0:
                continue
            if not isin:
                unmatched.append(name)
            holdings.append(Holding(isin, name, units, value, "mutual_fund"))

    for account in data_dict.get("accounts", []) or []:
        for eq in account.get("equities", []) or []:
            units = float(eq.get("num_shares") or 0)
            if units <= 0:
                continue
            name = str(eq.get("name", "")).strip()
            isin = eq.get("isin")
            if not isin:
                unmatched.append(name)
            holdings.append(Holding(isin, name, units, float(eq.get("value") or 0), "equity"))

    if not holdings:
        raise CasParseError(CasError.EMPTY, "no holdings were found in the statement")
    # Investor details (name, PAN, email, phone, address) are deliberately dropped here.
    return ParsedCas(holdings=holdings, unmatched=unmatched)
