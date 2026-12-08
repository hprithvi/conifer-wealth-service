import json
from pathlib import Path

import httpx
import pytest

from conifer.data.mfapi import fetch_nav_history, parse_nav_payload
from conifer.data.nse import parse_bhav_csv
from conifer.ingest.cas import CasError, CasParseError, parse_cas

FIXTURES = Path(__file__).parents[1] / "fixtures"
PDF = b"%PDF-1.4 fake"

FAKE_CAS = {
    "investor_info": {"name": "Test Person", "email": "t@example.com", "mobile": "9999999999",
                      "address": "Somewhere"},
    "folios": [{"PAN": "ABCDE1234F", "schemes": [
        {"scheme": "SBI Small Cap Fund - Direct Growth", "isin": "INF200K01RJ1", "close": 120.5,
         "valuation": {"value": 25000.0}},
        {"scheme": "Closed Fund", "isin": "INF000000000", "close": 0, "valuation": {"value": 0}},
        {"scheme": "Mystery Fund", "isin": None, "close": 10, "valuation": {"value": 1000}},
    ]}],
    "accounts": [{"equities": [{"name": "RELIANCE", "isin": "INE002A01018", "num_shares": 5,
                                "value": 7000}]}],
}


def test_cas_keeps_holdings_and_drops_personal_data():
    parsed = parse_cas(PDF, "pw", reader=lambda d, p: FAKE_CAS)
    assert [h.isin for h in parsed.holdings] == ["INF200K01RJ1", None, "INE002A01018"]
    blob = json.dumps([h.__dict__ for h in parsed.holdings])
    for secret in ("ABCDE1234F", "Test Person", "t@example.com", "9999999999", "Somewhere"):
        assert secret not in blob


def test_cas_zero_unit_schemes_are_skipped():
    parsed = parse_cas(PDF, "pw", reader=lambda d, p: FAKE_CAS)
    assert all(h.units > 0 for h in parsed.holdings)


def test_cas_lines_without_isin_go_to_unmatched():
    parsed = parse_cas(PDF, "pw", reader=lambda d, p: FAKE_CAS)
    assert parsed.unmatched == ["Mystery Fund"]


def test_cas_wrong_password():
    def reader(d, p):
        raise ValueError("Incorrect password")
    with pytest.raises(CasParseError) as e:
        parse_cas(PDF, "bad", reader=reader)
    assert e.value.kind is CasError.WRONG_PASSWORD


def test_cas_not_a_pdf():
    with pytest.raises(CasParseError) as e:
        parse_cas(b"hello", "pw", reader=lambda d, p: FAKE_CAS)
    assert e.value.kind is CasError.UNREADABLE


def test_cas_unsupported_statement():
    def reader(d, p):
        raise RuntimeError("Unsupported CAS format")
    with pytest.raises(CasParseError) as e:
        parse_cas(PDF, "pw", reader=reader)
    assert e.value.kind is CasError.UNSUPPORTED


def test_cas_empty_statement():
    with pytest.raises(CasParseError) as e:
        parse_cas(PDF, "pw", reader=lambda d, p: {"folios": [], "accounts": []})
    assert e.value.kind is CasError.EMPTY


def test_bhav_copy_strips_padded_columns_and_values():
    df = parse_bhav_csv((FIXTURES / "sec_bhavdata_sample.csv").read_text())
    assert list(df.columns)[:3] == ["symbol", "series", "date"]
    assert set(df["series"]) <= {"EQ", "BE"}
    assert "20MICRONS" in set(df["symbol"])
    assert "AAATECH" in set(df["symbol"])  # BE series kept
    row = df[df["symbol"] == "20MICRONS"].iloc[0]
    assert row["close_price"] == pytest.approx(201.01)
    assert str(row["date"].date()) == "2026-01-08"


def test_bhav_copy_drops_government_securities():
    df = parse_bhav_csv((FIXTURES / "sec_bhavdata_sample.csv").read_text())
    assert not df["symbol"].str.contains("GS20").any()


def test_bhav_copy_missing_columns_raises():
    with pytest.raises(ValueError, match="missing columns"):
        parse_bhav_csv("SYMBOL,SERIES\nX,EQ\n")


def test_mfapi_payload_parsed_and_sorted():
    payload = {"data": [{"date": "03-01-2024", "nav": "12.5"}, {"date": "02-01-2024", "nav": "12.0"},
                        {"date": "bad", "nav": "1"}, {"date": "04-01-2024", "nav": "n/a"}]}
    s = parse_nav_payload(payload)
    assert list(s.to_numpy()) == [12.0, 12.5]
    assert s.index.is_monotonic_increasing


def test_mfapi_fetch_uses_injected_client():
    def handler(request):
        assert request.url.path == "/mf/120503"
        return httpx.Response(200, json={"data": [{"date": "02-01-2024", "nav": "10"}]})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert fetch_nav_history("120503", client=client).iloc[0] == 10.0


def test_mfapi_rejects_non_numeric_codes():
    with pytest.raises(ValueError):
        fetch_nav_history("120503; drop")
