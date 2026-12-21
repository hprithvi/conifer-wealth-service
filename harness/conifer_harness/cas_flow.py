"""Turn a parsed CAS into portfolio weights after the user confirms what's in it.

The CAS bytes and password go straight to conifer.ingest.cas.parse_cas and are never written
anywhere; only the result (instrument, value, how it was matched) reaches this module.
"""

from __future__ import annotations

from dataclasses import dataclass

from conifer.ingest.cas import CasError, CasParseError, parse_cas
from conifer.ingest.master import get_master

ERROR_TEXT = {
    CasError.WRONG_PASSWORD: "Wrong password. CAMS uses the password you chose when requesting it; "
    "NSDL uses your PAN in capitals.",
    CasError.UNSUPPORTED: "This doesn't look like a CAMS, KFintech, NSDL or CDSL statement.",
    CasError.EMPTY: "No holdings were found in the statement.",
    CasError.UNREADABLE: "The file couldn't be read as a PDF statement.",
    CasError.TOO_LARGE: "The file is larger than 10 MB.",
}


@dataclass(frozen=True)
class CasSummary:
    matched_value: float
    unmatched_value: float
    skipped_value: float

    @property
    def total(self) -> float:
        return self.matched_value + self.unmatched_value + self.skipped_value


def read_statement(data: bytes, password: str, reader=None) -> dict:
    """Parse in memory. Raises ValueError with a message safe to show."""
    try:
        kwargs = {"reader": reader} if reader else {}
        return parse_cas(data, password, get_master(), **kwargs).to_dict()
    except CasParseError as exc:
        raise ValueError(ERROR_TEXT[exc.kind]) from None
    finally:
        del data, password


def summarise(result: dict) -> CasSummary:
    return CasSummary(
        matched_value=round(sum(h["value"] for h in result["holdings"]), 2),
        unmatched_value=round(sum(u["value"] for u in result["unmatched"]), 2),
        skipped_value=round(sum(s["value"] for s in result["skipped"]), 2),
    )


def values_by_isin(result: dict, included: set[str], resolved: dict[str, str]) -> dict[str, float]:
    """Rupee value per ISIN for the holdings the user kept, plus unmatched lines they matched by
    hand (resolved maps an unmatched line's id to the chosen ISIN)."""
    out: dict[str, float] = {}
    for h in result["holdings"]:
        if h["id"] in included:
            out[h["isin"]] = out.get(h["isin"], 0.0) + h["value"]
    for u in result["unmatched"]:
        isin = resolved.get(u["id"])
        if isin:
            out[isin] = out.get(isin, 0.0) + u["value"]
    return {k: v for k, v in out.items() if v > 0}
