"""Conifer test harness (Streamlit). Run from the repo root:  streamlit run harness/app.py

Visitors see a public landing page, in a version for advisers or distributors, where they can
request access (conifer_harness/interest.py counts visits by campaign). Invited advisers log in with
an emailed code and work from their client list; those pages are in conifer_harness/adviser/.
"""

from __future__ import annotations

import logging
import sys
import time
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

from conifer_harness import idle, landing, logins, playground, services, theme  # noqa: E402
from conifer_harness.adviser import shell  # noqa: E402
from conifer_harness.adviser.report_view import finish, show_report  # noqa: E402
from conifer_harness.analysis import (  # noqa: E402
    DEFAULT_HORIZON,
    PortfolioAnalysis,
    Report,
    compare_portfolios,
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
from conifer_harness.landing_charts import hero_art, mix_chart, page_image  # noqa: E402
from conifer_harness.report import DISCLAIMER  # noqa: E402
from conifer_harness.supa import AuthError  # noqa: E402

RESEND_COOLDOWN = 60
SS = st.session_state

st.set_page_config(page_title="Conifer Wealth", page_icon="🌲", layout="wide")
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
    email = st.text_input("Email", key="login_email", placeholder="you@example.com")
    sent_at = SS.get("code_sent_at", 0.0)
    wait = int(RESEND_COOLDOWN - (time.time() - sent_at))
    label = "Send code" if not sent_at else ("Resend code" if wait <= 0 else f"Resend code in {wait}s")
    # One main button at a time: sending the code, then logging in with it.
    send_type, verify_type = ("secondary", "primary") if sent_at else ("primary", "secondary")
    waiting = 0 < wait <= RESEND_COOLDOWN and bool(sent_at)
    if st.button(label, disabled=waiting, type=send_type, key="send_code"):
        try:
            services.auth().send_code(email)
            SS["code_sent_at"], SS["code_email"] = time.time(), email.strip().lower()
            SS["login_note"] = "Code sent. Check your email; it expires in 10 minutes."
            st.rerun()
        except AuthError as exc:
            st.error(str(exc))
    if SS.get("login_note"):
        st.success(SS["login_note"])
    # The code box shows as soon as there's an email, so a code you already have (an earlier
    # email, or a test adviser's code from scripts/test_login_code.py) can be used without
    # sending another one. Supabase still checks every code.
    if email.strip() or SS.get("code_email"):
        code = st.text_input("6-digit code", key="login_code", max_chars=6)
        if st.button("Log in", type=verify_type, key="verify_code"):
            try:
                session = services.auth().verify_code(email.strip().lower() or SS["code_email"], code)
            except AuthError as exc:
                st.error(str(exc))
                return
            for k in ("code_sent_at", "code_email", "login_code", "login_note"):
                SS.pop(k, None)
            SS["login_id"] = services.logins().start(session, services.now(), services.idle_timeout_seconds())
            st.rerun()


@st.cache_resource(ttl=24 * 3600, show_spinner=False)
def _sample_report(day: str) -> dict:
    """The landing page's sample: two randomly generated portfolios compared, real prices, a fixed seed."""
    current, model = landing.sample_portfolios()
    report = compare_portfolios(
        current,
        model,
        services.prices(),
        seed=landing.SAMPLE_SEED,
        risk_free=services.risk_free().rate,
        labels=landing.SAMPLE_LABELS,
    )
    return finish(
        report, list(landing.SAMPLE_TITLES), landing.SAMPLE_CLIENT, prepared_by="Conifer Wealth (sample)"
    )


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _price_dates(day: str) -> tuple[str, str]:
    first, last = services.prices().date_range()
    return f"{first:%d %b %Y}", f"{last:%d %b %Y}"


def sample_report(day: str) -> dict | None:
    try:  # failures aren't cached, so the next visit tries again
        return _sample_report(day)
    except Exception:  # noqa: BLE001  (the landing page must load even if prices can't be read)
        return None


def price_dates(day: str) -> tuple[str, str] | None:
    try:
        return _price_dates(day)
    except Exception:  # noqa: BLE001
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
            email = st.text_input("Work email", key=f"request_email_{where}", placeholder="you@example.com")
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
    data = sample_report(date.today().isoformat())
    if data is None:
        st.warning("The sample report couldn't be built right now; prices couldn't be read.")
        return
    st.caption(
        f"{landing.SAMPLE_NOTE} Each has three mutual funds, an ETF and a stock, analysed on real prices "
        "with the same code as your own reports."
    )
    show_report(data, key="sample")


@st.cache_resource(ttl=24 * 3600, show_spinner=False)
def _mix_prices(day: str) -> playground.MixPrices:
    return playground.load(landing.MIX_HOLDINGS, services.prices(), date.fromisoformat(day))


@st.cache_resource(ttl=24 * 3600, max_entries=300, show_spinner=False)
def _mix_analysis(day: str, mix: tuple[int, ...]) -> PortfolioAnalysis:
    return playground.analyse_mix(
        landing.MIX_HOLDINGS, mix, _mix_prices(day), landing.SAMPLE_SEED, services.risk_free().rate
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
    """One scroll. Everything that needs prices is filled in last, so the words and the buttons show
    at once even when the app has just woken up."""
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
            st.markdown(theme.paragraph(landing.HEADLINE, "cw-hero", "h1"), unsafe_allow_html=True)
            art = st.empty()
            art.html(theme.EMPTY_ART)
            with st.container(key="hero_text"):
                st.markdown(theme.paragraph(landing.LEDES[tags.audience], "cw-lede"), unsafe_allow_html=True)
                with st.container(horizontal=True, key="hero_buttons"):
                    if st.button(landing.REQUEST_TITLE, key="request_hero", type="primary"):
                        count(CLICKED, tags)
                        request_dialog(tags)
                    if st.button("See a sample report", key="sample_hero"):
                        count(SAMPLE, tags)
                        sample_dialog()
            note = st.empty()
            note.markdown(
                theme.paragraph("Analysis only, not investment advice.", "cw-note"), unsafe_allow_html=True
            )

        mix = st.empty()
        with st.container(key="sec_pdf"):
            page, words = st.columns([6, 5], gap="large", vertical_alignment="center")
            pdf_page = page.empty()
            with words:
                st.header(landing.INSIGHTS_TITLE, anchor=False)
                for title, text in landing.INSIGHTS:
                    st.markdown(f"#### {title}")
                    st.markdown(theme.paragraph(text, "cw-read"), unsafe_allow_html=True)
                st.markdown(theme.paragraph(landing.INSIGHTS_CLOSE, "cw-read"), unsafe_allow_html=True)
                if st.button("Open the full sample report", key="sample_pdf"):
                    count(SAMPLE, tags)
                    sample_dialog()
        with st.container(key="sec_steps"):
            st.header(landing.STEPS_TITLE, anchor=False)
            for n, (col, (title, text)) in enumerate(
                zip(st.columns(3, gap="large"), landing.STEPS, strict=True), 1
            ):
                col.markdown(theme.step(n, title, text), unsafe_allow_html=True)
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
                footer = st.empty()

        today = date.today().isoformat()
        data = sample_report(today)
        if data is not None:
            r: Report = data["report"]
            art.html(hero_art(r))
            note.markdown(
                theme.paragraph(
                    f"{r.portfolios[0].simulation['simulations']:,} simulated years for a sample portfolio, "
                    "from real price history. Analysis only, not a forecast or investment advice.",
                    "cw-note",
                ),
                unsafe_allow_html=True,
            )
            with pdf_page.container(key="pdf_page"):
                st.image(_first_page(today), use_container_width=True)
                st.caption(landing.REPORT_CAPTION)
        if mix_ready(today):
            with mix.container(key="sec_mix"):
                st.header(landing.MIX_TITLE, anchor=False)
                st.markdown(theme.paragraph(landing.MIX_TEXT, "cw-read"), unsafe_allow_html=True)
                mix_panel(today)
        dates = price_dates(today)
        with footer.container():
            for icon, line in landing.footer_rows(services.risk_free().describe(), *(dates or (None, None))):
                st.caption(f"{icon} {line}")
            st.caption(DISCLAIMER)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def _first_page(day: str) -> bytes:
    return page_image(_sample_report(day)["pdf"])


# -- routing --------------------------------------------------------------------------------------
if not keep_session_alive():
    if SS.get("view") == "login":
        login_page()
    else:
        landing_page()
else:
    remember_login()
    shell.run(log_out, idle_watch)
