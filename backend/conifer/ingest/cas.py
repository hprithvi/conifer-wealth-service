"""Read a Consolidated Account Statement (CAS) PDF in memory and keep only holdings.

Supports the four statements casparser reads: CAMS and KFintech (mutual funds, detailed or
summary) and NSDL and CDSL (demat: stocks, ETFs, funds, bonds, NPS).

The PDF carries name, PAN, email, phone, address, folio numbers and every transaction. None of
that leaves this module: the result holds only instrument, value and how it was matched. The
PDF bytes and password are never logged, written to disk or stored.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import secrets
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any

from conifer.ingest.master import Instrument, InstrumentMaster, base_name

SUGGESTION_FLOOR = 80.0  # below this, a name is not worth offering as a suggestion

MAX_CAS_BYTES = 10 * 1024 * 1024

# Fund units held as folios (CAMS/KFintech, and the "Mutual Fund Folios" section of an NSDL or
# CDSL statement) versus units in a demat account. The same folio units appear in both kinds of
# statement; demat units appear only in the depository statement.
FOLIO, DEMAT = "folio", "demat"
FOLIO_ACCOUNT_TYPES = {"mutual fund folios"}
RTA_SOURCES = {"CAMS", "KFINTECH"}

# A random key made when the process starts and never saved. Fingerprints of PANs and demat
# account numbers made with it let two statements read together be compared, and can't be turned
# back into the PAN or account number, nor matched with anything outside this process.
_FINGERPRINT_KEY = secrets.token_bytes(32)


def fingerprint(text: str) -> str:
    return hmac.new(_FINGERPRINT_KEY, text.strip().upper().encode(), hashlib.sha256).hexdigest()[:16]


class CasError(StrEnum):
    WRONG_PASSWORD = "WRONG_PASSWORD"  # noqa: S105 (an error label, not a password)
    UNSUPPORTED = "UNSUPPORTED"
    EMPTY = "EMPTY"
    UNREADABLE = "UNREADABLE"
    TOO_LARGE = "TOO_LARGE"


class CasParseError(Exception):
    def __init__(self, kind: CasError, message: str):
        super().__init__(message)
        self.kind = kind


PASSWORD_HINTS = {
    "CAMS": "the password you chose when requesting the statement",
    "KFINTECH": "the password you chose when requesting the statement",
    "NSDL": "your PAN in capital letters",
    "CDSL": "your PAN in capital letters",
}


@dataclass(frozen=True)
class HoldingOut:
    id: str
    isin: str
    name: str
    kind: str
    variant: str
    group: str
    value: float
    included: bool = True
    held: str = FOLIO  # FOLIO or DEMAT
    account: str = ""  # fingerprint of the demat account; "" for folios


@dataclass(frozen=True)
class CandidateOut:
    isin: str
    name: str
    kind: str
    variant: str
    group: str


@dataclass(frozen=True)
class UnmatchedOut:
    id: str
    raw: str
    value: float
    reason: str  # "plan_or_option_missing" | "no_match"
    candidates: list[CandidateOut]
    held: str = FOLIO


@dataclass(frozen=True)
class SkippedOut:
    kind: str  # "bond" | "nps" | "other"
    count: int
    value: float


@dataclass
class CasResult:
    source: str
    statementDate: str  # noqa: N815 (JSON field name shared with the frontend)
    holdings: list[HoldingOut] = field(default_factory=list)
    unmatched: list[UnmatchedOut] = field(default_factory=list)
    skipped: list[SkippedOut] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    owners: list[str] = field(default_factory=list)  # PAN fingerprints, for comparing statements

    def to_dict(self) -> dict:
        return asdict(self)


def _default_reader(data: bytes, password: str) -> Any:
    import casparser  # imported lazily so tests can inject a fake reader

    return casparser.read_cas_pdf(io.BytesIO(data), password)


def _classify_error(exc: Exception) -> CasError:
    try:
        from casparser.exceptions import CASParseError, HeaderParseError, IncorrectPasswordError
    except ImportError:  # pragma: no cover
        CASParseError = HeaderParseError = IncorrectPasswordError = ()  # type: ignore[assignment]  # noqa: N806
    text = str(exc).lower()
    if isinstance(exc, IncorrectPasswordError) or "password" in text or "decrypt" in text:
        return CasError.WRONG_PASSWORD
    if isinstance(exc, HeaderParseError) or "could not identify" in text or "unsupported" in text:
        return CasError.UNSUPPORTED
    if isinstance(exc, CASParseError):
        return CasError.UNSUPPORTED
    return CasError.UNREADABLE


def _num(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _candidate(inst: Instrument) -> CandidateOut:
    return CandidateOut(inst.isin, inst.name, inst.kind, inst.variant, inst.group)


def _suggestions(res: Any, master: InstrumentMaster) -> tuple[str, list[Instrument]]:
    """What to offer for a line we couldn't match.

    If the best match has sibling plans or options among the close candidates, the name is
    right but the variant is unstated: offer exactly those siblings. Otherwise offer the
    close names as suggestions.
    """
    close = [c for c in res.candidates if c.score >= SUGGESTION_FLOOR]
    insts = [i for i in (master.lookup(c.instrument.isin) for c in close) if i]
    if not insts:
        return "no_match", []
    top = base_name(insts[0].name)
    siblings = [i for i in insts if base_name(i.name) == top]
    if len(siblings) >= 2:
        return "plan_or_option_missing", siblings
    return "no_match", insts


Line = tuple[str | None, str, float, str, str]  # isin, name, value, held, account


def _raw_lines(raw: dict) -> tuple[list[Line], dict[str, list[float]]]:
    """(isin, name, value, held, account) for every analysable line, plus values of lines we
    leave out."""
    lines: list[Line] = []
    skipped: dict[str, list[float]] = defaultdict(list)
    for folio in raw.get("folios") or []:  # CAMS / KFintech
        for s in folio.get("schemes") or []:
            if _num(s.get("close")) <= 0:
                continue
            value = _num((s.get("valuation") or {}).get("value"))
            lines.append((s.get("isin"), str(s.get("scheme", "")).strip(), value, FOLIO, ""))
    for acct in raw.get("accounts") or []:  # NSDL / CDSL
        if str(acct.get("type") or "").strip().lower() in FOLIO_ACCOUNT_TYPES:
            held, account = FOLIO, ""
        else:
            held = DEMAT
            account = fingerprint(f"{acct.get('dp_id') or ''}|{acct.get('client_id') or ''}")
        rows = [e for e in acct.get("equities") or [] if _num(e.get("num_shares")) > 0]
        rows += [m for m in acct.get("mutual_funds") or [] if _num(m.get("balance")) > 0]
        for r in rows:
            name = str(r.get("name") or "").strip()
            lines.append((r.get("isin"), name, _num(r.get("value")), held, account))
        for b in acct.get("bonds") or []:
            skipped["bond"].append(_num(b.get("value")))
    nps = raw.get("nps")
    if nps and _num(nps.get("value")) > 0:
        skipped["nps"].append(_num(nps.get("value")))
    return lines, skipped


def _owners(raw: dict) -> list[str]:
    pans = {f.get("PAN") for f in raw.get("folios") or []}
    for acct in raw.get("accounts") or []:
        pans |= {o.get("PAN") for o in acct.get("owners") or []}
    return sorted(fingerprint(p) for p in pans if p and p.strip())


def parse_cas(data: bytes, password: str, master: InstrumentMaster,
              reader: Callable[[bytes, str], Any] = _default_reader) -> CasResult:
    """Parse CAS bytes into holdings. Raises CasParseError with a kind the UI can explain."""
    if len(data) > MAX_CAS_BYTES:
        raise CasParseError(CasError.TOO_LARGE, "the file is larger than 10 MB")
    if not data.startswith(b"%PDF"):
        raise CasParseError(CasError.UNREADABLE, "the file is not a PDF")
    try:
        parsed = reader(data, password)
    except Exception as exc:  # casparser raises several exception types  # noqa: BLE001
        raise CasParseError(_classify_error(exc), "the statement could not be read") from exc

    raw = parsed if isinstance(parsed, dict) else parsed.model_dump(mode="json", by_alias=True)
    # Investor details (name, PAN, email, phone, address), folio numbers and transactions are
    # never read past this point.
    lines, skipped_values = _raw_lines(raw)

    owners = _owners(raw)
    matched: dict[tuple[str, str, str], tuple[Instrument, float]] = {}
    other: list[float] = []
    unmatched: list[UnmatchedOut] = []
    for isin, name, value, held, account in lines:
        if value <= 0:
            continue
        inst = master.lookup(isin)
        if inst is None and not isin:
            res = master.resolver().resolve(name)
            if res.match is not None:
                inst = master.lookup(res.match.isin)
            else:
                reason, cands = _suggestions(res, master)
                unmatched.append(UnmatchedOut(f"u{len(unmatched) + 1}", name, round(value, 2), reason,
                                              [_candidate(c) for c in cands], held))
                continue
        if inst is None:  # an ISIN we know is outside the analysis, or not in the database
            outside = master.outside_kind(isin)
            if outside == "bond":  # e.g. an NCD held as shares in a demat account
                skipped_values["bond"].append(value)
            elif outside:
                other.append(value)
            elif isin and isin.upper().startswith(("INE", "INF")):
                uid = f"u{len(unmatched) + 1}"
                unmatched.append(UnmatchedOut(uid, name or isin, round(value, 2), "no_match", [], held))
            else:
                other.append(value)
            continue
        key = (inst.isin, held, account)
        prev = matched.get(key)
        matched[key] = (inst, value + (prev[1] if prev else 0.0))  # same fund in two folios

    holdings = [
        HoldingOut(f"h{i + 1}", inst.isin, inst.name, inst.kind, inst.variant, inst.group, round(value, 2),
                   held=key[1], account=key[2])
        for i, (key, (inst, value)) in enumerate(sorted(matched.items(), key=lambda kv: -kv[1][1]))
    ]
    if other:
        skipped_values["other"].extend(other)
    skipped = [SkippedOut(k, len(v), round(sum(v), 2)) for k, v in skipped_values.items() if v]

    if not holdings and not unmatched:
        raise CasParseError(CasError.EMPTY, "no holdings were found in the statement")

    warnings = []
    if raw.get("parse_warnings"):
        warnings.append("Some values in this statement didn't add up when we read it. Please check them.")
    if raw.get("cas_type") == "SUMMARY":
        warnings.append("This is a summary statement. Values are as of the statement date.")
    period = raw.get("statement_period") or {}
    return CasResult(
        source=str(raw.get("file_type") or "UNKNOWN"),
        statementDate=str(period.get("to") or ""),
        holdings=holdings,
        unmatched=unmatched,
        skipped=skipped,
        warnings=warnings,
        owners=owners,
    )
