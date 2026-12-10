"""Parse AMFI NAV text files (latest NAV and NAV history).

Both are semicolon-separated with a header row, interleaved with section lines such as
"Open Ended Schemes(Equity Scheme - Small Cap Fund)" and AMC names, and blank lines. Columns are
found by header name, not position, because AMFI has changed the layout before.

Known AMFI data errors handled here (documented by github.com/captn3m0/historical-mf-data):
ISIN placeholders such as NOTAPP or NA, ISINs typed with an "IINF" prefix or in lower case, and
NAVs like "#N/A", "#DIV/0!", "N.A.", "NA" and "B.C.". Bad NAVs are dropped and counted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

ISIN_RE = re.compile(r"^IN[A-Z0-9]{10}$")


@dataclass(frozen=True)
class NavRow:
    scheme_code: str
    isins: tuple[str, ...]  # growth/payout ISIN and reinvestment ISIN, whichever are valid
    name: str
    nav: float
    nav_date: date


@dataclass(frozen=True)
class NavFile:
    rows: list[NavRow]
    bad_values: int  # rows whose NAV could not be read


def clean_isin(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.strip().upper()
    if s.startswith("IINF"):
        s = s[1:]
    return s if ISIN_RE.match(s) else None


def _find(header: list[str], *needles: str) -> int | None:
    for i, h in enumerate(header):
        low = h.lower()
        if all(n in low for n in needles):
            return i
    return None


def parse_nav_text(text: str) -> NavFile:
    lines = [ln.strip() for ln in text.splitlines()]
    header_at = next((i for i, ln in enumerate(lines) if ln.lower().startswith("scheme code;")), None)
    if header_at is None:
        raise ValueError("AMFI file has no 'Scheme Code' header")
    header = [h.strip() for h in lines[header_at].split(";")]
    col = {
        "code": _find(header, "scheme code"),
        "name": _find(header, "scheme name"),
        "isin1": _find(header, "isin", "growth"),
        "isin2": _find(header, "isin", "reinvest"),
        "nav": _find(header, "net asset value"),
        "date": _find(header, "date"),
    }
    missing = [k for k, v in col.items() if v is None]
    if missing:
        raise ValueError(f"AMFI header is missing columns: {missing}")

    rows, bad = [], 0
    for ln in lines[header_at + 1 :]:
        parts = ln.split(";")
        if len(parts) < len(header) or not parts[col["code"]].strip().isdigit():
            continue  # blank, section or AMC line
        try:
            nav = float(parts[col["nav"]].replace(",", ""))
            nav_date = datetime.strptime(parts[col["date"]].strip(), "%d-%b-%Y").date()
        except ValueError:
            bad += 1
            continue
        if nav <= 0:
            bad += 1
            continue
        isins = tuple(i for i in (clean_isin(parts[col["isin1"]]), clean_isin(parts[col["isin2"]])) if i)
        rows.append(NavRow(parts[col["code"]].strip(), isins, parts[col["name"]].strip(), nav, nav_date))
    return NavFile(rows, bad)
