"""Conifer test harness (Streamlit). Run from the repo root:  streamlit run harness/app.py

Visitors see a public landing page for investors who choose their own investments, where they can
request access (conifer_harness/interest.py counts visits by campaign), and two pages to read. Invited
investors log in with an emailed code and see their one portfolio; those pages are in
conifer_harness/investor/.
"""

from __future__ import annotations

import logging
import math
import sys
import time
from collections.abc import Callable
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import conifer  # noqa: F401  (the engine, installed from backend/)
except ModuleNotFoundError:
    import streamlit as _st

    _st.error(
        "This Streamlit isn't the project's Python environment, so the Conifer engine can't be found. "
        "Stop it and start the app with:  sh harness/run.sh"
    )
    _st.stop()

from datetime import date  # noqa: E402

from conifer_harness import (  # noqa: E402
    idle,
    landing,
    landing_sample,
    learn,
    logins,
    playground,
    services,
    tables,
    theme,
)
from conifer_harness.analysis import (  # noqa: E402
    DEFAULT_HORIZON,
    PortfolioAnalysis,
)
from conifer_harness.interest import (  # noqa: E402
    CLICKED,
    NOTE_MAX,
    ROLES,
    SAMPLE,
    SENT,
    VIEWED,
    InterestError,
    LinkTags,
    read_tags,
)
from conifer_harness.investor import shell  # noqa: E402
from conifer_harness.investor.report_view import show_report  # noqa: E402
from conifer_harness.landing_charts import hero_art, mix_chart  # noqa: E402
from conifer_harness.report import DISCLAIMER  # noqa: E402
from conifer_harness.supa import EMAIL, AuthError  # noqa: E402

RESEND_COOLDOWN = 60
SS = st.session_state

FAVICON = Path(__file__).resolve().parent / "static" / "favicon.png"  # drawn in favicon.svg
st.set_page_config(page_title="Conifer Wealth", page_icon=str(FAVICON), layout="wide")
st.markdown(theme.CSS, unsafe_allow_html=True)


# -- session --------------------------------------------------------------------------------------
def log_out(message: str | None = None) -> None:
    login = services.logins().end(SS.get("login_id"))
    if login:  # None if another tab has already logged out
        services.auth().sign_out(login.session)
    for key in list(SS.keys()):
        if key != "counted":  # logging out isn't a new visit
            del SS[key]
    SS["view"] = "login"
    if message:
        SS["flash"] = message


IDLE_MESSAGE = "You were logged out after a period of inactivity."
ENDED_MESSAGE = "You've been logged out. Log in again to continue."


@st.fragment(run_every=idle.CHECK_EVERY)
def idle_watch() -> None:
    """Warn before an idle logout, and log out on time even if nobody clicks anything."""
    if not SS.get("login_id"):
        return
    login = services.logins().get(SS["login_id"])
    if login is None:  # logged out in another tab
        log_out(ENDED_MESSAGE)
        st.rerun(scope="app")
    where = idle.show(login, services.now(), services.idle_timeout_seconds(), services.idle_warning_seconds())
    if where == "out":
        log_out(IDLE_MESSAGE)
        st.rerun(scope="app")


def keep_session_alive() -> bool:
    """True if a user is logged in after enforcing the idle timeout and refreshing the token."""
    login_id = SS.get("login_id") or services.login_cookie()
    login = services.logins().get(login_id)
    if login is None:
        if SS.get("login_id"):  # logged out in another tab
            log_out(ENDED_MESSAGE)
        return False
    SS["login_id"] = login_id  # after a refresh or in a new tab, it came from the cookie
    now = services.now()
    if idle.phase(login.last_active, now, services.idle_timeout_seconds(), 0)[0] == "out":
        log_out(IDLE_MESSAGE)
        return False
    login.last_active = now  # a full run of the page is a real interaction
    try:
        SS["session"] = login.fresh_session(services.auth())
    except AuthError as exc:
        log_out(str(exc))
        return False
    return True


def remember_login() -> None:
    """Put the login's id in the browser's cookie, unless this tab was opened with it."""
    if services.login_cookie() != SS["login_id"]:
        with st.container(key="login_cookie"):
            st.html(logins.cookie_script(SS["login_id"]), unsafe_allow_javascript=True)


# -- landing and login ----------------------------------------------------------------------------
def login_box() -> None:
    st.header("Log in", anchor=False)
    if SS.get("flash"):
        st.info(SS.pop("flash"))
    sent_at, code_email = SS.get("code_sent_at"), SS.get("code_email")
    # Forms, so that pressing Enter in a box presses its button. Enter presses a form's first
    # button. One main button at a time: sending the code, then logging in with it.
    with st.form("send_code_form", border=False):
        email = st.text_input("Email", key="login_email", placeholder="you@example.com").strip().lower()
        with st.container(
            key="login_actions",
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        ):
            send = st.form_submit_button(
                "Resend code" if sent_at else "Send code",
                type="secondary" if code_email else "primary",
                key="send_code",
            )
            # For a code from an earlier email, or a test user's from scripts/test_login_code.py.
            have_code = not code_email and st.form_submit_button(
                "I already have a code", type="tertiary", key="have_code"
            )
    if send:
        wait = math.ceil(RESEND_COOLDOWN - (time.time() - sent_at)) if sent_at else 0
        if wait > 0:
            st.warning(f"A code was just sent. You can send another in {wait} seconds.")
        else:
            try:
                with st.spinner("Sending your code…"):
                    services.auth().send_code(email)
                    # Inside the spinner: a second click can stop this run as the spinner closes,
                    # and the cooldown must be set by then or the code would be sent twice.
                    SS["code_sent_at"], SS["code_email"] = time.time(), email
                    SS["login_note"] = f"Code sent to {email}. Check your email; it expires in 10 minutes."
                st.rerun()
            except AuthError as exc:
                st.error(str(exc))
    elif have_code:
        if EMAIL.match(email):
            SS["code_email"] = email
            st.rerun()
        st.error("Enter a valid email address.")
    if SS.get("login_note"):
        st.success(SS["login_note"])
    if code_email:
        with st.form("verify_code_form", border=False):
            code = st.text_input("6-digit code", key="login_code", max_chars=6)
            verify = st.form_submit_button("Log in", type="primary", key="verify_code")
        if verify:
            try:
                session = services.auth().verify_code(code_email, code)
            except AuthError as exc:
                st.error(str(exc))
                return
            for k in ("code_sent_at", "code_email", "login_code", "login_note"):
                SS.pop(k, None)
            SS["login_id"] = services.logins().start(session, services.now(), services.idle_timeout_seconds())
            st.rerun()


@st.cache_resource(ttl=24 * 3600, show_spinner=False)
def _sample_report(day: str) -> dict:
    return landing_sample.build_report()


def sample_report(day: str) -> dict | None:
    try:  # failures aren't cached, so the next visit tries again
        return _sample_report(day)
    except Exception:  # noqa: BLE001  (the landing page must load even if prices can't be read)
        return None


def show_view(view: str) -> None:
    SS["view"] = view


def login_page() -> None:
    with st.container(key="login"):
        with st.container(
            key="login_masthead",
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        ):
            st.markdown(theme.BRAND, unsafe_allow_html=True, width="content")
            st.button(
                "Back to the home page", key="back", type="tertiary", on_click=show_view, args=("home",)
            )
        with st.container(key="login_card"):
            login_box()


def reading_page(show: Callable[[], None]) -> None:
    """A page to read without logging in."""
    with st.container(key="reading"):
        with st.container(
            key="reading_masthead",
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        ):
            st.markdown(theme.BRAND, unsafe_allow_html=True, width="content")
            st.button(
                "Back to the home page", key="back", type="tertiary", on_click=show_view, args=("home",)
            )
        show()
    learn.scroll_to_top(str(SS["view"]))


def reading_links(where: str) -> None:
    with st.container(horizontal=True, key=f"reading_links_{where}"):
        for view, label in (("history", "How assets have moved"), ("method", "Methods and data")):
            st.button(label, key=f"open_{view}_{where}", on_click=show_view, args=(view,))


def count(event: str, tags: LinkTags) -> None:
    """Record a landing-page event, at most once per visit. Never gets in the visitor's way."""
    done = SS.setdefault("counted", [])
    if event in done:
        return
    done.append(event)
    try:
        services.interest().record(event, tags)
    except Exception:  # noqa: BLE001  (the page must work even if nothing can be recorded)
        logging.getLogger(__name__).warning("landing event not recorded", exc_info=True)


def request_form(tags: LinkTags, where: str) -> None:
    box = st.empty()
    if SS.get("requested"):
        box.success(landing.REQUEST_DONE)
        return
    with box.container():
        st.write(landing.REQUEST_INTRO)
        with st.form(f"request_form_{where}", border=False):
            email = st.text_input("Email", key=f"request_email_{where}", placeholder="you@example.com")
            role = st.selectbox(
                "What describes you best?",
                list(ROLES),
                index=list(ROLES).index(tags.audience),
                format_func=ROLES.get,
                key=f"request_role_{where}",
            )
            note = st.text_area(
                "Anything you'd like us to know? (optional)", max_chars=NOTE_MAX, key=f"request_note_{where}"
            )
            st.caption(landing.REQUEST_STORED)
            sent = st.form_submit_button("Send request", type="primary", key=f"request_send_{where}")
        if not sent:
            return
        try:
            services.interest().request_access(email, role, note, tags)
        except InterestError as exc:
            st.error(str(exc))
            return
    SS["requested"] = True
    count(SENT, tags)
    box.success(landing.REQUEST_DONE)


@st.dialog(landing.REQUEST_TITLE)
def request_dialog(tags: LinkTags) -> None:
    request_form(tags, "dialog")


@st.dialog("Sample report", width="large")
def sample_dialog() -> None:
    with st.spinner("Building the sample report..."):
        data = sample_report(date.today().isoformat())
    if data is None:
        st.warning("The sample report couldn't be built right now; prices couldn't be read.")
        return
    st.caption(
        f"{landing.SAMPLE_NOTE} It has three mutual funds, an ETF and a stock, analysed on real prices "
        "with the same code as your own reports."
    )
    show_report(data, key="sample")


@st.cache_resource(ttl=24 * 3600, show_spinner=False)
def _mix_prices(day: str) -> playground.MixPrices:
    return playground.load(landing.MIX_HOLDINGS, services.prices(), date.fromisoformat(day))


@st.cache_resource(ttl=24 * 3600, max_entries=300, show_spinner=False)
def _mix_analysis(day: str, mix: tuple[int, ...]) -> PortfolioAnalysis:
    # The rate only affects Sharpe ratios, which the panel doesn't show, so don't wait for rbi.org.in.
    return playground.analyse_mix(
        landing.MIX_HOLDINGS, mix, _mix_prices(day), landing.SAMPLE_SEED, services.configured_rate()
    )


def mix_ready(day: str) -> bool:
    try:
        _mix_analysis(day, landing.MIX_START)
    except Exception:  # noqa: BLE001  (the landing page must load even if prices can't be read)
        return False
    return True


def mix_swap(old: int) -> None:
    SS["mix"] = [SS[f"mix_{old}"] if k == old else k for k in SS["mix"]]


def mix_remove(old: int) -> None:
    if len(SS["mix"]) > 1:
        SS["mix"] = [k for k in SS["mix"] if k != old]


def mix_add() -> None:
    new = SS["mix_add"]
    if new is not None and new not in SS["mix"] and len(SS["mix"]) < landing.MIX_MAX:
        SS["mix"] = [*SS["mix"], new]
    SS["mix_add"] = None


def mix_reset() -> None:
    SS["mix"] = list(landing.MIX_START)


def mix_controls(offered: list[int]) -> None:
    """One row per holding: pick another to swap it, or remove it. Widgets are keyed by position in
    the list, never by ISIN, because keys can be read in the page."""
    mix = SS["mix"]
    spare = [k for k in offered if k not in mix]

    def label(k: int) -> str:
        return landing.MIX_HOLDINGS[k].label

    share = f"{100 / len(mix):.3g}%"
    st.markdown(f"**{len(mix)} holdings, {share} each**" if len(mix) > 1 else "**1 holding, 100%**")
    for k in mix:
        with st.container(key=f"mixrow_{k}", horizontal=True, vertical_alignment="center"):
            choices = [x for x in offered if x == k or x in spare]
            st.selectbox(
                f"Swap {label(k)}", choices, index=choices.index(k), format_func=label, key=f"mix_{k}",
                label_visibility="collapsed", on_change=mix_swap, args=(k,),
            )  # fmt: skip
            st.button(
                f"Remove {label(k)}", icon=":material/close:", key=f"mix_remove_{k}",
                help=f"Remove {label(k)}", type="tertiary", disabled=len(mix) == 1,
                on_click=mix_remove, args=(k,),
            )  # fmt: skip
    full = len(mix) >= landing.MIX_MAX
    st.selectbox(
        "Add a holding", spare, index=None, format_func=label, key="mix_add", disabled=full,
        placeholder=f"{landing.MIX_MAX} is the most you can add" if full else "Add a holding",
        label_visibility="collapsed", on_change=mix_add,
    )  # fmt: skip
    st.button("Start again", key="mix_reset", on_click=mix_reset, disabled=set(mix) == set(landing.MIX_START))


@st.fragment
def mix_panel(day: str) -> None:
    """Only this panel reruns when the portfolio changes, so it answers quickly."""
    SS.setdefault("mix", list(landing.MIX_START))
    mix = tuple(sorted(SS["mix"]))
    changed = mix != tuple(sorted(landing.MIX_START))
    mine, start = _mix_analysis(day, mix), _mix_analysis(day, landing.MIX_START)

    def outcomes(a: PortfolioAnalysis) -> list[tuple[str, str]]:
        ends = a.horizons[DEFAULT_HORIZON]
        return [(name, f"{ends[name]:+.0%}") for name in ("Bottom 10%", "Median", "Top 10%")]

    def scores(a: PortfolioAnalysis) -> list[tuple[str, str]]:
        return [(k.capitalize(), f"{a.diversification[k]:.0f}") for k in ("spread", "independence", "offset")]

    def show(figures) -> None:
        before = [value for _, value in figures(start)] if changed else None
        st.markdown(theme.figures(figures(mine), before), unsafe_allow_html=True)

    with st.container(key="panel"):
        controls, chart = st.columns([4, 7])
        with controls.container(key="panel_controls"):
            mix_controls(_mix_prices(day).offered)
        with chart.container(key="panel_chart"):
            show(outcomes)
            st.plotly_chart(
                mix_chart(mine, start if changed else None), use_container_width=True, key="mix_chart",
                config={"displayModeBar": False},
            )  # fmt: skip
            st.caption(
                "Shaded: 8 in 10 simulated outcomes over 12 months."
                + (" Dashed: the same for the starting portfolio." if changed else "")
            )
            show(scores)
            st.caption("Scores from 0 to 100. Higher means better diversified.")


def privacy_details() -> None:
    with st.expander("Exactly what is and isn't stored"):
        st.markdown(landing.PRIVACY_SUMMARY)
        for title, items in (
            ("What Conifer stores", landing.PRIVACY_STORED),
            ("What Conifer never stores", landing.PRIVACY_NOT_STORED),
            ("This page and access requests", landing.PRIVACY_REQUESTS),
            ("Also", landing.PRIVACY_OTHER),
        ):
            st.markdown(f"**{title}**")
            st.markdown("\n".join(f"- {x}" for x in items))


def landing_page() -> None:
    """One scroll. Only the try-it-yourself panel needs prices, and it is filled in last, so everything
    else shows at once even when the app has just woken up. Until then a skeleton holds its place."""
    tags = read_tags(st.query_params)
    count(VIEWED, tags)

    with st.container(key="landing"):
        with st.container(key="hero"):
            with st.container(
                key="masthead",
                horizontal=True,
                horizontal_alignment="distribute",
                vertical_alignment="center",
            ):
                st.markdown(theme.BRAND, unsafe_allow_html=True, width="content")
                st.button(
                    "Already invited? Log in",
                    key="open_login",
                    type="tertiary",
                    on_click=show_view,
                    args=("login",),
                )
            with st.container(key="hero_cols"):  # side by side, so the buttons show without scrolling
                pitch, chart = st.columns([6, 5], gap="large", vertical_alignment="center")
            with pitch:
                st.markdown(theme.paragraph(landing.HEADLINE, "cw-hero", "h1"), unsafe_allow_html=True)
                st.markdown(
                    theme.paragraph(landing.QUESTION, "cw-question", "h2"),
                    unsafe_allow_html=True,
                )
                st.markdown(theme.paragraph(landing.HERO_SUPPORT, "cw-lede"), unsafe_allow_html=True)
                st.markdown(theme.paragraph(landing.NOT_ADVICE, "cw-plain"), unsafe_allow_html=True)
                with st.container(horizontal=True, vertical_alignment="center", key="hero_buttons"):
                    if st.button(landing.REQUEST_TITLE, key="request_hero", type="primary"):
                        count(CLICKED, tags)
                        request_dialog(tags)
                    if st.button("See a sample report →", key="sample_hero", type="tertiary"):
                        count(SAMPLE, tags)
                        sample_dialog()
            with chart:
                st.html(hero_art())

        mix = st.empty()
        with mix.container(key="sec_mix"):
            st.header(landing.MIX_TITLE, anchor=False)
            st.markdown(theme.paragraph(landing.MIX_TEXT, "cw-read"), unsafe_allow_html=True)
            panel = st.empty()
            if not SS.get("mix_shown"):  # later reruns keep the panel on screen until it is redrawn
                panel.html(theme.panel_skeleton(landing.MIX_LOADING, len(landing.MIX_START)))
        with st.container(key="sec_insights"):
            example, words = st.columns([6, 5], gap="large", vertical_alignment="center")
            with example.container(key="example"):
                st.markdown(tables.findings_html(landing.EXAMPLE, []), unsafe_allow_html=True)
                st.caption(landing.EXAMPLE_CAPTION)
            with words:
                st.header(landing.INSIGHTS_TITLE, anchor=False)
                for title, text in landing.INSIGHTS:
                    st.markdown(f"#### {title}")
                    st.markdown(theme.paragraph(text, "cw-read"), unsafe_allow_html=True)
                st.markdown(theme.paragraph(landing.INSIGHTS_CLOSE, "cw-read"), unsafe_allow_html=True)
                if st.button("Open the full sample report", key="sample_insights"):
                    count(SAMPLE, tags)
                    sample_dialog()
        with st.container(key="sec_steps"):
            st.header(landing.STEPS_TITLE, anchor=False)
            for n, (col, (title, text)) in enumerate(
                zip(st.columns(3, gap="large"), landing.STEPS, strict=True), 1
            ):
                col.markdown(theme.step(n, title, text), unsafe_allow_html=True)
        with st.container(key="sec_role"):
            st.header(landing.ROLE_TITLE, anchor=False)
            st.markdown(theme.paragraph(landing.ROLE_LEAD, "cw-names"), unsafe_allow_html=True)
            st.markdown(theme.paragraph(landing.ROLE_TEXT, "cw-read"), unsafe_allow_html=True)
            st.markdown(theme.paragraph(landing.ROLE_LEARN, "cw-read"), unsafe_allow_html=True)
            reading_links("role")
        with st.container(key="sec_privacy"):
            st.header(landing.PRIVACY_TITLE, anchor=False)
            st.markdown(theme.paragraph(landing.PRIVACY_TEXT, "cw-read"), unsafe_allow_html=True)
            privacy_details()
        with st.container(key="sec_team"):
            st.header(landing.TEAM_TITLE, anchor=False)
            st.markdown(theme.paragraph(landing.TEAM_NAMES, "cw-names"), unsafe_allow_html=True)
            st.markdown(theme.paragraph(landing.TEAM_TEXT, "cw-read"), unsafe_allow_html=True)
        with st.container(key="sec_request"):
            left, right = st.columns(2, gap="large")
            left.header(landing.REQUEST_HEADING, anchor=False)
            left.write(f"Prefer email? Write to [{landing.CONTACT_EMAIL}](mailto:{landing.CONTACT_EMAIL}).")
            with right:
                request_form(tags, "page")
            with st.container(key="footer"):
                st.caption(landing.FOOTER_SOURCES)
                st.caption(f"{DISCLAIMER} {landing.FOOTER_RISK}")

        today = date.today().isoformat()
        if mix_ready(today):
            with panel.container():
                mix_panel(today)
            SS["mix_shown"] = True
        else:
            mix.empty()
            SS.pop("mix_shown", None)


# -- routing --------------------------------------------------------------------------------------
if not keep_session_alive():
    if SS.get("view") == "login":
        login_page()
    elif SS.get("view") == "history":
        reading_page(learn.history_page)
    elif SS.get("view") == "method":
        reading_page(learn.method_page)
    else:
        landing_page()
else:
    remember_login()
    shell.run(log_out, idle_watch)
