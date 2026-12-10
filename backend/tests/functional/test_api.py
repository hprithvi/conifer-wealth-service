import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from conifer.api.auth import TokenVerifier, get_verifier
from conifer.api.main import app

ISSUER = "https://example.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())
app.dependency_overrides[get_verifier] = lambda: TokenVerifier(ISSUER, lambda _t: KEY.public_key())
TOKEN = jwt.encode(
    {"sub": "user-1", "aud": "authenticated", "iss": ISSUER, "exp": int(time.time()) + 3600},
    KEY,
    algorithm="ES256",
)

client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
anonymous = TestClient(app)
pytestmark = pytest.mark.functional


def test_protected_routes_need_a_token(prices, weights):
    assert anonymous.post("/v1/analyze", json=_payload(prices, weights)).status_code == 401
    assert anonymous.post("/v1/compare", json={}).status_code == 401


def test_bad_token_rejected(prices, weights):
    r = anonymous.post(
        "/v1/analyze", json=_payload(prices, weights), headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert r.status_code == 401


def _payload(prices, weights, **extra):
    return {
        "weights": weights,
        "prices": {
            k: {d.strftime("%Y-%m-%d"): float(v) for d, v in prices[k].items()} for k in prices.columns
        },
        "simulations": 1_000,
        **extra,
    }


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_analyze_end_to_end(prices, weights):
    r = client.post("/v1/analyze", json=_payload(prices, weights, horizon_months=12, seed=7))
    assert r.status_code == 200
    body = r.json()
    sim = body["simulation"]
    assert sim["seed"] == 7
    assert sim["p10"] < sim["p50"] < sim["p90"]
    assert set(body["diversification"]) >= {"spread", "independence", "offset"}
    assert all(q["usable"] for q in body["quality"].values())


def test_analyze_is_reproducible_with_returned_seed(prices, weights):
    first = client.post("/v1/analyze", json=_payload(prices, weights)).json()
    seed = first["simulation"]["seed"]
    again = client.post("/v1/analyze", json=_payload(prices, weights, seed=seed)).json()
    assert again["simulation"] == first["simulation"]


def test_analyze_rejects_weights_not_summing_to_one(prices):
    r = client.post("/v1/analyze", json=_payload(prices, {"FUND_A": 0.5, "FUND_B": 0.4}))
    assert r.status_code == 422


def test_analyze_rejects_missing_prices(prices):
    body = _payload(prices[["FUND_A"]], {"FUND_A": 0.5, "FUND_X": 0.5})
    assert client.post("/v1/analyze", json=body).status_code == 422


def test_analyze_blocks_bad_data(prices, weights):
    bad = prices.copy()
    bad.iloc[10, 0] = -5.0
    r = client.post("/v1/analyze", json=_payload(bad, weights))
    assert r.status_code == 422
    assert "FUND_A" in r.json()["detail"]["assets"]


def test_compare_endpoint():
    body = {
        "model": {"annual_volatility": 0.25, "p10_return": -0.2, "max_drawdown": 0.4, "diversification": 40},
        "current": {
            "annual_volatility": 0.18,
            "p10_return": -0.1,
            "max_drawdown": 0.3,
            "diversification": 60,
        },
    }
    r = client.post("/v1/compare", json=body)
    assert r.status_code == 200 and r.json()["verdict"] == "more risky"


# --- CAS upload ---------------------------------------------------------------------------

from decimal import Decimal  # noqa: E402

from casparser.exceptions import IncorrectPasswordError  # noqa: E402
from casparser.types import (  # noqa: E402
    CASData,
    Folio,
    InvestorInfo,
    Scheme,
    SchemeValuation,
    StatementPeriod,
)

from conifer.api.main import get_cas_master, get_cas_reader  # noqa: E402


def _statement():
    s = Scheme(
        scheme="Parag Parikh Flexi Cap Fund - Direct Plan Growth",
        rta_code="X",
        rta="CAMS",
        isin="INF879O01027",
        open=Decimal(0),
        close=Decimal(10),
        close_calculated=Decimal(10),
        transactions=[],
        valuation=SchemeValuation(date="30-Nov-2026", nav=Decimal(80), value=Decimal(800)),
    )
    return CASData(
        statement_period=StatementPeriod(**{"from": "01-Jan-1990", "to": "30-Nov-2026"}),
        folios=[Folio(folio="1/2", amc="PPFAS", PAN="ABCDE1234F", schemes=[s])],
        investor_info=InvestorInfo(name="Asha", email="a@b.co", address="x", mobile="1"),
        cas_type="DETAILED",
        file_type="CAMS",
    )


@pytest.fixture
def cas_app(master):
    seen = {}

    def reader(data, password):
        seen["password"] = password
        if password == "wrong":
            raise IncorrectPasswordError("Incorrect PDF password!")
        return _statement()

    app.dependency_overrides[get_cas_master] = lambda: master
    app.dependency_overrides[get_cas_reader] = lambda: reader
    yield seen
    app.dependency_overrides.pop(get_cas_master)
    app.dependency_overrides.pop(get_cas_reader)


def _upload(c, password="pw", body=b"%PDF-1.7 x"):
    return c.post(
        "/v1/cas", files={"file": ("cas.pdf", body, "application/pdf")}, data={"password": password}
    )


def test_cas_upload_returns_holdings_only(cas_app):
    r = _upload(client)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["holdings"][0]["isin"] == "INF879O01027"
    assert body["holdings"][0]["variant"] == "Direct · Growth"
    assert "ABCDE1234F" not in r.text and "Asha" not in r.text
    assert cas_app["password"] == "pw"


def test_cas_upload_needs_login(cas_app):
    assert _upload(anonymous).status_code == 401


@pytest.mark.parametrize(
    ("kwargs", "kind"),
    [
        ({"password": "wrong"}, "WRONG_PASSWORD"),
        ({"body": b"not a pdf"}, "UNREADABLE"),
    ],
)
def test_cas_upload_errors_say_what_went_wrong(cas_app, kwargs, kind):
    r = _upload(client, **kwargs)
    assert r.status_code == 422 and r.json()["detail"] == {"error": kind}


def test_cors_allows_the_site_but_not_strangers():
    ok = anonymous.options(
        "/v1/cas", headers={"Origin": "https://coniferwealth.in", "Access-Control-Request-Method": "POST"}
    )
    bad = anonymous.options(
        "/v1/cas", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert ok.headers.get("access-control-allow-origin") == "https://coniferwealth.in"
    assert "access-control-allow-origin" not in bad.headers


# --- data freshness -----------------------------------------------------------------------

def test_freshness_endpoint_reports_each_source():
    from datetime import date

    from conifer.api.main import get_market_store
    from conifer.pipeline.sources import PriceRow
    from conifer.pipeline.store import Store

    store = Store.sqlite()
    d = date(2026, 12, 1)
    store.load_day("nse_index", d, [PriceRow("NIFTY 50", d, 26000.0)], runs=1)
    app.dependency_overrides[get_market_store] = lambda: store
    try:
        r = client.get("/v1/data/freshness")
        assert anonymous.get("/v1/data/freshness").status_code == 401
    finally:
        app.dependency_overrides.pop(get_market_store)
    by = {s["source"]: s for s in r.json()["sources"]}
    assert by["nse_index"]["prices_up_to"] == "2026-12-01"
    assert by["amfi_nav"]["prices_up_to"] is None and by["amfi_nav"]["stale"] is True
