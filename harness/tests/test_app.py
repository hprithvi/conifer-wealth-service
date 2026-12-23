"""The Streamlit app, driven like a user would, against in-memory fakes of Supabase."""

import html
import time
from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from conifer_harness import cas_flow, landing, services
from conifer_harness.prices import FramePrices
from conifer_harness.rates import RiskFreeRate
from conifer_harness.store import PortfolioStore
from conifer_harness.supa import Session
from tests.conftest import ISINS, synthetic_closes
from tests.fakes import FakeAuth, FakeDb, FakeInterest, FakeRest
from tests.test_cas_flow import CAMS

APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture
def env(monkeypatch, prices, master):
    db, auth = FakeDb(), FakeAuth()
    monkeypatch.setattr(services, "auth", lambda: auth)
    # Made-up prices for the landing page's short list too; the first five columns stay the same.
    every = list(dict.fromkeys([*ISINS, *(h.isin for h in landing.MIX_HOLDINGS)]))
    prices = FramePrices(synthetic_closes(every), list(prices.listings.values()), prices.aliases)
    interest = FakeInterest()
    monkeypatch.setattr(services, "interest", lambda: interest)
    monkeypatch.setattr(services, "store", lambda s: PortfolioStore(FakeRest(db, s.user_id)))
    monkeypatch.setattr(services, "prices", lambda: prices)
    monkeypatch.setattr(services, "idle_timeout_seconds", lambda: 3600)
    monkeypatch.setattr(services, "idle_warning_seconds", lambda: 300)
    monkeypatch.setattr(services, "risk_free", lambda: RiskFreeRate(0.06, "2026-12-21", "configured"))
    monkeypatch.setattr(cas_flow, "get_master", lambda: master)
    return db, auth


def app() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60)


def login_view() -> AppTest:
    at = app().run()
    return at.button(key="open_login").click().run()


def on_landing(at) -> bool:
    return any(b.key == "request_hero" for b in at.button)


def on_login(at) -> bool:
    return any(t.key == "login_email" for t in at.text_input)


def logged_in(email="test-adviser-1@example.com", page="Clients") -> AppTest:
    at = app()
    at.session_state["session"] = Session("at", "rt", time.time() + 3600, "uid-" + email, email)
    at.session_state["last_active"] = time.time()
    at.session_state["page"] = page
    return at.run()


def texts(at) -> str:
    return " ".join(
        str(e.value)
        for kind in ("markdown", "success", "error", "info", "warning", "caption", "title", "subheader")
        for e in getattr(at, kind)
    )


def test_only_the_landing_page_without_a_session(env):
    at = app().run()
    assert not at.exception
    assert on_landing(at) and not on_login(at)
    assert not at.sidebar.radio  # no pages until logged in
    page = texts(at)
    assert landing.HEADLINE in page and landing.LEDES["adviser"] in html.unescape(page)
    assert [h.value for h in at.header] == [
        landing.MIX_TITLE,
        landing.INSIGHTS_TITLE,
        landing.STEPS_TITLE,
        landing.PRIVACY_TITLE,
        landing.TEAM_TITLE,
        landing.REQUEST_HEADING,
    ]
    assert landing.TEAM_NAMES in page
    assert "1. Components" not in page  # the full sample opens on request
    assert "never stores a client's name, PAN" in page and landing.REQUEST_STORED in page
    assert "block bootstrap" in page and "RBI policy repo rate, 6.00%" in page


def test_the_link_picks_the_version_and_is_counted_once(env):
    at = app()
    at.query_params["for"] = "distributor"
    at.query_params["c"] = "mfd-jan"
    at.query_params["v"] = "b"
    at.run()
    assert landing.LEDES["distributor"] in html.unescape(texts(at))
    assert at.selectbox(key="request_role_page").value == "distributor"
    at.run()
    assert services.interest().events == [("page_view", "distributor", "mfd-jan", "b")]


@pytest.mark.parametrize("button", ["sample_hero", "sample_pdf"])
def test_the_full_sample_report_opens_on_request(env, button):
    at = app().run()
    at.button(key=button).click().run()
    assert not at.exception
    page = texts(at)
    assert "randomly generated for illustration" in page and "not recommendations" in page
    assert "1. Components" in page and "5. Comparison" in page  # a full comparison
    assert len(at.get("download_button")) == 2  # PDF, top and bottom
    assert [e[0] for e in services.interest().events] == ["page_view", "sample_report_viewed"]


def held(at) -> list[int]:
    return at.session_state["mix"]


def test_the_widget_removes_swaps_adds_and_starts_again(env):
    at = app().run()
    first = texts(at)
    assert held(at) == [0, 1, 2, 3, 4] and "5 holdings, 20% each" in first
    assert "<em>was " not in first and "Dashed:" not in first
    assert at.button(key="mix_reset").disabled

    at.button(key="mix_remove_4").click().run()  # no gold
    page = texts(at)
    assert held(at) == [0, 1, 2, 3] and "4 holdings, 25% each" in page
    assert page.count("<em>was ") == 6 and "Dashed: the same for the starting portfolio" in page

    at.selectbox(key="mix_0").set_value(7).run()  # another stock in the same place
    assert held(at) == [7, 1, 2, 3]
    at.selectbox(key="mix_add").set_value(0).run()  # and the first one back, at the end
    assert held(at) == [7, 1, 2, 3, 0]
    assert at.selectbox(key="mix_0").value == 0 and at.selectbox(key="mix_add").value is None

    at.button(key="mix_reset").click().run()
    assert not at.exception
    assert held(at) == [0, 1, 2, 3, 4] and texts(at) == first


def test_the_widget_keeps_between_1_and_8_holdings(env):
    at = app().run()
    for k in (5, 6, 7):
        at.selectbox(key="mix_add").set_value(k).run()
    assert len(held(at)) == 8 and at.selectbox(key="mix_add").disabled
    assert "8 holdings, 12.5% each" in texts(at)
    for k in held(at)[1:]:
        at.button(key=f"mix_remove_{k}").click().run()
    assert not at.exception
    assert held(at) == [0] and at.button(key="mix_remove_0").disabled
    assert "1 holding, 100%" in texts(at)


def test_the_widget_never_offers_what_is_already_held(env):
    at = app().run()
    assert len(at.selectbox(key="mix_add").options) == len(landing.MIX_HOLDINGS) - 5
    assert len(at.selectbox(key="mix_0").options) == len(landing.MIX_HOLDINGS) - 4


@pytest.mark.parametrize("where", ["dialog", "page"])
def test_request_access(env, where):
    at = app().run()
    if where == "dialog":
        at.button(key="request_hero").click().run()
    at.text_input(key=f"request_email_{where}").set_value("new@example.com")
    at.text_area(key=f"request_note_{where}").set_value("Hello")
    at.button(key=f"request_send_{where}").click().run()
    assert not at.exception
    interest = services.interest()
    assert interest.requests == [("new@example.com", "adviser", "Hello", "")]
    assert interest.events[-1][0] == "access_request_sent"
    assert ("access_request_clicked" in [e[0] for e in interest.events]) == (where == "dialog")
    assert landing.REQUEST_DONE in texts(at)


def test_the_page_works_when_tracking_is_down(env):
    services.interest().broken = True
    at = app().run()
    assert not at.exception and on_landing(at)
    at.text_input(key="request_email_page").set_value("new@example.com")
    at.button(key="request_send_page").click().run()
    assert "couldn't be saved" in texts(at) and "contact@coniferwealth.in" in texts(at)
    assert landing.REQUEST_DONE not in texts(at)


def test_the_page_works_without_prices(env, monkeypatch):
    def down():
        raise RuntimeError("no prices")

    monkeypatch.setattr(services, "prices", down)
    st.cache_resource.clear()  # an earlier test may have built the sample already
    st.cache_data.clear()
    at = app().run()
    assert not at.exception and on_landing(at)
    assert landing.MIX_TITLE not in [h.value for h in at.header]  # nothing half-drawn
    at.button(key="sample_hero").click().run()
    assert not at.exception and "couldn't be built right now" in texts(at)


def test_login_link_and_back(env):
    at = login_view()
    assert on_login(at) and not on_landing(at)
    at.button(key="back").click().run()
    assert on_landing(at)


def test_cas_guide_is_on_the_cas_page(env):
    PortfolioStore(FakeRest(env[0], "uid-test-adviser-1@example.com")).add_client("Client A")
    at = logged_in(page="Read a CAS")
    assert not at.exception
    assert "covers **mutual funds only**" in texts(at)
    assert len(at.get("image")) == 2  # the CAMS screenshots


def test_login_with_emailed_code(env):
    _, auth = env
    at = login_view()
    at.text_input(key="login_email").set_value("New.Adviser@example.com")
    at.button(key="send_code").click().run()
    assert auth.sent == ["new.adviser@example.com"]
    assert "Code sent" in texts(at)
    at.text_input(key="login_code").set_value("000000")
    at.button(key="verify_code").click().run()
    assert "wrong or has expired" in texts(at)
    at.text_input(key="login_code").set_value(FakeAuth.CODE)
    at.button(key="verify_code").click().run()
    assert "Logged in as new.adviser@example.com" in " ".join(m.value for m in at.sidebar.caption)
    assert at.title[0].value == "Clients"


def test_a_code_you_already_have_works_without_sending_another(env):
    _, auth = env
    auth.sent.append("test-adviser-1@example.com")  # e.g. a code from test_login_code.py
    at = login_view()
    at.text_input(key="login_email").set_value("test-adviser-1@example.com").run()
    at.text_input(key="login_code").set_value(FakeAuth.CODE)
    at.button(key="verify_code").click().run()
    assert at.title[0].value == "Clients"
    assert auth.sent == ["test-adviser-1@example.com"]  # nothing new was sent


def test_login_has_one_main_button_at_a_time(env):
    at = login_view()
    main = lambda: [b.key for b in at.button if b.proto.type == "primary"]  # noqa: E731
    assert main() == ["send_code"]
    at.text_input(key="login_email").set_value("a@example.com").run()  # the code box shows too
    assert main() == ["send_code"]
    at.button(key="send_code").click().run()
    assert main() == ["verify_code"]


def test_resend_is_blocked_for_a_minute(env):
    at = login_view()
    at.text_input(key="login_email").set_value("a@example.com")
    at.button(key="send_code").click().run()
    assert at.button(key="send_code").disabled


def test_idle_session_is_logged_out(env):
    _, auth = env
    at = app()
    at.session_state["session"] = Session("at", "rt", time.time() + 3600, "uid-x", "x@example.com")
    at.session_state["last_active"] = time.time() - 4000
    at.run()
    assert on_login(at)
    assert "inactivity" in texts(at)
    assert auth.signed_out == ["x@example.com"]


def test_log_out_button(env):
    _, auth = env
    at = logged_in()
    at.sidebar.button[0].click().run()
    assert on_login(at)
    assert auth.signed_out == ["test-adviser-1@example.com"]


def test_add_client_and_reject_a_pan(env):
    at = logged_in()
    at.text_input[0].set_value("Client A")
    at.button[0].click().run()
    assert "Added Client A" in texts(at)
    at.text_input[0].set_value("ABCDE1234F")
    at.button[0].click().run()
    assert "looks like a PAN" in texts(at)
    assert [e.label for e in at.expander] == ["Client A · 0 saved portfolio(s)"]


def test_cas_result_saved_as_clients_current_portfolio(env):
    db, _ = env
    store = PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com"))
    client = store.add_client("Client A")
    at = logged_in(page="Read a CAS")
    at.session_state["cas_result"] = cas_flow.read_statements(
        [("cams.pdf", b"%PDF-", "pw")], reader=lambda d, p: CAMS
    )
    at.run()
    assert [m.value for m in at.metric] == ["₹173,000", "₹2,000", "₹0", "₹175,000"]
    at.selectbox(key="un_s1-u1").set_value(None).run()
    today = date.today().isoformat()
    assert f"Client A \u2013 {today} \u2013 CAS" in texts(at)  # the name it will be saved as
    [b for b in at.button if b.label.startswith("Save as")][0].click().run()
    assert "Saved 2 holdings for Client A" in texts(at)
    [p] = store.portfolios(kind="current", client_id=client.id)
    assert p.label.startswith(f"Client A \u2013 {today} \u2013 CAS")
    assert store.holdings(p.id).keys() == {"INF879O01027", "INF200K01T51"}


def test_cas_can_be_analysed_before_saving(env):
    db, _ = env
    PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com")).add_client("Client A")
    at = logged_in(page="Read a CAS")
    at.session_state["cas_result"] = cas_flow.read_statements(
        [("cams.pdf", b"%PDF-", "pw")], reader=lambda d, p: CAMS
    )
    at.run()
    at.selectbox(key="un_s1-u1").set_value(None).run()
    at.button(key="cas_analyse").click().run()
    assert not at.exception
    heads = [s.value for s in at.subheader if s.value[:1].isdigit()]
    assert heads[:4] == [
        "1. Components",
        "2. Volatility",
        "3. Other risk and return measures",
        "4. Possible future returns",
    ]
    assert len(at.get("download_button")) == 2  # top and bottom
    assert db.rows["portfolios"] == [] and db.rows["runs"] == []  # nothing saved


def test_model_saved_when_weights_add_to_100(env):
    db, _ = env
    at = logged_in(page="Model portfolio")
    at.session_state["model_picks"] = {
        "INF879O01027": {"isin": "INF879O01027", "name": "PPFAS", "weight": 60.0},
        "INF179K01CN1": {"isin": "INF179K01CN1", "name": "Gold", "weight": 40.0},
    }
    at.run()
    assert "Total: 100.00%" in texts(at)
    at.text_input(key="model_label").set_value("Balanced")
    [b for b in at.button if b.label == "Save model portfolio"][0].click().run()
    label = f"{date.today().isoformat()} \u2013 Balanced"  # a shared model: date only, no client
    assert f"Model saved: {label}." in texts(at)
    store = PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com"))
    [m] = store.portfolios(kind="model")
    assert m.label == label
    assert m.client_id is None and store.holdings(m.id) == pytest.approx(
        {"INF879O01027": 0.6, "INF179K01CN1": 0.4}
    )


def _save_balanced(at):
    at.session_state["model_picks"] = {
        "INF879O01027": {"isin": "INF879O01027", "name": "PPFAS", "weight": 60.0},
        "INF179K01CN1": {"isin": "INF179K01CN1", "name": "Gold", "weight": 40.0},
    }
    at.run()
    at.text_input(key="model_label").set_value("Balanced")
    [b for b in at.button if b.label == "Save model portfolio"][0].click().run()


@pytest.mark.parametrize("choice", ["Replace it", "Save as a new copy", "Cancel"])
def test_same_name_asks_replace_or_copy(env, choice):
    db, _ = env
    at = logged_in(page="Model portfolio")
    _save_balanced(at)
    _save_balanced(at)  # same name again
    label = f"{date.today().isoformat()} \u2013 Balanced"
    assert "Replace it or save as a new copy?" in texts(at)
    store = PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com"))
    first = store.portfolios(kind="model")
    assert len(first) == 1  # nothing saved yet
    [b for b in at.button if b.label == choice][0].click().run()
    labels = sorted(p.label for p in store.portfolios(kind="model"))
    if choice == "Replace it":
        assert labels == [label] and store.portfolios(kind="model")[0].id != first[0].id
    elif choice == "Save as a new copy":
        assert labels == [label, f"{label} (2)"]
    else:
        assert labels == [label] and "Replace it or save as a new copy?" not in texts(at)


def test_model_refused_when_weights_dont_add_up(env):
    at = logged_in(page="Model portfolio")
    at.session_state["model_picks"] = {
        "INF879O01027": {"isin": "INF879O01027", "name": "PPFAS", "weight": 50.0}
    }
    at.run()
    at.text_input(key="model_label").set_value("Half")
    [b for b in at.button if b.label == "Save model portfolio"][0].click().run()
    assert "add up to 100%" in texts(at)


def test_search_adds_a_holding(env):
    at = logged_in(page="Model portfolio")
    at.text_input[0].set_value("gold").run()
    [b for b in at.button if b.key == "add_INF179K01CN1"][0].click().run()
    assert "INF179K01CN1" in at.session_state["model_picks"]


def _saved_pair(db, email="test-adviser-1@example.com"):
    store = PortfolioStore(FakeRest(db, "uid-" + email))
    c = store.add_client("Client A")
    store.save("CAS Nov", "current", {"INF879O01027": 0.6, "INE040A01034": 0.4}, c.id)
    store.save("Balanced", "model", {"INF879O01027": 0.4, "INF179K01CN1": 0.3, "INE009A01021": 0.3})
    return store


def test_compare_shows_the_report_and_downloads_pdf(env):
    db, _ = env
    _saved_pair(db)
    at = logged_in(page="Compare")
    [b for b in at.button if b.label == "Run comparison"][0].click().run()
    assert not at.exception
    heads = [s.value for s in at.subheader]
    assert heads[:5] == [
        "1. Components",
        "2. Volatility",
        "3. Other risk and return measures",
        "4. Possible future returns",
        "5. Comparison",
    ]
    assert heads[-1].endswith("What these measures mean")
    page = texts(at)
    assert "mark the figures where the model portfolio does better." in page
    assert 'href="#report-g-sharpe-ratio-past"' in page and 'id="report-g-sharpe-ratio-past"' in page
    assert 'id="report-g-chance-of-a-loss"' in page and "cw-mark-b" in page
    assert "RBI policy repo rate, 6.00%" in texts(at)
    downloads = at.get("download_button")
    assert [d.proto.label for d in downloads] == ["Download PDF report"] * 2
    assert len(db.rows["runs"]) == 1


def test_every_run_uses_the_users_fixed_seed_which_is_never_shown(env):
    db, _ = env
    _saved_pair(db)
    _saved_pair(db, "test-adviser-2@example.com")
    for email in ("test-adviser-1@example.com", "test-adviser-1@example.com", "test-adviser-2@example.com"):
        at = logged_in(email, page="Compare")
        [b for b in at.button if b.label == "Run comparison"][0].click().run()
        assert "seed" not in texts(at).lower().replace("fixed seed", "")
    seeds = [r["seed"] for r in db.rows["runs"]]
    assert seeds[0] == seeds[1] != seeds[2]
    assert db.seeds == {
        "uid-test-adviser-1@example.com": seeds[0],
        "uid-test-adviser-2@example.com": seeds[2],
    }


def test_analyse_a_single_saved_portfolio(env):
    db, _ = env
    _saved_pair(db)
    at = logged_in(page="Analyse")
    labels = [o for o in at.selectbox(key="an_pick").options]
    assert labels[0].startswith("Current")  # the client's own holdings first
    at.button(key="an_run").click().run()
    assert not at.exception
    heads = [s.value for s in at.subheader]
    assert "5. Comparison" not in heads and heads[3] == "4. Possible future returns"
    assert len(at.get("download_button")) == 2
    assert db.rows["runs"][0]["compared_with"] is None


def test_another_adviser_sees_none_of_it(env):
    db, _ = env
    a = PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com"))
    c = a.add_client("Client A")
    a.save("CAS", "current", {"INF879O01027": 1.0}, c.id)
    at = logged_in("test-adviser-2@example.com")
    assert "No clients yet." in texts(at)
    at = logged_in("test-adviser-2@example.com", page="Compare")
    assert "Add a client on the Clients page first." in texts(at)


# -- idle logout ----------------------------------------------------------------------------------
class Clock:
    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clock(env, monkeypatch):
    c = Clock()
    monkeypatch.setattr(services, "now", c)
    monkeypatch.setattr(services, "idle_timeout_seconds", lambda: 1800)
    monkeypatch.setattr(services, "idle_warning_seconds", lambda: 300)
    return c


def logged_in_at(clock, page="Clients") -> AppTest:
    at = app()
    at.session_state["session"] = Session("at", "rt", time.time() + 3600, "uid-a", "a@example.com")
    at.session_state["last_active"] = clock.t
    at.session_state["page"] = page
    return at.run()


def test_idle_phases():
    from conifer_harness.idle import phase

    t0 = 0.0
    assert phase(t0, t0 + 24 * 60, 1800, 300) == ("active", 360)
    assert phase(t0, t0 + 25 * 60, 1800, 300) == ("warn", 300)
    assert phase(t0, t0 + 29 * 60 + 59, 1800, 300) == ("warn", 1)
    assert phase(t0, t0 + 30 * 60, 1800, 300) == ("out", 0)


def idle_widget(clock_now: float) -> AppTest:
    """The warning as the timed fragment draws it, with the clock set by the test."""

    def script():
        import streamlit as st

        from conifer_harness import idle

        st.session_state["phase"] = idle.show(st.session_state, st.session_state["now"], 1800, 300)

    at = AppTest.from_function(script, default_timeout=30)
    at.session_state["last_active"] = 0.0
    at.session_state["now"] = clock_now
    return at


def test_no_warning_before_25_minutes():
    at = idle_widget(24 * 60).run()
    assert at.session_state["phase"] == "active"
    assert not at.warning and not at.button


def test_warning_at_25_minutes_with_countdown_and_stay_button():
    at = idle_widget(25 * 60).run()
    assert at.session_state["phase"] == "warn"
    assert "logged out in 5:00 due to inactivity" in at.warning[0].value
    assert "Unsaved CAS results will be cleared" in at.warning[0].value
    at.session_state["now"] = 27 * 60 + 30
    at.run()
    assert "logged out in 2:30" in at.warning[0].value


def test_timed_checks_do_not_extend_the_login():
    at = idle_widget(10 * 60).run()
    for minute in (15, 20, 25, 29):
        at.session_state["now"] = minute * 60
        at.run()
    assert at.session_state["last_active"] == 0.0
    at.session_state["now"] = 30 * 60
    assert at.run().session_state["phase"] == "out"


def test_stay_logged_in_resets_the_timer():
    at = idle_widget(26 * 60).run()
    at.button(key="idle_stay").click().run()
    assert at.session_state["last_active"] == 26 * 60
    assert at.session_state["phase"] == "active" and not at.warning


def test_logged_out_at_30_minutes(env, clock):
    _, auth = env
    at = logged_in_at(clock)
    assert not at.exception and not at.warning
    clock.t += 30 * 60
    at.run()
    assert on_login(at)
    assert "inactivity" in texts(at)
    assert auth.signed_out == ["a@example.com"]


def test_a_real_interaction_before_30_minutes_keeps_the_login(clock):
    at = logged_in_at(clock)
    clock.t += 29 * 60
    at.run()  # a full run is a click or edit
    clock.t += 29 * 60
    at.run()
    assert at.sidebar.radio and not on_login(at) and not on_landing(at)


def test_sample_statement_runs_the_same_confirm_and_save_steps(env, monkeypatch):
    from conifer.ingest.master import get_master

    monkeypatch.setattr(cas_flow, "get_master", get_master)  # the real instrument list
    db, _ = env
    store = PortfolioStore(FakeRest(db, "uid-test-adviser-1@example.com"))
    client = store.add_client("Client A")
    at = logged_in(page="Read a CAS")
    at.button(key="cas_sample").click().run()
    assert not at.exception
    assert "Sample statement: made-up holdings" in texts(at)
    today = date.today().isoformat()
    assert f"Client A \u2013 {today} \u2013 Sample CAS" in texts(at)
    [b for b in at.button if b.label.startswith("Save as")][0].click().run()
    assert "Saved 6 holdings for Client A" in texts(at)
    [p] = store.portfolios(kind="current", client_id=client.id)
    assert len(store.holdings(p.id)) == 6
