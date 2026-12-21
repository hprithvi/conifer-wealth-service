"""Against the real Conifer Supabase project: login, saving, and isolation between 5 advisers.

Runs only when asked:  CONIFER_LIVE=1 pytest harness/tests/live
Needs the .env values and the schema applied. Creates its own clients and portfolios and
deletes them at the end; the test users themselves are kept for manual testing.
"""

from __future__ import annotations

import os
import uuid

import httpx
import pytest

from conifer_harness.store import PortfolioStore
from conifer_harness.supa import AdminClient, AuthClient, AuthError, Rest, RestError
from conifer_harness.testusers import test_emails as make_emails

pytestmark = pytest.mark.skipif(os.environ.get("CONIFER_LIVE") != "1", reason="set CONIFER_LIVE=1 to run")
TABLES = ("clients", "portfolios", "holdings", "runs")
MODEL = {"INF879O01027": 0.5, "INF179K01CN1": 0.5}


@pytest.fixture(scope="module")
def cfg():
    from conifer_harness.settings import get_settings

    return get_settings()


@pytest.fixture(scope="module")
def advisers(cfg):
    admin = AdminClient(cfg.supabase_url, cfg.supabase_service_role_key.get_secret_value())
    auth = AuthClient(cfg.supabase_url, cfg.supabase_anon_key.get_secret_value())
    tag = uuid.uuid4().hex[:6]
    out = []
    for email in make_emails(5, cfg.test_user_domain):
        admin.ensure_user(email)
        session = auth.verify_code(email, admin.login_code(email))  # the normal login step
        assert session.email == email
        rest = Rest(cfg.supabase_url, cfg.supabase_anon_key.get_secret_value(), session)
        store = PortfolioStore(rest)
        client = store.add_client(f"Live {tag} {email.split('@')[0][-1]}")
        current = store.save("Live current", "current", {"INE040A01034": 0.7, "INF879O01027": 0.3}, client.id)
        model = store.save("Live model", "model", MODEL)
        sim = {
            "horizon_months": 12,
            "simulations": 1000,
            "block_days": 20,
            "seed": 1,
            "history_start": "2024-01-01",
            "history_end": "2026-12-18",
        }
        run = store.record_run(model, current, sim, "2026-12-18", "test")
        out.append(
            {
                "email": email,
                "session": session,
                "rest": rest,
                "store": store,
                "ids": {"clients": client.id, "current": current, "model": model, "runs": run},
            }
        )
    yield out
    for a in out:
        a["store"].delete_portfolio(a["ids"]["model"])
        a["store"].delete_client(a["ids"]["clients"])  # cascades to the current portfolio and runs


def test_each_adviser_sees_only_their_own_rows(advisers):
    for a in advisers:
        mine = a["ids"]
        clients = a["rest"].select("clients")
        portfolios = a["rest"].select("portfolios")
        assert mine["clients"] in {c["id"] for c in clients}
        assert {p["owner_id"] for p in portfolios} == {a["session"].user_id}
        for t in TABLES:
            rows = a["rest"].select(t)
            others = [r for r in rows if r.get("owner_id") not in (None, a["session"].user_id)]
            assert others == [], f"{a['email']} sees another adviser's {t}"
        holding_pids = {h["portfolio_id"] for h in a["rest"].select("holdings")}
        assert holding_pids <= {p["id"] for p in portfolios}


def test_no_adviser_can_read_change_or_delete_anothers_rows(advisers):
    for a in advisers:
        for b in advisers:
            if a is b:
                continue
            ids = b["ids"]
            assert a["rest"].select("clients", {"id": f"eq.{ids['clients']}"}) == []
            assert a["rest"].select("portfolios", {"id": f"eq.{ids['current']}"}) == []
            assert a["rest"].select("holdings", {"portfolio_id": f"eq.{ids['current']}"}) == []
            assert a["rest"].select("runs", {"id": f"eq.{ids['runs']}"}) == []
            assert a["rest"].update("clients", {"id": f"eq.{ids['clients']}"}, {"nickname": "hijacked"}) == []
            assert a["rest"].delete("portfolios", {"id": f"eq.{ids['model']}"}) == []
    for b in advisers:  # still intact for their owners
        assert b["store"].holdings(b["ids"]["current"])
        assert [c.id for c in b["store"].clients()].count(b["ids"]["clients"]) == 1


def test_cannot_file_under_anothers_client_or_portfolio(advisers):
    a, b = advisers[0], advisers[1]
    with pytest.raises(RestError) as e:
        a["rest"].insert("portfolios", {"label": "x", "kind": "current", "client_id": b["ids"]["clients"]})
    assert e.value.status in (401, 403)
    with pytest.raises(RestError) as e:
        a["rest"].insert(
            "holdings", {"portfolio_id": b["ids"]["model"], "isin": "INF879O01027", "weight": "0.1"}
        )
    assert e.value.status in (401, 403)
    with pytest.raises(RestError) as e:  # owner_id can't be set to someone else
        a["rest"].insert("clients", {"nickname": "spoof", "owner_id": b["session"].user_id})
    assert e.value.status in (401, 403)


def test_database_rejects_a_pan_as_nickname(advisers):
    with pytest.raises(RestError) as e:
        advisers[0]["rest"].insert("clients", {"nickname": "abcde1234f"})
    assert e.value.status == 400


def test_anonymous_requests_see_nothing(cfg, advisers):
    key = cfg.supabase_anon_key.get_secret_value()
    headers = {"apikey": key} | ({"Authorization": f"Bearer {key}"} if key.startswith("eyJ") else {})
    for t in TABLES:
        r = httpx.get(f"{cfg.supabase_url.rstrip('/')}/rest/v1/{t}", params={"select": "*"}, headers=headers)
        assert r.status_code in (401, 403) or r.json() == [], t


def test_saved_weights_round_trip_exactly(advisers):
    a = advisers[0]
    got = a["store"].holdings(a["ids"]["model"])
    assert got == pytest.approx(MODEL, abs=1e-8) and sum(got.values()) == pytest.approx(1, abs=1e-8)


def test_wrong_code_fails_and_sign_out_ends_the_session(cfg):
    admin = AdminClient(cfg.supabase_url, cfg.supabase_service_role_key.get_secret_value())
    auth = AuthClient(cfg.supabase_url, cfg.supabase_anon_key.get_secret_value())
    email = make_emails(5, cfg.test_user_domain)[-1]
    with pytest.raises(AuthError):
        auth.verify_code(email, "000000")
    session = auth.verify_code(email, admin.login_code(email))
    auth.sign_out(session)
    with pytest.raises(AuthError):
        auth.refresh(session)


def test_each_adviser_has_one_fixed_hidden_seed(cfg, advisers):
    seeds = [a["store"].simulation_seed() for a in advisers]
    assert seeds == [a["store"].simulation_seed() for a in advisers]  # fixed: same on every call
    assert len(set(seeds)) == len(seeds)  # one per login account
    for a in advisers:
        with pytest.raises(RestError):  # nobody can read or change the table directly
            a["rest"].select("user_settings")
        with pytest.raises(RestError):
            a["rest"].update(
                "user_settings", {"user_id": f"eq.{a['session'].user_id}"}, {"simulation_seed": 1}
            )
    anon = httpx.post(
        f"{cfg.supabase_url}/rest/v1/rpc/my_simulation_seed",
        headers={"apikey": cfg.supabase_anon_key.get_secret_value()},
        json={},
        timeout=20,
    )
    assert anon.status_code in (401, 403, 404)
