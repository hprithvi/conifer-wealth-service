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
    assert skipped == {"bond": 11000.0, "nps": 25000.0}  # bond includes the NCD held as a share
    assert any("summary" in w.lower() for w in r["warnings"])
    assert cas_flow.summarise(r).total == 17500 + 9000 + 6500 + 10000 + 25000 + 1000


def test_known_debenture_in_demat_is_left_out_not_unmatched():
    r = read(NSDL)
    assert r["unmatched"] == []
    assert {s["kind"]: s["value"] for s in r["skipped"]} == {"bond": 11000.0, "nps": 25000.0}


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


NSDL_WITH_FOLIOS = {
    **NSDL,
    "accounts": NSDL["accounts"]
    + [
        {
            "name": "Mutual Fund Folios",
            "type": "Mutual Fund Folios",
            "owners": [{"name": "Test Person", "PAN": "ABCDE1234F"}],
            "equities": [],
            "mutual_funds": [  # the same CAMS folio units, valued a few days earlier
                {"isin": "INF879O01027", "name": "PARAG PARIKH FLEXI CAP", "balance": 1600, "value": 125000.0}
            ],
        }
    ],
}


def test_whole_portfolio_from_cams_and_nsdl_counts_folios_once():
    statements = {"cams.pdf": CAMS, "nsdl.pdf": NSDL_WITH_FOLIOS}
    passwords_seen = []

    def reader(data, pw):
        passwords_seen.append(pw)
        return statements[pw]  # each file is read with its own password

    r = cas_flow.read_statements([(n, PDF, n) for n in statements], reader=reader)
    assert passwords_seen == ["cams.pdf", "nsdl.pdf"]
    by_isin = {h["isin"]: h for h in r["holdings"]}
    assert by_isin["INF879O01027"]["value"] == 128000.0  # CAMS's 120,000 + 8,000, not NSDL's copy
    assert "counted once" in by_isin["INF879O01027"]["note"]
    assert by_isin["INE040A01034"]["sources"] == "NSDL"
    assert [s["source"] for s in r["statements"]] == ["CAMS/KFintech", "NSDL"]
    values = cas_flow.values_by_isin(r, {h["id"] for h in r["holdings"]}, {})
    assert sum(values.values()) == pytest.approx(128000 + 45000 + 17500 + 9000 + 6500)
    assert "ABCDE1234F" not in json.dumps(r) and "IN300000" not in json.dumps(r)


def test_two_cams_statements_are_refused_with_a_reason():
    with pytest.raises(ValueError, match="count the same funds twice"):
        cas_flow.read_statements([("a.pdf", PDF, "x"), ("b.pdf", PDF, "y")], reader=lambda d, p: CAMS)


def test_a_bad_password_names_the_file():
    def reader(data, pw):
        if pw == "wrong":
            raise Exception("Incorrect password")
        return CAMS

    with pytest.raises(ValueError, match=r"^nsdl.pdf: Wrong password"):
        cas_flow.read_statements([("cams.pdf", PDF, "ok"), ("nsdl.pdf", PDF, "wrong")], reader=reader)


NEW_ETFS = {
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
                {
                    "isin": "INF204KB14I2",
                    "name": "NIPPON INDIA ETF NIFTY BEES",
                    "num_shares": 50,
                    "value": 14000.0,
                },
                {"isin": "INE040A01034", "name": "HDFC BANK LIMITED", "num_shares": 10, "value": 17500.0},
                # from a tester's NSDL statement: Nippon India ETF Gold BeES, listed with the equities
                {
                    "isin": "INF204KB17I5",
                    "name": "NIPPON INDIA ETF GOLD BEES",
                    "num_shares": 200,
                    "value": 21000.0,
                },
            ],
            "mutual_funds": [
                {"isin": "INF179KC1981", "name": "HDFC GOLD ETF", "balance": 100, "value": 6500.0}
            ],
        }
    ],
}


def _prices_listing(monkeypatch, fail=False):
    from conifer_harness import services
    from conifer_harness.prices import FramePrices, Listing

    listings = [
        Listing("INF204KB14I2", "etf", "NIFTYBEES", "NIPINDETFNIFTYBEES", "Other Scheme - Other  ETFs"),
        Listing("INF179KC1981", "etf", "HDFCGOLD", "HDFCGoldETF", "Other Scheme - Gold ETF"),
        Listing("INF204KB17I5", "etf", "GOLDBEES", "Nippon India ETF Gold BeES", "Other Scheme - Gold ETF"),
    ]
    source = FramePrices(__import__("pandas").DataFrame(), listings)
    if fail:

        def broken(isins):
            raise ConnectionError("database away")

        source.names = broken
    monkeypatch.setattr(services, "prices", lambda: source)


def test_newer_etfs_missing_from_the_isin_list_match_through_the_prices_database(monkeypatch):
    _prices_listing(monkeypatch)
    r = read(NEW_ETFS)
    by_isin = {h["isin"]: h for h in r["holdings"]}
    assert not r["unmatched"]
    assert by_isin["INF204KB14I2"]["kind"] == "etf" and by_isin["INF204KB14I2"]["value"] == 14000.0
    assert by_isin["INF179KC1981"]["kind"] == "etf" and by_isin["INF179KC1981"]["group"] == "Gold ETF"
    assert by_isin["INF204KB17I5"]["kind"] == "etf" and by_isin["INF204KB17I5"]["value"] == 21000.0
    assert by_isin["INE040A01034"]["kind"] == "stock"


def test_without_the_prices_database_unknown_etfs_still_need_a_match(monkeypatch):
    _prices_listing(monkeypatch, fail=True)
    r = read(NEW_ETFS)
    assert sorted(u["raw"] for u in r["unmatched"]) == [
        "HDFC GOLD ETF",
        "NIPPON INDIA ETF GOLD BEES",
        "NIPPON INDIA ETF NIFTY BEES",
    ]
    assert [h["isin"] for h in r["holdings"]] == ["INE040A01034"]
