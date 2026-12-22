"""Turn a parsed CAS into portfolio weights after the user confirms what's in it.

The CAS bytes and password go straight to conifer.ingest.cas.parse_cas and are never written
anywhere; only the result (instrument, value, how it was matched) reaches this module.
"""

from __future__ import annotations

from dataclasses import dataclass

from conifer.ingest.cas import CasError, CasParseError, parse_cas
from conifer.ingest.master import get_master
from conifer.ingest.merge import MAX_STATEMENTS, MergeError, merge_statements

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


def _master():
    """casparser's instrument list, falling back to the prices database for ISINs it lacks."""
    from conifer_harness import services
    from conifer_harness.matching import WithPricesFallback

    return WithPricesFallback(get_master(), lambda isins: services.prices().names(isins))


def read_statement(data: bytes, password: str, reader=None) -> dict:
    """Parse in memory. Raises ValueError with a message safe to show."""
    try:
        kwargs = {"reader": reader} if reader else {}
        return parse_cas(data, password, _master(), **kwargs).to_dict()
    except CasParseError as exc:
        raise ValueError(ERROR_TEXT[exc.kind]) from None
    finally:
        del data, password


def read_statements(files: list[tuple[str, bytes, str]], reader=None) -> dict:
    """Read up to three statements (file name, bytes, password) and combine them into one
    portfolio. Raises ValueError naming the file that failed, with a message safe to show."""
    if not files:
        raise ValueError("Choose at least one PDF.")
    if len(files) > MAX_STATEMENTS:
        raise ValueError(f"Choose at most {MAX_STATEMENTS} statements.")
    results = []
    try:
        for name, data, password in files:
            try:
                results.append(read_statement(data, password, reader))
            except ValueError as exc:
                raise ValueError(f"{name}: {exc}") from None
        return merge_statements(results)
    except MergeError as exc:
        raise ValueError(str(exc)) from None
    finally:
        del files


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
