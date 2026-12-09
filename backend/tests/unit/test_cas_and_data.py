from pathlib import Path

import httpx
import pytest

from conifer.data.mfapi import fetch_nav_history, parse_nav_payload
from conifer.data.nse import parse_bhav_csv

FIXTURES = Path(__file__).parents[1] / "fixtures"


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
