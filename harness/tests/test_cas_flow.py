"""CAS reading for the two statement types we test with: CAMS (funds) and NSDL (demat).
The statements are made up and shaped like casparser's output; no real statement is used."""

import json

import pytest

from conifer_harness import cas_flow

PDF = b"%PDF-1.7 made-up bytes"
PII = {
    "name": "Test Person",
    "email": "someone@example.com",
    "mobile": "9999999999",
    "address": "1 Test Road",
    "pan": "ABCDE1234F",
}

CAMS = {
    "file_type": "CAMS",
    "cas_type": "DETAILED",
    "statement_period": {"from": "01-Jan-2026", "to": "30-Nov-2026"},
    "investor_info": PII,
    "folios": [
        {
            "folio": "1234567/89",
            "PAN": "ABCDE1234F",
            "schemes": [
                {
                    "scheme": "Parag Parikh Flexi Cap Fund - Direct Plan Growth",
                    "isin": "INF879O01027",
                    "close": 1500.5,
                    "valuation": {"date": "2026-11-30", "value": 120000.0, "nav": 80.0},
                    "transactions": [{"date": "2026-01-05", "amount": 5000}],
                },
                {
                    "scheme": "SBI Small Cap Fund - Direct Plan - Growth",
                    "isin": "INF200K01T51",
                    "close": 300,
                    "valuation": {"value": 45000.0},
                },
                {
                    "scheme": "Old fund, fully redeemed",
                    "isin": "INF200K01T28",
                    "close": 0,
                    "valuation": {"value": 0},
                },
            ],
        },
        {
            "folio": "999",
            "schemes": [  # same fund in a second folio: values add up
                {
                    "scheme": "Parag Parikh Flexi Cap Fund - Direct Plan Growth",
                    "isin": "INF879O01027",
                    "close": 100,
                    "valuation": {"value": 8000.0},
                },
                {"scheme": "SBI Small Cap Fund", "isin": None, "close": 10, "valuation": {"value": 2000.0}},
            ],
        },
    ],
}

NSDL = {
    "file_type": "NSDL",
    "cas_type": "SUMMARY",
    "statement_period": {"from": "01-Nov-2026", "to": "30-Nov-2026"},
    "investor_info": PII,
    "accounts": [
        {
            "name": "Test Person",
            "dp_id": "IN300000",
            "client_id": "12345678",
            "equities": [
                {"isin": "INE040A01034", "name": "HDFC BANK LIMITED", "num_shares": 10, "value": 17500.0},
                {"isin": "INE009A01021", "name": "INFOSYS LIMITED", "num_shares": 5, "value": 9000.0},
                {"isin": "INE001A07SC1", "name": "SOME BANK NCD 2030", "num_shares": 1, "value": 1000.0},
            ],
            "mutual_funds": [
                {"isin": "INF179K01CN1", "name": "HDFC GOLD ETF", "balance": 100, "value": 6500.0}
            ],
            "bonds": [{"isin": "IN0020200000", "name": "GOI BOND", "value": 10000.0}],
        }
    ],
    "nps": {"value": 25000.0},
}


@pytest.fixture(autouse=True)
def _master(master, monkeypatch):
    monkeypatch.setattr(cas_flow, "get_master", lambda: master)


def read(statement):
    return cas_flow.read_statement(PDF, "secret", reader=lambda data, pw: statement)


def test_cams_holdings_values_and_matching():
    r = read(CAMS)
    assert r["source"] == "CAMS" and r["statementDate"] == "30-Nov-2026"
    by_isin = {h["isin"]: h for h in r["holdings"]}
    assert by_isin["INF879O01027"]["value"] == 128000.0  # two folios added
    assert by_isin["INF879O01027"]["variant"] == "Direct · Growth"
    assert by_isin["INF200K01T51"]["value"] == 45000.0
    assert "INF200K01T28" not in by_isin  # zero balance is ignored
    # a line with no ISIN and no plan in its name must be confirmed by the user
    assert [u["reason"] for u in r["unmatched"]] == ["plan_or_option_missing"]
    assert {c["isin"] for c in r["unmatched"][0]["candidates"]} >= {"INF200K01T28", "INF200K01T51"}
    s = cas_flow.summarise(r)
    assert (s.matched_value, s.unmatched_value, s.total) == (173000.0, 2000.0, 175000.0)


def test_nsdl_stocks_etfs_and_left_out_lines():
    r = read(NSDL)
    assert {h["isin"]: h["kind"] for h in r["holdings"]} == {
        "INE040A01034": "stock",
        "INE009A01021": "stock",
        "INF179K01CN1": "etf",
    }
    skipped = {s["kind"]: s["value"] for s in r["skipped"]}
    assert skipped["bond"] == 10000.0 and skipped["nps"] == 25000.0
    assert any("summary" in w.lower() for w in r["warnings"])
    assert cas_flow.summarise(r).total == 17500 + 9000 + 6500 + 10000 + 25000 + 1000


@pytest.mark.xfail(
    strict=True,
    reason="Finding: a debenture held in demat (known ISIN, outside the "
    "analysis) is shown as 'needs a match' with no suggestions instead of being left out",
)
def test_known_debenture_in_demat_is_left_out_not_unmatched():
    r = read(NSDL)
    assert r["unmatched"] == []
    assert {s["kind"]: s["value"] for s in r["skipped"]}.get("other") == 1000.0


@pytest.mark.parametrize("statement", [CAMS, NSDL])
def test_no_personal_details_survive(statement):
    blob = json.dumps(read(statement)).lower()
    for value in (
        "test person",
        "someone@example.com",
        "9999999999",
        "1 test road",
        "abcde1234f",
        "1234567/89",
        "in300000",
        "12345678",
    ):
        assert value not in blob


def test_kept_holdings_and_hand_matched_lines_become_values():
    r = read(CAMS)
    keep = {h["id"] for h in r["holdings"] if h["isin"] == "INF879O01027"}
    values = cas_flow.values_by_isin(r, keep, {r["unmatched"][0]["id"]: "INF200K01T51"})
    assert values == {"INF879O01027": 128000.0, "INF200K01T51": 2000.0}
    assert cas_flow.values_by_isin(r, set(), {}) == {}


def test_wrong_password_message():
    def reader(data, pw):
        raise RuntimeError("Incorrect password")

    with pytest.raises(ValueError, match="Wrong password"):
        cas_flow.read_statement(PDF, "nope", reader=reader)


def test_not_a_pdf():
    with pytest.raises(ValueError, match="couldn't be read"):
        cas_flow.read_statement(b"hello", "", reader=lambda d, p: CAMS)


def test_empty_statement():
    with pytest.raises(ValueError, match="No holdings"):
        read({"file_type": "CAMS", "folios": []})
