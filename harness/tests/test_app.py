"""The Streamlit app, driven like a user would, against in-memory fakes of Supabase."""

import html
import time
from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from conifer_harness import cas_flow, landing, landing_sample, services, theme
from conifer_harness.adviser.clients import saved_ago, saved_on
from conifer_harness.logins import Login, Logins
from conifer_harness.prices import FramePrices
from conifer_harness.rates import RiskFreeRate
from conifer_harness.store import Portfolio, PortfolioStore
from conifer_harness.supa import Session
from tests.conftest import ISINS, synthetic_closes
from tests.fakes import FakeAuth, FakeDb, FakeInterest, FakeRest
from tests.test_cas_flow import CAMS

APP = str(Path(__file__).parents[1] / "app.py")


@pytest.fixture
def env(monkeypatch, prices, master):
    db, auth = FakeDb(), FakeAuth()
    monkeypatch.setattr(services, "auth", lambda: auth)
    kept = Logins()
    monkeypatch.setattr(services, "logins", lambda: kept)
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
    monkeypatch.setattr(services, "configured_rate", lambda: 0.06)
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


def logged_in(email="test-adviser-1@example.com", route=None, **state) -> AppTest:
    at = app()
    at.session_state["login_id"] = services.logins().start(
        Session("at", "rt", time.time() + 3600, "uid-" + email, email), time.time(), 3600
    )
    if route:
        at.session_state["route"] = route
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def click(at, key) -> AppTest:
    at.button(key=key).click().run()
    assert not at.exception
    return at


def has(at, key) -> bool:
    return any(b.key == key for b in at.button)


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
    assert not at.sidebar.button  # no pages until logged in
    page = texts(at)
    assert landing.HEADLINE in page and landing.QUESTIONS["adviser"] in html.unescape(page)
    assert landing.HERO_SUPPORT in page
    assert [h.value for h in at.header] == [
        landing.MIX_TITLE,
        landing.INSIGHTS_TITLE,
        landing.STEPS_TITLE,
        landing.PRIVACY_TITLE,
        landing.TEAM_TITLE,
        landing.REQUEST_HEADING,
    ]
    assert landing.TEAM_NAMES in page and landing.PRIVACY_LEADS["adviser"] in page
    assert "1. Summary" not in page  # the full sample opens on request
    assert "never stores a client's name, PAN" in page and landing.REQUEST_STORED in page
    assert landing.FOOTER_SOURCES in page
    assert f"This is analysis, not investment advice. {landing.FOOTER_RISK}" in page
    assert "block bootstrap" not in page and "repo rate" not in page  # the method is in the report


def test_the_link_picks_the_version_and_is_counted_once(env):
    at = app()
    at.query_params["for"] = "distributor"
    at.query_params["c"] = "mfd-jan"
    at.query_params["v"] = "b"
    at.run()
    page = html.unescape(texts(at))
    assert landing.QUESTIONS["distributor"] in page
    assert landing.PRIVACY_LEADS["distributor"] in page and landing.PRIVACY_LEADS["adviser"] not in page
    assert at.selectbox(key="request_role_page").value == "distributor"
    at.run()
    assert services.interest().events == [("page_view", "distributor", "mfd-jan", "b")]


def test_the_sample_report_is_not_built_until_it_is_opened(env, monkeypatch):
    built, real = [], landing_sample.build_report
    monkeypatch.setattr(landing_sample, "build_report", lambda: built.append(1) or real())
    st.cache_resource.clear()
    at = app().run()
    assert not at.exception and built == []
    click(at, "sample_hero")
    assert built == [1]


@pytest.mark.parametrize("button", ["sample_hero", "sample_pdf"])
def test_the_full_sample_report_opens_on_request(env, button):
    at = app().run()
    at.button(key=button).click().run()
    assert not at.exception
    page = texts(at)
    assert "randomly generated for illustration" in page and "not recommendations" in page
    assert "1. Summary" in page and "The model portfolio is" in page  # a full comparison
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
    assert landing.HERO_SUPPORT in texts(at)  # the hero needs no prices
    at.button(key="sample_hero").click().run()
    assert not at.exception and "couldn't be built right now" in texts(at)


def test_a_skeleton_holds_the_widgets_place_only_the_first_time(env, monkeypatch):
    drawn, real = [], theme.panel_skeleton
    monkeypatch.setattr(theme, "panel_skeleton", lambda *a: drawn.append(1) or real(*a))
    at = app().run()
    assert not at.exception and drawn == [1]
    assert landing.MIX_LOADING not in "".join(h.proto.body for h in at.get("html"))  # replaced
    assert at.button(key="mix_reset")
    at.run()
    assert drawn == [1]


def test_the_landing_page_does_not_wait_for_the_repo_rate(env, monkeypatch):
    asked = []
    monkeypatch.setattr(services, "risk_free", lambda: asked.append(1))
    st.cache_resource.clear()
    at = app().run()
    assert not at.exception and at.button(key="mix_reset") and asked == []


def test_login_link_and_back(env):
    at = login_view()
    assert on_login(at) and not on_landing(at)
    at.button(key="back").click().run()
    assert on_landing(at)


def test_cas_guide_is_on_the_cas_page(env):
    at = click(logged_in(), "new_client")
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
    at.text_input(key="login_email").set_value("test-adviser-1@example.com")
    at.button(key="have_code").click().run()
    at.text_input(key="login_code").set_value(FakeAuth.CODE)
    at.button(key="verify_code").click().run()
    assert at.title[0].value == "Clients"
    assert auth.sent == ["test-adviser-1@example.com"]  # nothing new was sent


def test_login_has_one_main_button_at_a_time(env):
    at = login_view()
    main = lambda: [b.key for b in at.button if b.proto.type == "primary"]  # noqa: E731
    assert main() == ["send_code"]
    at.text_input(key="login_email").set_value("a@example.com")
    at.button(key="send_code").click().run()
    assert main() == ["verify_code"]


def test_enter_in_a_login_box_presses_its_button(env):
    """Enter presses the first button of the box's form, so each box needs a form of its own."""
    at = login_view()
    form = lambda w: w.proto.form_id  # noqa: E731
    first = lambda box: next(b.key for b in at.button if form(b) == form(at.text_input(key=box)))  # noqa: E731
    assert form(at.text_input(key="login_email")) and first("login_email") == "send_code"
    at.text_input(key="login_email").set_value("a@example.com")
    at.button(key="send_code").click().run()
    assert form(at.text_input(key="login_code")) and first("login_code") == "verify_code"
    assert first("login_email") == "send_code"


def test_already_having_a_code_needs_an_email(env):
    at = login_view()
    at.button(key="have_code").click().run()
    assert "Enter a valid email address" in texts(at)
    assert not any(t.key == "login_code" for t in at.text_input)


def test_resend_is_blocked_for_a_minute(env):
    _, auth = env
    at = login_view()
    at.text_input(key="login_email").set_value("a@example.com")
    at.button(key="send_code").click().run()
    at.button(key="send_code").click().run()
    assert "You can send another in" in texts(at) and len(auth.sent) == 1
    at.session_state["code_sent_at"] = time.time() - 61
    at.button(key="send_code").click().run()
    assert len(auth.sent) == 2


def test_idle_session_is_logged_out(env):
    _, auth = env
    at = app()
    at.session_state["login_id"] = services.logins().start(
        Session("at", "rt", time.time() + 3600, "uid-x", "x@example.com"), time.time() - 4000, 3600
    )
    at.run()
    assert on_login(at)
    assert "inactivity" in texts(at)
    assert auth.signed_out == ["x@example.com"]


def test_log_out_button(env):
    _, auth = env
    at = logged_in()
    at.sidebar.button(key="log_out").click().run()
    assert on_login(at)
    assert auth.signed_out == ["test-adviser-1@example.com"]


def adviser_store(env, email="test-adviser-1@example.com"):
    return PortfolioStore(FakeRest(env[0], "uid-" + email))


CUR = {"INF879O01027": 0.6, "INE040A01034": 0.4}
MOD = {"INF879O01027": 0.4, "INF179K01CN1": 0.3, "INE009A01021": 0.3}
TODAY = date.today().isoformat()


def saved_pair(env, email="test-adviser-1@example.com"):
    """Client A with one portfolio, and a shared model. Returns (store, client, portfolio, model)."""
    s = adviser_store(env, email)
    c = s.add_client("Client A")
    return s, c, s.save("Client A \u2013 CAS Nov", "current", CUR, c.id), s.save("Balanced", "model", MOD)


def open_client(client, email="test-adviser-1@example.com", tab=None):
    state = {f"keep_tab_{client.id}": tab} if tab else {}
    return logged_in(email, route={"name": "client", "id": client.id}, **state)


def reading(client=None, nickname="Client A"):
    """An unsaved statement, just read."""
    result = cas_flow.read_statements([("cams.pdf", b"%PDF-", "pw")], reader=lambda d, p: CAMS)
    return {
        "client_id": client.id if client else None,
        "nickname": client.nickname if client else nickname,
        "v": 0,
        "result": result,
        "kept": None,
        "picks": {},
        "name": "CAS",
    }


def confirming(client=None, **kw):
    return logged_in(route={"name": "statement"}, intake=reading(client, **kw))


def picker(at):
    return next(s for s in at.selectbox if s.key.startswith("un_s1-u1"))


# -- clients --------------------------------------------------------------------------------------
def test_first_visit_offers_a_client_or_the_sample(env):
    at = logged_in()
    assert "No clients yet" in texts(at)
    assert has(at, "new_client") and has(at, "cas_sample")


def test_client_list_shows_the_latest_portfolio_and_searches(env):
    s, a, _, _ = saved_pair(env)
    s.save("Client A \u2013 CAS Dec", "current", {"INF879O01027": 1.0}, a.id)
    b = s.add_client("Birch")
    at = logged_in(chosen_client=a.id)
    assert at.header[0].value == "Client A"
    assert "\u00b7 1 holding" in " ".join(m.value for m in at.caption)
    assert at.button(key=f"pick_{b.id}").label == "**Birch** No statement yet"
    at.text_input(key="keep_client_search").set_value("bir").run()
    assert has(at, f"open_{b.id}") and not has(at, f"open_{a.id}")
    click(at, f"open_{b.id}")
    assert at.title[0].value == "Birch" and "No portfolio yet" in texts(at)


def test_choosing_a_client_previews_them_and_is_remembered(env):
    s, a, _, _ = saved_pair(env)
    s.add_client("Birch")
    at = logged_in()
    assert at.header[0].value == "Birch"  # A to Z
    assert has(at, "preview_add") and not has(at, "preview_compare")
    click(at, f"pick_{a.id}")
    assert at.header[0].value == "Client A" and has(at, "preview_compare")
    click(click(at, "nav_models"), "nav_clients")
    assert at.header[0].value == "Client A"
    at.text_input(key="keep_client_search").set_value("bir").run()
    assert at.header[0].value == "Birch" and not has(at, f"pick_{a.id}")
    at.text_input(key="keep_client_search").set_value("nobody").run()
    assert "No client matches" in texts(at) and not at.header


def test_preview_buttons_open_the_right_portfolio_and_tab(env):
    s, a, old, _ = saved_pair(env)
    new = s.save("Client A \u2013 CAS Dec", "current", {"INF879O01027": 1.0}, a.id)
    at = click(logged_in(), f"earlier_{old}")
    assert at.title[0].value == "Client A"
    assert at.session_state[f"keep_pick_{a.id}"] == old
    click(click(at, "back_to_clients"), "preview_compare")
    assert at.session_state[f"keep_pick_{a.id}"] == new
    assert at.session_state[f"keep_tab_{a.id}"] == "Compare with a model"
    click(click(at, "back_to_clients"), f"open_{a.id}")
    assert at.session_state[f"keep_tab_{a.id}"] == "Report"
    click(click(at, "back_to_clients"), "preview_add")
    assert at.title[0].value == "Add a statement for Client A"


def test_preview_lists_at_most_three_earlier_statements(env):
    s, a, oldest, _ = saved_pair(env)
    for n in range(4):
        s.save(f"Client A \u2013 {n}", "current", CUR, a.id)
    at = logged_in()
    earlier = [b.key for b in at.button if b.key.startswith("earlier_")]
    assert len(earlier) == 3 and f"earlier_{oldest}" not in earlier


def test_preview_shows_isins_when_names_cannot_be_read(env, monkeypatch):
    saved_pair(env)

    def down(isins):
        raise RuntimeError("the prices database is down")

    monkeypatch.setattr(services.prices(), "names", down)
    at = logged_in()
    assert not at.exception and "INF879O01027" in " ".join(h.proto.body for h in at.get("html"))


def test_how_long_ago_a_statement_was_saved():
    p = Portfolio("p", "CAS", "current", "c", "2026-12-26T20:00:00+00:00", 2)
    assert saved_on(p) == "26 Dec 2026"
    assert [saved_ago(p, date(2026, 12, d)) for d in (26, 27, 28)] == [
        "Saved today",
        "Saved yesterday",
        "Saved 2 days ago",
    ]


def test_bars_escape_names():
    assert "&lt;b&gt;" in theme.bars([("<b>", 0.5, "50%")])


def test_new_client_without_a_statement_and_no_pan(env):
    at = click(logged_in(), "new_client")
    nickname = lambda: next(t for t in at.text_input if t.key.startswith("intake_nickname"))  # noqa: E731
    nickname().set_value("ABCDE1234F")
    click(at, "intake_skip")
    assert "looks like a PAN" in texts(at) and env[0].rows["clients"] == []
    nickname().set_value("Client A")
    click(at, "intake_skip")
    assert at.title[0].value == "Client A" and "Added Client A" in texts(at)


def test_nothing_is_saved_while_reading_a_new_clients_statement(env, monkeypatch):
    real = cas_flow.read_statements
    from conifer_harness.adviser import statements

    monkeypatch.setattr(statements, "read_statements", lambda files: real(files, reader=lambda d, p: CAMS))
    at = click(logged_in(), "new_client")
    next(t for t in at.text_input if t.key.startswith("intake_nickname")).set_value("Client A")
    at.file_uploader[0].upload("cams.pdf", b"%PDF-", "application/pdf").run()
    click(at, "cas_read")
    assert at.title[0].value == "Confirm the holdings"
    assert not at.file_uploader  # the PDF and its password are gone from the page
    assert env[0].rows["clients"] == []


def test_a_taken_nickname_is_refused_before_reading(env):
    adviser_store(env).add_client("Client A")
    at = click(logged_in(), "new_client")
    next(t for t in at.text_input if t.key.startswith("intake_nickname")).set_value("Client A")
    click(at, "cas_read")
    assert "already have a client called Client A" in texts(at)


def test_rename_client_updates_portfolio_names(env):
    s, c, pid, _ = saved_pair(env)
    at = open_client(c)
    at.text_input(key=f"rename_to_{c.id}").set_value("Cedar")
    click(at, "rename_client")
    assert at.title[0].value == "Cedar"
    assert [p.label for p in s.portfolios(kind="current")] == ["Cedar \u2013 CAS Nov"]
    at.text_input(key=f"rename_to_{c.id}").set_value("ABCDE1234F")
    click(at, "rename_client")
    assert "looks like a PAN" in texts(at) and [x.nickname for x in s.clients()] == ["Cedar"]


def test_deleting_a_client_asks_first(env):
    s, c, _, _ = saved_pair(env)
    s.save("Client A \u2013 Own", "model", MOD, c.id)
    at = open_client(c)
    before = at.session_state["popovers"] if "popovers" in at.session_state else 0
    click(at, "delete_client")
    assert at.session_state["popovers"] == before + 1  # closed, so it can't cover the question
    assert "1 saved portfolio and 1 model" in texts(at)
    click(at, "confirm_no")
    assert len(s.clients()) == 1 and not has(at, "confirm_yes")
    click(at, "delete_client")
    click(at, "confirm_yes")
    assert s.clients() == [] and at.title[0].value == "Clients"
    assert [p.label for p in s.portfolios()] == ["Balanced"]  # the shared model stays


def test_renaming_and_deleting_a_portfolio(env):
    s, c, pid, _ = saved_pair(env)
    at = open_client(c, tab="Holdings")
    at.text_input(key=f"name_{pid}").set_value("November")
    click(at, f"rename_{pid}")
    assert s.portfolios(kind="current")[0].label == "Client A \u2013 November"
    click(at, f"delete_{pid}")
    assert len(s.portfolios(kind="current")) == 1  # not yet
    click(at, "confirm_yes")
    assert s.portfolios(kind="current") == [] and "No portfolio yet" in texts(at)


# -- confirming a statement -----------------------------------------------------------------------
def test_new_client_and_portfolio_saved_together(env):
    s = adviser_store(env)
    at = confirming()
    assert [m.value for m in at.metric] == ["\u20b9175,000", "\u20b9173,000", "\u20b92,000", "\u20b90"]
    picker(at).set_value(None).run()
    assert f"Client A \u2013 {TODAY} \u2013 CAS" in texts(at)  # the name it will be saved as
    click(at, "cas_save")
    [c] = s.clients()
    [p] = s.portfolios(kind="current", client_id=c.id)
    assert p.label == f"Client A \u2013 {TODAY} \u2013 CAS"
    assert s.holdings(p.id).keys() == {"INF879O01027", "INF200K01T51"}
    assert at.title[0].value == "Client A" and "Saved 2 holdings" in texts(at)
    assert "1. Summary" in [h.value for h in at.subheader]  # the report opens by itself
    assert "intake" not in at.session_state


def test_a_failed_save_can_be_tried_again(env):
    env[0].fail_next = "holdings"
    at = click(confirming(), "cas_save")
    assert "nothing was saved" in texts(at)
    click(at, "cas_save")
    assert len(adviser_store(env).clients()) == 1 and at.title[0].value == "Client A"


def test_a_new_statement_keeps_the_old_portfolio(env):
    s, c, old, _ = saved_pair(env)
    at = click(confirming(c), "cas_save")
    pick = at.selectbox(key=f"keep_pick_{c.id}")
    assert len(pick.options) == 2 and pick.options[0].endswith("(latest)") and pick.value != old
    pick.set_value(old).run()
    assert not at.exception and "1. Summary" in [h.value for h in at.subheader]


def test_report_before_saving_saves_nothing_and_keeps_the_choices(env):
    db, _ = env
    at = confirming()
    chosen = picker(at).options[1]
    picker(at).select_index(1).run()
    click(at, "cas_analyse")
    heads = [s.value for s in at.subheader if s.value[:1].isdigit()]
    assert heads[:4] == [
        "1. Summary",
        "2. What drives the risk",
        "3. Possible outcomes",
        "4. Holdings",
    ]
    assert len(at.get("download_button")) == 2  # top and bottom
    assert not any(db.rows.values())
    click(at, "unsaved_back")
    assert picker(at).options[picker(at).index] == chosen


def test_unsaved_statement_can_be_continued_from_home(env):
    at = click(confirming(), "nav_clients")
    assert "unsaved statement for Client A" in texts(at)
    click(at, "unsaved_continue")
    assert at.title[0].value == "Confirm the holdings"
    click(at, "nav_clients")
    click(at, "unsaved_discard")
    assert "intake" not in at.session_state


def test_same_name_asks_replace_copy_or_cancel(env):
    s = adviser_store(env)
    c = s.add_client("Client A")
    for choice, count in (("cancel", 1), ("copy", 2), ("replace", 2)):
        if not s.portfolios():
            click(confirming(c), "cas_save")
        at = click(confirming(c), "cas_save")
        assert "Replace it or save as a new copy?" in texts(at)
        click(at, f"cas_save_{choice}")
        assert len(s.portfolios()) == count
    assert sorted(p.label for p in s.portfolios())[1].endswith("CAS (2)")


def test_the_sample_walkthrough_saves_nothing(env, monkeypatch):
    from conifer.ingest.master import get_master

    from conifer_harness.adviser import statements
    from conifer_harness.adviser.report_view import Source

    monkeypatch.setattr(cas_flow, "get_master", get_master)  # the real instrument list
    monkeypatch.setattr(statements, "sample_model", lambda: Source("Sample model", MOD))
    at = click(logged_in(), "cas_sample")
    assert "Sample statement: made-up holdings" in texts(at)
    assert not has(at, "cas_save")
    click(at, "cas_analyse")
    assert "1. Summary" in [h.value for h in at.subheader]
    at.session_state["keep_tab_unsaved"] = "Compare with a model"
    at.run()
    click(at, "unsaved_compare")
    assert "The model portfolio is" in texts(at)
    assert not any(env[0].rows.values())
    click(at, "sample_done")
    assert at.title[0].value == "New client"


# -- reports --------------------------------------------------------------------------------------
def test_opening_a_client_runs_the_report_once(env):
    _, c, pid, _ = saved_pair(env)
    at = open_client(c)
    heads = [s.value for s in at.subheader]
    assert heads[3] == "4. Holdings" and "The model portfolio is" not in texts(at)
    page = texts(at)
    assert "Volatility is " in page and "cw-keys" in page and "cw-col-a" in page
    assert '<span class="cw-mark' not in page  # A and B markers are for comparisons
    assert len(at.get("download_button")) == 2
    click(click(at, "nav_clients"), f"open_{c.id}")
    [run] = env[0].rows["runs"]  # back again: the same report, not another run
    assert run["portfolio_id"] == pid and run["compared_with"] is None


def test_compare_shows_the_report_and_downloads_pdf(env):
    _, c, pid, mid = saved_pair(env)
    at = open_client(c, tab="Compare with a model")
    assert env[0].rows["runs"] == []  # only the open tab runs anything
    click(at, f"{c.id}_compare")
    heads = [s.value for s in at.subheader]
    assert heads[:5] == [
        "1. Summary",
        "2. What drives the risk",
        "3. Possible outcomes",
        "4. Holdings",
        "5. Appendix",
    ]
    assert "The model portfolio is" in texts(at)  # the verdict, in the summary
    folded = [e.label for e in at.expander]
    assert "What these measures mean" in folded and "All 4 holdings" in folded
    page, key = texts(at), f"{c.id}_cmp"
    assert "mark the figures where the model portfolio does better." in page
    assert f'href="#{key}-g-sharpe-ratio-past"' in page and f'id="{key}-g-sharpe-ratio-past"' in page
    assert f'id="{key}-g-chance-of-a-loss"' in page and "cw-mark-b" in page
    assert "RBI policy repo rate, 6.00%" in page
    assert [d.proto.label for d in at.get("download_button")] == ["Download PDF report"] * 2
    [run] = env[0].rows["runs"]
    assert (run["portfolio_id"], run["compared_with"]) == (mid, pid)


def test_every_run_uses_the_users_fixed_seed_which_is_never_shown(env):
    db, _ = env
    emails = ("test-adviser-1@example.com", "test-adviser-2@example.com")
    clients = {e: saved_pair(env, e)[1] for e in emails}
    for email in (emails[0], emails[0], emails[1]):
        at = open_client(clients[email], email)
        assert "seed" not in texts(at).lower().replace("fixed seed", "")
    seeds = [r["seed"] for r in db.rows["runs"]]
    assert seeds[0] == seeds[1] != seeds[2]
    assert db.seeds == {f"uid-{emails[0]}": seeds[0], f"uid-{emails[1]}": seeds[2]}


def test_a_price_outage_leaves_the_client_usable(env, monkeypatch):
    _, c, _, _ = saved_pair(env)
    good = services.prices()

    class Down:
        def __getattr__(self, name):
            raise ConnectionError("secret-host")

    monkeypatch.setattr(services, "prices", Down)
    at = open_client(c)
    assert not at.exception and "couldn't be built right now" in texts(at)
    assert "secret-host" not in texts(at) and has(at, "add_statement")
    monkeypatch.setattr(services, "prices", lambda: good)
    click(at, f"{c.id}_report_retry")
    assert "1. Summary" in [h.value for h in at.subheader]


def test_present_view_shows_no_nickname_and_nothing_to_edit(env):
    s, c, pid, mid = saved_pair(env)
    s.add_client("Birch")
    s.rename_portfolio(mid, "Birch style")  # a careless name for a shared model
    at = open_client(c, tab="Compare with a model")
    click(at, f"{c.id}_compare")
    click(at, f"present_{c.id}_cmp")
    drawn = texts(at) + " ".join(str(x.proto) for x in at.get("plotly_chart"))
    assert "Median" in drawn and "Possible outcomes over 12 months" in drawn
    assert "Birch" not in drawn and "Client A" not in drawn
    assert [b.key for b in at.button] == ["present_exit"]
    assert not at.sidebar.button and not at.text_input and not at.get("download_button")
    click(at, "present_exit")
    assert at.session_state[f"keep_tab_{c.id}"] == "Compare with a model"
    assert "The model portfolio is" in texts(at)  # back where they were


def test_present_view_names_only_the_largest_of_many_holdings():
    from conifer_harness.adviser import report_view

    shown = []
    names = {f"I{n}": f"Fund {n} - Direct Plan - Growth" for n in range(25)}
    with pytest.MonkeyPatch.context() as m:
        m.setattr(report_view.st, "html", shown.append)
        m.setattr(report_view.st, "caption", shown.append)
        report_view._present_holdings({i: 0.04 for i in names}, names)
    assert shown[0].count("<b>") == 6 and "Direct Plan" not in shown[0]
    assert shown[1] == "The other 19 holdings make up 76.0%."


# -- models ---------------------------------------------------------------------------------------
def draft(weights, client_id=None, name="Balanced"):
    picks = [{"isin": i, "name": i, "weight": w} for i, w in weights.items()]
    return {"client_id": client_id, "name": name, "picks": picks, "v": 0}


def editing(d):
    return logged_in(route={"name": "model_edit"}, draft=d)


def test_model_saved_when_weights_add_to_100(env):
    at = editing(draft({"INF879O01027": 60.0, "INF179K01CN1": 40.0}))
    assert "Total: 100.00%" in texts(at)
    click(at, "model_save")
    label = f"{TODAY} \u2013 Balanced"  # a shared model: date only, no client
    assert f"Model saved: {label}." in texts(at)
    s = adviser_store(env)
    [m] = s.portfolios(kind="model")
    assert (m.label, m.client_id) == (label, None)
    assert s.holdings(m.id) == pytest.approx({"INF879O01027": 0.6, "INF179K01CN1": 0.4})


def test_model_refused_when_weights_dont_add_up_or_it_has_no_name(env):
    at = click(editing(draft({"INF879O01027": 50.0})), "model_save")
    assert "add up to 100%" in texts(at)
    at = click(editing(draft({"INF879O01027": 100.0}, name="")), "model_save")
    assert "Give the model a name" in texts(at)
    assert env[0].rows["portfolios"] == []


def test_search_add_and_split_equally(env):
    at = click(click(logged_in(), "nav_models"), "new_model")
    for word, isin in (("gold", "INF179K01CN1"), ("hdfc bank", "INE040A01034")):
        at.text_input(key="model_search").set_value(word).run()
        click(at, f"add_{isin}")
    click(at, "model_equal")
    assert [p["weight"] for p in at.session_state["draft"]["picks"]] == [50.0, 50.0]
    assert "Total: 100.00%" in texts(at)


def test_a_model_from_a_clients_holdings_belongs_to_that_client(env):
    s, c, _, _ = saved_pair(env)
    click(at := open_client(c, tab="Holdings"), "model_from_client")
    assert {p["isin"]: p["weight"] for p in at.session_state["draft"]["picks"]} == {
        "INF879O01027": 60.0,
        "INE040A01034": 40.0,
    }
    click(at, "model_save")
    assert [m.client_id for m in s.portfolios(kind="model")] == [c.id, None]
    b = s.add_client("Birch")
    s.save("Birch \u2013 CAS", "current", CUR, b.id)
    at = open_client(b, tab="Compare with a model")
    assert at.selectbox(key=f"keep_{b.id}_model").options == ["Balanced"]  # not Client A's


def test_copy_open_rename_and_delete_a_model(env):
    s, _, _, mid = saved_pair(env)
    at = click(click(logged_in(), "nav_models"), f"copy_{mid}")
    click(at, "model_save")
    assert len(s.portfolios(kind="model")) == 2
    copy = s.portfolios(kind="model")[0]
    assert s.holdings(copy.id) == pytest.approx(MOD)
    click(at, f"open_{copy.id}")
    assert "1. Summary" in [h.value for h in at.subheader]
    at.text_input(key=f"name_{copy.id}").set_value("Calmer")
    click(at, f"rename_{copy.id}")
    assert at.title[0].value == "Calmer"
    click(click(at, f"delete_{copy.id}"), "confirm_yes")
    assert [p.label for p in s.portfolios(kind="model")] == ["Balanced"] and at.title[0].value == "Models"


@pytest.mark.parametrize("n", [1, 3, 7, 60])
def test_percentages_always_add_to_100(n):
    from conifer_harness.adviser.models import split_equally, to_percent

    split = split_equally([{"isin": str(i), "weight": 0} for i in range(n)])
    assert round(sum(p["weight"] for p in split), 2) == 100
    out = to_percent({"tiny": 1e-7, **{str(i): 1 / n for i in range(n)}})
    assert round(sum(out.values()), 2) == 100 and min(out.values()) >= 0.01


def test_another_adviser_sees_none_of_it(env):
    _, c, _, mid = saved_pair(env)
    other = "test-adviser-2@example.com"
    assert "No clients yet" in texts(logged_in(other))
    at = open_client(c, other)
    assert at.title[0].value == "Clients" and "Client A" not in texts(at)
    at = logged_in(other, route={"name": "model", "id": mid})
    assert at.title[0].value == "Models" and "Balanced" not in texts(at)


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


def logged_in_at(clock) -> AppTest:
    at = app()
    at.session_state["login_id"] = services.logins().start(
        Session("at", "rt", time.time() + 3600, "uid-a", "a@example.com"), clock.t, 3600
    )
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

        st.session_state["phase"] = idle.show(st.session_state["login"], st.session_state["now"], 1800, 300)

    at = AppTest.from_function(script, default_timeout=30)
    at.session_state["login"] = Login(Session("at", "rt", 0.0, "uid-a", "a@example.com"), 0.0)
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
    assert at.session_state["login"].last_active == 0.0
    at.session_state["now"] = 30 * 60
    assert at.run().session_state["phase"] == "out"


def test_stay_logged_in_resets_the_timer():
    at = idle_widget(26 * 60).run()
    at.button(key="idle_stay").click().run()
    assert at.session_state["login"].last_active == 26 * 60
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
    assert at.sidebar.button and not on_login(at) and not on_landing(at)


# -- a refresh or a new tab -----------------------------------------------------------------------
def new_tab(monkeypatch, at) -> AppTest:
    """The app opened again by the same browser: no session state, only the cookie."""
    login_id = at.session_state["login_id"]
    monkeypatch.setattr(services, "login_cookie", lambda: login_id)
    return app().run()


def test_a_refresh_or_new_tab_stays_logged_in(env, monkeypatch):
    at = new_tab(monkeypatch, logged_in())
    assert not at.exception
    assert "test-adviser-1@example.com" in " ".join(c.value for c in at.sidebar.caption)


def test_an_unknown_cookie_does_not_log_in(env, monkeypatch):
    monkeypatch.setattr(services, "login_cookie", lambda: "made-up")
    assert on_landing(app().run())


def test_a_refresh_after_the_idle_timeout_is_logged_out(env, clock, monkeypatch):
    _, auth = env
    first = logged_in_at(clock)
    clock.t += 30 * 60
    at = new_tab(monkeypatch, first)
    assert on_login(at) and "inactivity" in texts(at)
    assert auth.signed_out == ["a@example.com"]


def test_activity_in_one_tab_keeps_the_others_logged_in(clock, monkeypatch):
    first = logged_in_at(clock)
    second = new_tab(monkeypatch, first)
    clock.t += 20 * 60
    second.run()
    clock.t += 20 * 60
    assert first.run().sidebar.button


def test_logging_out_ends_every_tab_and_the_cookie(env, monkeypatch):
    _, auth = env
    first = logged_in()
    second = new_tab(monkeypatch, first)
    first.sidebar.button(key="log_out").click().run()
    assert on_login(second.run()) and "logged out" in texts(second)
    assert auth.signed_out == ["test-adviser-1@example.com"]
    assert on_landing(app().run())  # the old cookie is worthless


def test_tabs_share_one_token_refresh(env):
    calls = []

    class Auth(FakeAuth):
        def refresh(self, session):
            calls.append(session.refresh_token)
            return super().refresh(session)

    login = Login(Session("at", "rt", time.time() - 1, "uid-a", "a@example.com"), 0.0)
    login.fresh_session(Auth())
    login.fresh_session(Auth())
    assert calls == ["rt"]


def test_abandoned_logins_are_dropped():
    kept, session = Logins(), Session("at", "rt", 0.0, "uid-a", "a@example.com")
    old = kept.start(session, 0, 1800)
    new = kept.start(session, 1800, 1800)
    assert kept.get(old) is None and kept.get(new)
