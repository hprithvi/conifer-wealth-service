"""Combine up to three parsed statements into one portfolio without counting anything twice.

A mutual fund folio appears in the CAMS/KFintech statement and again in the "Mutual Fund
Folios" section of an NSDL or CDSL statement: those are the same units, counted once, from the
CAMS/KFintech statement (requested on demand, so usually the fresher). Units held in a demat
account appear only in the depository statement and are added. A demat account that appears in
both an NSDL and a CDSL statement is counted once; different demat accounts are added.

Works on CasResult.to_dict() output, so nothing personal is involved: demat accounts and PANs
are compared by in-memory fingerprints only.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from conifer.ingest.cas import DEMAT, FOLIO, RTA_SOURCES

MAX_STATEMENTS = 3
MAX_DATE_GAP_DAYS = 31


class MergeError(ValueError):
    """Statements that can't be read together. The message is safe to show."""


def _is_rta(result: dict) -> bool:
    return str(result["source"]).upper() in RTA_SOURCES


def _label(result: dict) -> str:
    source = str(result["source"]).upper()
    return "CAMS/KFintech" if source in RTA_SOURCES else source


def _as_date(text: str) -> date | None:
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except (TypeError, ValueError):
            continue
    return None


def merge_statements(results: list[dict]) -> dict:
    """One combined result in the same shape as a single statement's, plus `statements` (what each
    one held) and, on every holding, `sources` and `note` explaining how it was counted."""
    if not results:
        raise MergeError("Read at least one statement.")
    if len(results) > MAX_STATEMENTS:
        raise MergeError(f"Read at most {MAX_STATEMENTS} statements together.")
    sources = [str(r["source"]).upper() for r in results]
    if sum(_is_rta(r) for r in results) > 1:
        raise MergeError(
            "Two CAMS/KFintech statements would count the same funds twice. Use one: the CAMS+KFintech "
            "statement already covers funds at both."
        )
    for s in set(sources):
        if sources.count(s) > 1:
            raise MergeError(f"Two {s} statements would count the same holdings twice. Use the latest one.")

    labels = [_label(r) for r in results]
    rta = next((i for i, r in enumerate(results) if _is_rta(r)), None)
    rta_folio_isins = (
        {h["isin"] for h in results[rta]["holdings"] if h.get("held", FOLIO) == FOLIO}
        if rta is not None
        else set()
    )
    dates = [_as_date(r.get("statementDate") or "") for r in results]

    # Demat accounts seen in more than one statement are taken from the latest statement only.
    account_owner: dict[str, int] = {}
    for i, r in enumerate(results):
        for h in r["holdings"]:
            if h.get("held") == DEMAT and h.get("account"):
                j = account_owner.get(h["account"])
                if j is None or (dates[i] or date.min) > (dates[j] or date.min):
                    account_owner[h["account"]] = i

    pieces: dict[str, list[tuple[int, dict]]] = defaultdict(list)  # isin -> (statement, holding)
    notes: dict[str, set[str]] = defaultdict(set)
    for i, r in enumerate(results):
        for h in r["holdings"]:
            held = h.get("held", FOLIO)
            if held == FOLIO and rta is not None and i != rta:
                if h["isin"] in rta_folio_isins:
                    notes[h["isin"]].add(f"fund folio in both statements, counted once (from {labels[rta]})")
                    continue
                notes[h["isin"]].add(
                    f"fund folio only in the {labels[i]} statement; untick it if it was sold"
                )
            if held == DEMAT and h.get("account") and account_owner.get(h["account"]) != i:
                notes[h["isin"]].add("same demat account in two statements, counted once")
                continue
            pieces[h["isin"]].append((i, h))

    holdings = []
    for isin, parts in pieces.items():
        first = parts[0][1]
        helds = {h.get("held", FOLIO) for _, h in parts}
        if helds == {FOLIO, DEMAT}:
            notes[isin].add("folio units and demat units added")
        elif len({i for i, _ in parts}) > 1:
            notes[isin].add("held in two demat accounts, added")
        holdings.append(
            {
                **{k: first[k] for k in ("isin", "name", "kind", "variant", "group")},
                "value": round(sum(h["value"] for _, h in parts), 2),
                "included": True,
                "sources": " + ".join(dict.fromkeys(labels[i] for i, _ in parts)),
                "note": "; ".join(sorted(notes[isin])),
            }
        )
    holdings.sort(key=lambda h: -h["value"])
    for n, h in enumerate(holdings, 1):
        h["id"] = f"h{n}"

    unmatched = []
    for i, r in enumerate(results):
        for u in r["unmatched"]:
            if u.get("held", FOLIO) == FOLIO and rta is not None and i != rta:
                continue  # an unnamed folio line from a depository statement: the CAMS one has it
            unmatched.append({**u, "id": f"s{i + 1}-{u['id']}", "raw": u["raw"]})

    skipped_values: dict[str, list[float]] = defaultdict(list)
    skipped_counts: dict[str, int] = defaultdict(int)
    for r in results:
        for s in r["skipped"]:
            skipped_values[s["kind"]].append(s["value"])
            skipped_counts[s["kind"]] += s["count"]
    skipped = [
        {"kind": k, "count": skipped_counts[k], "value": round(sum(v), 2)} for k, v in skipped_values.items()
    ]

    warnings = [
        w if len(results) == 1 else f"{labels[i]}: {w}" for i, r in enumerate(results) for w in r["warnings"]
    ]
    known = [d for d in dates if d]
    if len(known) > 1 and (max(known) - min(known)).days > MAX_DATE_GAP_DAYS:
        warnings.append(
            f"The statements are {(max(known) - min(known)).days} days apart, so their values are from "
            "different dates. Use statements from around the same date for an accurate picture."
        )
    owner_sets = [set(r.get("owners") or []) for r in results]
    known_owners = [s for s in owner_sets if s]
    if len(known_owners) > 1 and not set.intersection(*known_owners):
        warnings.append(
            "These statements seem to belong to different investors (their PANs don't match). "
            "Read them together only if that's intended."
        )

    statements = [
        {
            "source": labels[i],
            "date": r.get("statementDate") or "",
            "value": round(sum(h["value"] for h in r["holdings"]), 2),
            "holdings": len(r["holdings"]),
        }
        for i, r in enumerate(results)
    ]
    latest = max(known) if known else None
    return {
        "source": " + ".join(labels),
        "statementDate": latest.strftime("%d-%b-%Y") if latest else (results[0].get("statementDate") or ""),
        "holdings": holdings,
        "unmatched": unmatched,
        "skipped": skipped,
        "warnings": warnings,
        "statements": statements,
    }
