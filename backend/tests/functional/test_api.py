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
TOKEN = jwt.encode({"sub": "user-1", "aud": "authenticated", "iss": ISSUER, "exp": int(time.time()) + 3600},
                   KEY, algorithm="ES256")

client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
anonymous = TestClient(app)
pytestmark = pytest.mark.functional


def test_protected_routes_need_a_token(prices, weights):
    assert anonymous.post("/v1/analyze", json=_payload(prices, weights)).status_code == 401
    assert anonymous.post("/v1/compare", json={}).status_code == 401


def test_bad_token_rejected(prices, weights):
    r = anonymous.post("/v1/analyze", json=_payload(prices, weights),
                       headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def _payload(prices, weights, **extra):
    return {
        "weights": weights,
        "prices": {k: {d.strftime("%Y-%m-%d"): float(v) for d, v in prices[k].items()}
                   for k in prices.columns},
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
    assert set(body["diversification"]) >= {"concentration", "volatility", "correlation"}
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
    body = {"model": {"annual_volatility": 0.25, "p10_return": -0.2, "max_drawdown": 0.4,
                      "diversification": 40},
            "current": {"annual_volatility": 0.18, "p10_return": -0.1, "max_drawdown": 0.3,
                        "diversification": 60}}
    r = client.post("/v1/compare", json=body)
    assert r.status_code == 200 and r.json()["verdict"] == "more risky"
