"""A made-up statement for trying the CAS flow without a real one.

It is not a PDF: two small statements in the shape the PDF reader returns (one CAMS, one NSDL)
go through the same matching and merging as a real upload, so the confirm and save steps behave
exactly as they would. The holdings and values are drawn at random, with a fixed seed, from
instruments that have full price history; the investor details are obviously fake.
"""

from __future__ import annotations

import numpy as np

from conifer_harness.cas_flow import read_statements
from conifer_harness.landing import SAMPLE_POOL

SAMPLE_SEED = 7
SAMPLE_BANNER = (
    "Sample statement: made-up holdings, not a real investor's. Nothing here came from a real CAS."
)
_PERSON = {"name": "Sample Investor", "email": "", "mobile": "", "address": "", "pan": "AAAPA0000A"}
# An ETF the statement matcher knows (many newer ETF ISINs aren't in its list yet) and that has
# full price history: SBI ETF Nifty Bank.
SAMPLE_ETF = "INF200KA1580"
_CAMS = b"%PDF-sample-cams"
_NSDL = b"%PDF-sample-nsdl"


def _value(rng) -> float:
    return float(rng.integers(5, 40) * 10_000 + rng.integers(0, 100) * 100)


def sample_statements(seed: int = SAMPLE_SEED) -> dict[bytes, dict]:
    rng = np.random.default_rng(seed)
    funds = rng.choice(SAMPLE_POOL["fund"], 3, replace=False)
    etf = SAMPLE_ETF
    stocks = rng.choice(SAMPLE_POOL["stock"], 2, replace=False)
    cams = {
        "file_type": "CAMS",
        "cas_type": "DETAILED",
        "statement_period": {"from": "01-Apr-2026", "to": "30-Nov-2026"},
        "investor_info": _PERSON,
        "folios": [
            {
                "folio": "SAMPLE/1",
                "PAN": _PERSON["pan"],
                "schemes": [
                    {"scheme": "", "isin": str(i), "close": 100, "valuation": {"value": _value(rng)}}
                    for i in funds[:2]
                ],
            },
            {
                "folio": "SAMPLE/2",
                "PAN": _PERSON["pan"],
                "schemes": [
                    {"scheme": "", "isin": str(funds[2]), "close": 100, "valuation": {"value": _value(rng)}}
                ],
            },
        ],
    }
    nsdl = {
        "file_type": "NSDL",
        "cas_type": "SUMMARY",
        "statement_period": {"from": "01-Nov-2026", "to": "30-Nov-2026"},
        "investor_info": _PERSON,
        "accounts": [
            {
                "name": _PERSON["name"],
                "dp_id": "IN000000",
                "client_id": "00000000",
                "equities": [
                    {"isin": str(i), "name": "", "num_shares": 10, "value": _value(rng)} for i in stocks
                ],
                "mutual_funds": [{"isin": str(etf), "name": "", "balance": 100, "value": _value(rng)}],
            }
        ],
    }
    return {_CAMS: cams, _NSDL: nsdl}


def read_sample(seed: int = SAMPLE_SEED) -> dict:
    """The combined result of the two made-up statements, marked as a sample."""
    statements = sample_statements(seed)
    result = read_statements(
        [("Sample CAMS statement", _CAMS, ""), ("Sample NSDL statement", _NSDL, "")],
        reader=lambda data, password: statements[data],
    )
    result["sample"] = True
    return result
