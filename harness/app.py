"""Conifer test harness (Streamlit). Run from the repo root:  streamlit run harness/app.py

Advisers log in with an emailed code, keep clients by nickname, read a client's CAS into a saved
portfolio, build model portfolios, analyse any portfolio on its own or against a model, and
download the report as a PDF.
"""

from __future__ import annotations

import html
import re
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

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

from conifer_harness import charts, idle, landing, services, tables, theme  # noqa: E402
from conifer_harness.landing_charts import together_illustration  # noqa: E402

CAS_IMAGE_DIR = Path(__file__).parent / "static" / "cas"
from conifer_harness.analysis import (  # noqa: E402
    DEFAULT_HORIZON,
    PERCENTILE_ROWS,
    TABLE_HORIZONS,
    AnalysisError,
    Report,
    analyse_portfolio,
    compare_portfolios,
)
from conifer_harness.cas_flow import read_statements, summarise, values_by_isin  # noqa: E402
from conifer_harness.classify import asset_type, split_by_type  # noqa: E402
from conifer_harness.measures import (  # noqa: E402
    OTHER,
    VOLATILITY,
    at_a_glance,
    glossary,
    pct,
    return_measures,
    rows_for,
)
from conifer_harness.report import DISCLAIMER, TITLE, ReportContext, build_pdf, data_notes  # noqa: E402
from conifer_harness.sample_cas import SAMPLE_BANNER, read_sample  # noqa: E402
from conifer_harness.store import StoreError, prefixed_label  # noqa: E402
from conifer_harness.supa import AuthError  # noqa: E402

RESEND_COOLDOWN = 60
SS = st.session_state

st.set_page_config(page_title="Conifer Wealth", page_icon="🌲", layout="wide")
st.markdown(theme.CSS, unsafe_allow_html=True)


# -- session --------------------------------------------------------------------------------------
def log_out(message: str | None = None) -> None:
    session = SS.get("session")
    if session:
        services.auth().sign_out(session)
    for key in list(SS.keys()):
        del SS[key]
    if message:
        SS["flash"] = message


IDLE_MESSAGE = "You were logged out after a period of inactivity."


@st.fragment(run_every=idle.CHECK_EVERY)
def idle_watch() -> None:
    """Warn before an idle logout, and log out on time even if nobody clicks anything."""
    if not SS.get("session"):
        return
    where = idle.show(SS, services.now(), services.idle_timeout_seconds(), services.idle_warning_seconds())
    if where == "out":
        log_out(IDLE_MESSAGE)
        st.rerun(scope="app")


def keep_session_alive() -> bool:
    """True if a user is logged in after enforcing the idle timeout and refreshing the token."""
    session = SS.get("session")
    if not session:
        return False
    now = services.now()
    if idle.phase(SS.get("last_active", now), now, services.idle_timeout_seconds(), 0)[0] == "out":
        log_out(IDLE_MESSAGE)
        return False
    SS["last_active"] = now  # a full run of the page is a real interaction
    if session.expiring():
        try:
            SS["session"] = services.auth().refresh(session)
        except AuthError as exc:
            log_out(str(exc))
            return False
    return True


def store():
    return services.store(SS["session"])


def my_seed() -> int:
    """This login's fixed simulation seed, from the database; never shown."""
    if "seed" not in SS:
        SS["seed"] = store().simulation_seed()
    return SS["seed"]


# -- landing and login ----------------------------------------------------------------------------
def login_box() -> None:
    st.subheader("Log in")
    if SS.get("flash"):
        st.info(SS.pop("flash"))
    email = st.text_input("Email", key="login_email", placeholder="you@example.com")
    sent_at = SS.get("code_sent_at", 0.0)
    wait = int(RESEND_COOLDOWN - (time.time() - sent_at))
    label = "Send code" if not sent_at else ("Resend code" if wait <= 0 else f"Resend code in {wait}s")
    if st.button(label, disabled=0 < wait <= RESEND_COOLDOWN and bool(sent_at), key="send_code"):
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
        if st.button("Log in", type="primary", key="verify_code"):
            try:
                session = services.auth().verify_code(email.strip().lower() or SS["code_email"], code)
            except AuthError as exc:
                st.error(str(exc))
                return
            for k in ("code_sent_at", "code_email", "login_code", "login_note"):
                SS.pop(k, None)
            SS["session"], SS["last_active"] = session, services.now()
            if SS.get("after_login"):
                SS["page"] = SS.pop("after_login")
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
    return _finish(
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


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _cards(items, columns: int) -> None:
    """Icon cards: items are (icon, title, line)."""
    for start in range(0, len(items), columns):
        cols = st.columns(columns)
        for n, (col, (icon, title, line)) in enumerate(
            zip(cols, items[start : start + columns], strict=False)
        ):
            accent = "cardg" if (start + n) % 2 == 0 else "cardb"  # alternate green and blue edges
            with col.container(border=True, key=f"{accent}_{_slug(title)}"):
                st.markdown(f"##### {icon} {title}")
                st.caption(line)


def landing_page() -> None:
    st.markdown(theme.BRAND, unsafe_allow_html=True)
    st.markdown(
        f"<h1 class='cw-hero'>See your whole portfolio in one report: funds, ETFs and stocks "
        f"{theme.accent('together')}.</h1>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<p style='color:{theme.MUTED};font-size:1.1rem'>{landing.TAGLINE}</p>", unsafe_allow_html=True
    )
    with st.container(border=True, key="cardg_hero"):
        parts = " &nbsp;**+**&nbsp; ".join(f"{icon} **{label}**" for icon, label in landing.HERO_TILES)
        st.markdown(f"#### {parts} &nbsp;**→**&nbsp; :material/join: **One portfolio**")
    st.markdown(theme.chips(landing.CHIPS), unsafe_allow_html=True)
    if st.button("Check my portfolio", key="plug_hero", type="primary"):
        SS["after_login"] = "Read a CAS"
        SS["flash"] = "Log in to check your portfolio."

    with st.container():
        cols = st.columns(2)
        for n, (col, (icon, title, text, page, button)) in enumerate(zip(cols, landing.PLUGS, strict=True)):
            with col.container(border=True, key=f"{'cardg' if n == 0 else 'cardb'}_plug_{_slug(page)}"):
                st.subheader(f"{icon} {title}")
                st.write(text)
                if st.button(button, key=f"plug_{page}", type="primary"):
                    SS["after_login"] = page
                    SS["flash"] = f"Log in to continue: {title.lower()}."
    with st.container(border=True, key="card_login"):
        login_box()

    today = date.today().isoformat()
    why, what, sample, privacy, cas, contact = st.tabs(
        ["Why it matters", "What it does", "Sample report", "Data privacy", "How to get a CAS", "Contact us"]
    )
    with why:
        left, right = st.columns([2, 3])
        left.markdown(landing.WHY_SHORT)
        right.plotly_chart(
            together_illustration(),
            use_container_width=True,
            key="why_chart",
            config={"displayModeBar": False},
        )
        st.markdown("##### Conifer scores every portfolio on")
        _cards(landing.SCORES, 3)
    with what:
        st.markdown("##### How it works: start with either one")
        left, mid, right = st.columns([10, 1, 10], vertical_alignment="center")
        for col, (n, (icon, title, steps)) in zip((left, right), enumerate(landing.PATHS), strict=True):
            with col.container(border=True, key=f"{'cardg' if n == 0 else 'cardb'}_path_{n}"):
                st.markdown(f"##### {icon} {title}")
                st.caption("Starts from a client's CAS" if n == 0 else "No CAS needed")
                for k, (step_icon, label) in enumerate(steps, 1):
                    st.markdown(f"**{k}** &nbsp;{step_icon}&nbsp; {label}")
        mid.markdown("<div class='cw-or'>or</div>", unsafe_allow_html=True)
        st.markdown("##### What you get")
        _cards(landing.FEATURES, 3)
    with sample:
        st.warning(f":material/casino: **{landing.SAMPLE_NOTE}**")
        st.caption(
            "Each has three mutual funds, an ETF and a stock, picked at random with random weights, "
            "then analysed on real prices with exactly the same code as your own reports: a full "
            "report for each, compared side by side."
        )
        data = sample_report(today)
        if data is None:
            st.warning("The sample report couldn't be built right now; prices couldn't be read.")
        else:
            show_report(data, key="sample")
    with privacy:
        st.success(
            ":material/lock: **No names, no PAN, no statements.** "
            "Only which funds and stocks, and their % weights."
        )
        kept, never = st.columns(2)
        with kept.container(border=True, key="card_kept"):
            st.markdown("#### :material/check_circle: Stored")
            for x in landing.PRIVACY_KEPT_SHORT:
                st.markdown(f":material/check: &nbsp;{x}")
        with never.container(border=True, key="card_never"):
            st.markdown("#### :material/block: Never stored")
            for x in landing.PRIVACY_NEVER_SHORT:
                st.markdown(f":material/close: &nbsp;{x}")
        with st.expander("The details"):
            st.markdown(landing.PRIVACY_SUMMARY)
            st.markdown("**What Conifer stores**")
            st.markdown("\n".join(f"- {x}" for x in landing.PRIVACY_STORED))
            st.markdown("**What Conifer never stores**")
            st.markdown("\n".join(f"- {x}" for x in landing.PRIVACY_NOT_STORED))
            st.markdown("**Also**")
            st.markdown("\n".join(f"- {x}" for x in landing.PRIVACY_OTHER))
    with cas:
        _cards(landing.CAS_FLOW, 3)
        with st.expander("Which statement covers what"):
            st.markdown(landing.CAS_COVERAGE)
        for n, (title, (url, steps)) in enumerate(landing.CAS_STEPS.items()):
            images = landing.CAS_IMAGES.get(title)
            with st.expander(title, expanded=n == 0):
                if images:
                    done = 0
                    for name, caption, upto in images:
                        text_col, img_col = st.columns([2, 3])
                        with text_col:
                            for k in range(done, upto):
                                st.markdown(f"**{k + 1}.** {steps[k]}")
                        img_col.image(str(CAS_IMAGE_DIR / name), caption=caption)
                        done = upto
                    for k in range(done, len(steps)):
                        st.markdown(f"**{k + 1}.** {steps[k]}")
                else:
                    st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)))
                st.markdown(f"[Open the official page]({url})")
    with contact:
        with st.container(border=True, key="card_contact"):
            st.markdown("#### :material/mail: Questions, feedback or a demo for your team?")
            st.link_button(
                f"Email {landing.CONTACT_EMAIL}", f"mailto:{landing.CONTACT_EMAIL}", type="primary"
            )

    st.divider()
    dates = price_dates(today)
    for icon, line in landing.footer_rows(services.risk_free().describe(), *(dates or (None, None))):
        st.caption(f"{icon} {line}")
    st.caption(f":material/mail: [{landing.CONTACT_EMAIL}](mailto:{landing.CONTACT_EMAIL}) · {DISCLAIMER}")


# -- clients --------------------------------------------------------------------------------------
def clients_page() -> None:
    st.title("Clients")
    st.caption("Clients are kept by nickname only. Don't enter real names, PAN, email or phone numbers.")
    with st.form("add_client", clear_on_submit=True):
        nickname = st.text_input("New client nickname", max_chars=40)
        if st.form_submit_button("Add client"):
            try:
                added = store().add_client(nickname)
                SS[CLIENT_KEY] = added.id  # a new client becomes the selected one
                st.success(f"Added {added.nickname}. It's now the selected client on every page.")
            except StoreError as exc:
                st.error(str(exc))
    clients = store().clients()
    if not clients:
        st.info("No clients yet.")
        return
    portfolios = store().portfolios()
    selected = SS.get(CLIENT_KEY)
    for c in clients:
        mine = [p for p in portfolios if p.client_id == c.id]
        tag = " · selected" if c.id == selected else ""
        with st.expander(f"{c.nickname} · {len(mine)} saved portfolio(s){tag}", expanded=c.id == selected):
            if c.id != selected and st.button("Select this client", key=f"sel_{c.id}"):
                SS[CLIENT_KEY] = c.id
                st.rerun()
            for p in mine:
                cols = st.columns([4, 2, 1])
                cols[0].write(f"**{p.label}**  ({p.kind})")
                cols[1].caption(p.created_at[:16].replace("T", " "))
                if cols[2].button("Delete", key=f"del_{p.id}"):
                    store().delete_portfolio(p.id)
                    st.rerun()
            if st.button(f"Delete client {c.nickname}", key=f"delc_{c.id}"):
                store().delete_client(c.id)
                st.rerun()


CLIENT_KEY = "client_id"  # the selected client, kept across every page until the user picks another


def _client_picked(key: str) -> None:
    c = SS.get(key)
    SS[f"{key}_shared"] = c is None  # "Any client" on the model page doesn't change the selection
    if c is not None:
        SS[CLIENT_KEY] = c.id


def pick_client(key: str, allow_none: bool = False):
    """The client picker on each page. One selection is shared by all pages: a client picked (or
    added) anywhere stays selected until the user picks another."""
    clients = store().clients()
    options = ([None] if allow_none else []) + clients
    if not options:
        st.warning("Add a client on the Clients page first.")
        return None, False
    by_id = {c.id: c for c in clients}
    if allow_none and SS.get(f"{key}_shared"):
        SS[key] = None
    elif SS.get(CLIENT_KEY) in by_id:
        SS[key] = by_id[SS[CLIENT_KEY]]
    elif clients:
        SS[key] = clients[0]
        SS[CLIENT_KEY] = clients[0].id
    choice = st.selectbox(
        "Client",
        options,
        key=key,
        on_change=_client_picked,
        args=(key,),
        format_func=lambda c: "Any client (shared model)" if c is None else c.nickname,
    )
    return choice, True


# -- CAS upload -----------------------------------------------------------------------------------
def cas_page() -> None:
    st.title("Read a CAS")
    st.caption(
        "The PDF and its password stay in memory while it's read; neither is saved or logged. "
        "Only the holdings and their values are kept, and only if you save them."
    )
    client, ok = pick_client("cas_client")
    if not ok:
        return
    if SS.get("cas_flash"):
        st.success(SS.pop("cas_flash"))
    st.markdown(
        "For the whole portfolio, add the **CAMS+KFintech** statement (mutual fund folios) and the "
        "**NSDL or CDSL** statement (stocks, ETFs, funds in demat) together. Up to 3 statements."
    )
    files = st.file_uploader(
        "CAS PDFs (CAMS, KFintech, NSDL or CDSL)", type=["pdf"], accept_multiple_files=True, key="cas_files"
    )
    passwords = [
        st.text_input(
            f"Password for {f.name}",
            type="password",
            key=f"cas_pw_{i}_{f.name}",
            help="CAMS/KFintech: the password you chose. NSDL/CDSL: the PAN in capitals.",
        )
        for i, f in enumerate(files or [])
    ]
    buttons = st.container(horizontal=True)
    read_clicked = buttons.button("Read statements", type="primary", key="cas_read")
    if buttons.button(
        "Try with a sample statement",
        key="cas_sample",
        help="Made-up holdings, so you can see the steps without a real CAS.",
    ):
        SS["cas_result"] = read_sample()
        SS.pop("cas_saved", None)
        SS.pop("cas_report", None)
    if read_clicked:
        try:
            with st.spinner("Reading the statements…"):
                SS["cas_result"] = read_statements(
                    [(f.name, f.getvalue(), pw) for f, pw in zip(files or [], passwords, strict=True)]
                )
            SS.pop("cas_saved", None)
            SS.pop("cas_report", None)
        except ValueError as exc:
            SS.pop("cas_result", None)
            st.error(str(exc))
        finally:
            del passwords
    result = SS.get("cas_result")
    if not result:
        return

    totals = summarise(result)
    many = len(result.get("statements", [])) > 1
    noun = "statements" if many else "statement"
    if result.get("sample"):
        st.info(SAMPLE_BANNER, icon=":material/science:")
    st.subheader(f"{result['source']} {noun}, values as of {result['statementDate'] or 'unknown date'}")
    for w in result["warnings"]:
        st.warning(w)
    if many:
        st.markdown("#### What each statement holds")
        st.dataframe(
            pd.DataFrame(result["statements"]).rename(
                columns={"source": "Statement", "date": "As of", "holdings": "Holdings", "value": "Value (₹)"}
            ),
            hide_index=True,
            column_config={"Value (₹)": st.column_config.NumberColumn(format="%.0f")},
        )
        st.caption(
            "Fund folios appear in both a CAMS and an NSDL/CDSL statement; they're counted once, from "
            "the CAMS statement. Units in a demat account are added. The notes column says what was done."
        )
    m = st.columns(4)
    m[0].metric("Matched", f"₹{totals.matched_value:,.0f}")
    m[1].metric("Needs a match", f"₹{totals.unmatched_value:,.0f}")
    m[2].metric("Left out (bonds, NPS, other)", f"₹{totals.skipped_value:,.0f}")
    m[3].metric("Total read", f"₹{totals.total:,.0f}")
    st.caption("Check: 'Total read' should equal the total valuation printed on the statement.")

    st.markdown("#### Holdings")
    df = pd.DataFrame(result["holdings"])
    edited = (
        st.data_editor(
            df[["included", "name", "isin", "kind", "variant", "group", "value", "sources", "note"]],
            disabled=["name", "isin", "kind", "variant", "group", "value", "sources", "note"],
            hide_index=True,
            column_config={
                "included": st.column_config.CheckboxColumn("Keep"),
                "sources": st.column_config.TextColumn("From"),
                "note": st.column_config.TextColumn("How it was counted"),
                "value": st.column_config.NumberColumn("Value (₹)", format="%.2f"),
            },
            key="cas_editor",
            use_container_width=True,
        )
        if not df.empty
        else df
    )
    included = (
        {df.iloc[i]["id"] for i in range(len(df)) if bool(edited.iloc[i]["included"])} if len(df) else set()
    )

    resolved: dict[str, str] = {}
    if result["unmatched"]:
        st.markdown("#### Lines that need a match")
        for u in result["unmatched"]:
            opts = [None] + u["candidates"]
            pick = st.selectbox(
                f"{u['raw']} (₹{u['value']:,.0f})",
                opts,
                key=f"un_{u['id']}",
                format_func=lambda c: (
                    "Leave out" if c is None else f"{c['name']} · {c['variant']} ({c['isin']})"
                ),
            )
            if pick:
                resolved[u["id"]] = pick["isin"]
    if result["skipped"]:
        st.caption(
            "Left out of the analysis: "
            + ", ".join(f"{s['kind']} ×{s['count']} (₹{s['value']:,.0f})" for s in result["skipped"])
        )

    values = values_by_isin(result, included, resolved)
    st.markdown("#### Save")
    default_name = (
        f"{'Sample CAS' if result.get('sample') else 'CAS'} {result['statementDate'] or ''}".strip()
    )
    name = st.text_input("Portfolio name", value=default_name, max_chars=60)
    label = prefixed_label(name, client.nickname, date.today())
    st.caption(f"Will be saved as: **{label}**")
    c1, c2 = st.columns(2)
    if c1.button("Analyse this portfolio", disabled=not values, key="cas_analyse"):
        names = {h["isin"]: h["name"] for h in result["holdings"]}
        run_single(f"{label} (not saved)", values, client.nickname, None, extra_names=names, key="cas_report")
    saved = None
    try:
        if c2.button("Save as the client's current portfolio", type="primary", disabled=not values):
            saved = _save_checked("cas_save", label, "current", values, client.id)
        saved = saved or _duplicate_prompt("cas_save")
    except StoreError as exc:
        st.error(str(exc))
    if saved:
        pid, label = saved
        SS["cas_saved"] = pid
        SS.pop("cas_result", None)
        SS.pop("cas_report", None)
        SS["cas_flash"] = (
            f"Saved {len(values)} holdings for {client.nickname} as {label}. Open Analyse to see its report."
        )
        st.rerun()
    if SS.get("cas_report"):
        show_report(SS["cas_report"])


# -- model portfolio ------------------------------------------------------------------------------
KIND_LABELS = {"etf": "ETF", "mutual_fund": "Mutual fund", "stock": "Stock"}


def model_page() -> None:
    st.title("Build a model portfolio")
    client, ok = pick_client("model_client", allow_none=True)
    if not ok:
        return
    picks: dict[str, dict] = SS.setdefault("model_picks", {})
    query = st.text_input("Search funds, ETFs and stocks", placeholder="e.g. Parag Parikh Flexi Cap Direct")
    if len(query.strip()) >= 2:
        try:
            hits = services.prices().search(query)
        except Exception:  # noqa: BLE001
            st.error("Couldn't search the price database.")
            hits = []
        for h in hits[:15]:
            cols = st.columns([6, 2, 1])
            cols[0].write(f"{h.name}  \n`{h.isin}`")
            cols[1].caption(KIND_LABELS.get(h.kind, h.kind))
            if cols[2].button("Add", key=f"add_{h.isin}", disabled=h.isin in picks):
                picks[h.isin] = {"isin": h.isin, "name": h.name, "weight": 0.0}
                st.rerun()
    if SS.get("model_flash"):
        st.success(SS.pop("model_flash"))
    if not picks:
        st.info("Search above and add holdings.")
        return
    st.markdown("#### Weights (%)")
    table = pd.DataFrame(picks.values())
    edited = st.data_editor(
        table,
        hide_index=True,
        disabled=["isin", "name"],
        key="model_editor",
        column_config={
            "weight": st.column_config.NumberColumn("Weight %", min_value=0.0, max_value=100.0, step=0.5)
        },
        use_container_width=True,
    )
    for _, row in edited.iterrows():
        picks[row["isin"]]["weight"] = float(row["weight"] or 0)
    total = sum(p["weight"] for p in picks.values())
    (st.success if abs(total - 100) < 0.01 else st.warning)(f"Total: {total:.2f}% (must be 100%)")
    name = st.text_input("Model name", max_chars=60, key="model_label")
    label = prefixed_label(name, client.nickname if client else None, date.today())
    st.caption(f"Will be saved as: **{label}**")
    c1, c2 = st.columns(2)
    if c1.button("Remove holdings with 0%"):
        for k in [k for k, p in picks.items() if p["weight"] <= 0]:
            picks.pop(k)
        st.rerun()
    if c2.button("Save model portfolio", type="primary"):
        weights = {k: p["weight"] for k, p in picks.items() if p["weight"] > 0}
        if not name.strip():
            st.error("Give the model a name.")
            return
        if abs(total - 100) >= 0.01 or len(weights) != len(picks):
            st.error("Weights must all be above 0% and add up to 100%.")
            return
        try:
            saved = _save_checked("model_save", label, "model", weights, client.id if client else None)
            if saved:
                _model_saved(saved[1])
        except StoreError as exc:
            st.error(str(exc))
    try:
        saved = _duplicate_prompt("model_save")
        if saved:
            _model_saved(saved[1])
    except StoreError as exc:
        st.error(str(exc))


def _model_saved(label: str) -> None:
    SS["model_picks"] = {}
    SS.pop("model_editor", None)
    SS["model_flash"] = f"Model saved: {label}."
    st.rerun()


def _save_checked(key: str, label: str, kind: str, weights: dict[str, float], client_id: str | None):
    """Save, unless this client already has a portfolio of this kind with the same name: then ask
    whether to replace it or keep both. Returns (id, label) once saved, else None."""
    pending = SS.get(f"{key}_dup")
    if pending is None:
        existing = store().same_name(label, kind, client_id)
        if existing is None:
            return store().save(label, kind, weights, client_id), label
        SS[f"{key}_dup"] = {
            "label": label,
            "kind": kind,
            "weights": weights,
            "client_id": client_id,
            "old": existing.id,
        }
        st.rerun()
    return None


def _duplicate_prompt(key: str):
    """The 'Replace it or save as a new copy?' question for a pending save. Returns (id, label)."""
    pending = SS.get(f"{key}_dup")
    if not pending:
        return None
    st.warning(
        f"There's already a portfolio called **{pending['label']}**. Replace it or save as a new copy?"
    )
    c1, c2, c3 = st.columns(3)
    args = (pending["kind"], pending["weights"], pending["client_id"])
    if c1.button("Replace it", type="primary", key=f"{key}_replace"):
        SS.pop(f"{key}_dup")
        return store().replace(pending["old"], pending["label"], *args), pending["label"]
    if c2.button("Save as a new copy", key=f"{key}_copy"):
        SS.pop(f"{key}_dup")
        label = store().copy_name(pending["label"], pending["kind"], pending["client_id"])
        return store().save(label, *args), label
    if c3.button("Cancel", key=f"{key}_cancel"):
        SS.pop(f"{key}_dup")
        st.rerun()
    return None


# -- analysis and the report -----------------------------------------------------------------------
def _names_and_listings(isins: set[str], extra: dict[str, str] | None = None):
    listings = services.prices().names(isins)
    names = {**(extra or {}), **{i: x.name for i, x in listings.items()}}
    return names, listings


def _finish(
    report: Report,
    titles: list[str],
    client: str,
    extra_names: dict | None = None,
    prepared_by: str | None = None,
) -> dict:
    isins = set().union(*(set(a.saved) | set(a.weights) for a in report.portfolios))
    names, listings = _names_and_listings(isins, extra_names)
    rf = services.risk_free()
    ctx = ReportContext(client, titles, names, listings, prepared_by or SS["session"].email, rf.describe())
    return {"report": report, "ctx": ctx, "pdf": build_pdf(report, ctx)}


def _weights(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values())
    return {k: v / total for k, v in values.items()}


def run_single(
    title, holdings, client, portfolio_id, extra_names=None, key="analysis", horizon=DEFAULT_HORIZON
):
    try:
        with st.spinner("Loading prices and simulating…"):
            report = analyse_portfolio(
                _weights(holdings),
                services.prices(),
                label="Portfolio",
                horizon_months=horizon,
                seed=my_seed(),
                risk_free=services.risk_free().rate,
            )
            SS[key] = _finish(report, [title], client, extra_names)
    except AnalysisError as exc:
        SS.pop(key, None)
        st.error(str(exc))
        return
    if portfolio_id:
        a = report.current
        store().record_run(portfolio_id, None, a.simulation, report.prices_as_of, report.engine_version)


def analyse_page() -> None:
    st.title("Analyse a portfolio")
    st.caption("A reality check of one portfolio on its own: a client's current holdings or a model.")
    client, ok = pick_client("an_client")
    if not ok:
        return
    s = store()
    options = [p for p in s.portfolios() if p.client_id in (None, client.id)]
    options.sort(key=lambda p: (p.kind != "current", p.created_at), reverse=False)
    if not options:
        st.info(f"{client.nickname} has no saved portfolio yet. Read a CAS or build a model first.")
        return
    fmt = lambda p: f"{'Current' if p.kind == 'current' else 'Model'} · {p.label}"  # noqa: E731
    pick = st.selectbox("Portfolio", options, format_func=fmt, key="an_pick")
    horizon = st.slider("Main horizon for the fan chart (months)", 1, 60, DEFAULT_HORIZON, key="an_horizon")
    if st.button("Analyse", type="primary", key="an_run"):
        SS["analysis_for"] = (pick.id, horizon)
        run_single(pick.label, s.holdings(pick.id), client.nickname, pick.id, horizon=horizon)
    if SS.get("analysis") and SS.get("analysis_for") == (pick.id, horizon):
        show_report(SS["analysis"])


def compare_page() -> None:
    st.title("Compare a model with a client's portfolio")
    client, ok = pick_client("cmp_client")
    if not ok:
        return
    s = store()
    currents = s.portfolios(kind="current", client_id=client.id)
    models = [p for p in s.portfolios(kind="model") if p.client_id in (None, client.id)]
    if not currents:
        st.info(f"{client.nickname} has no saved portfolio yet. Read a CAS first.")
        return
    if not models:
        st.info("No model portfolios yet. Build one first.")
        return
    fmt = lambda p: p.label  # noqa: E731
    cur = st.selectbox("Client's portfolio", currents, format_func=fmt, key="cmp_cur")
    mod = st.selectbox("Model portfolio", models, format_func=fmt, key="cmp_mod")
    c = st.columns(2)
    horizon = c[0].slider(
        "Main horizon for the fan chart (months)", 1, 60, DEFAULT_HORIZON, key="cmp_horizon"
    )
    worst = c[1].toggle("Verdict on bad case only")
    if st.button("Run comparison", type="primary"):
        cur_w, mod_w = s.holdings(cur.id), s.holdings(mod.id)
        try:
            with st.spinner("Loading prices and simulating…"):
                result = compare_portfolios(
                    cur_w,
                    mod_w,
                    services.prices(),
                    horizon,
                    10_000,
                    my_seed(),
                    services.risk_free().rate,
                    worst_case_only=worst,
                )
                SS["cmp"] = _finish(result, [cur.label, mod.label], client.nickname)
                SS["cmp_for"] = (cur.id, mod.id, horizon, worst)
        except AnalysisError as exc:
            st.error(str(exc))
            return
        s.record_run(mod.id, cur.id, result.model.simulation, result.prices_as_of, result.engine_version)
    if SS.get("cmp") and SS.get("cmp_for") == (cur.id, mod.id, horizon, worst):
        show_report(SS["cmp"])


def _download(data: dict, where: str) -> None:  # where: a unique key suffix
    r = data["report"]
    kind = "comparison" if r.is_comparison else "analysis"
    st.download_button(
        "Download PDF report",
        data["pdf"],
        file_name=f"conifer-{kind}-{r.prices_as_of}.pdf",
        mime="application/pdf",
        type="primary",
        key=f"pdf_{where}",
    )


def _measure_table(report: Report, measures, key: str, meanings: dict[str, str]) -> None:
    rows = rows_for(report, measures)
    if report.is_comparison:
        header = ["Measure", *[a.label for a in report.portfolios]]
        portfolio = [None, 0, 1]
        better = [[False, False, r.winner == 1] for r in rows]
    else:
        header, portfolio, better = ["Measure", "Value"], [None, None], None
    body = [[r.label, *r.values] for r in rows]
    st.markdown(tables.table(header, body, portfolio, better, key, meanings), unsafe_allow_html=True)


def show_report(data: dict, key: str = "report") -> None:
    r: Report = data["report"]
    ctx: ReportContext = data["ctx"]
    terms = glossary(r, ctx.risk_free_text)
    meanings = dict(terms)
    st.divider()
    st.header(TITLE)
    lines = [f"Client: **{ctx.client}**"]
    for a, title in zip(r.portfolios, ctx.titles, strict=True):
        lines.append(f"{a.label if r.is_comparison else 'Portfolio'}: **{title}**")
    st.markdown("  \n".join(lines))
    st.caption(
        f"Prepared by {ctx.prepared_by} · prices as of {r.prices_as_of} · "
        f"history {r.history_start} to {r.history_end} · engine {r.engine_version}"
    )
    _download(data, f"{key}_top")
    if r.is_comparison:
        st.caption("\u2713 and bold mark the figures where the model portfolio does better.")

    st.subheader("1. Components")
    for n_p, (a, title) in enumerate(zip(r.portfolios, ctx.titles, strict=True)):
        if r.is_comparison:
            st.markdown(f"{tables.mark(n_p)}**{a.label}: {html.escape(title)}**", unsafe_allow_html=True)
        left_out = {e.isin: e.reason for e in a.excluded}
        c1, c2 = st.columns([3, 2])
        holdings = pd.DataFrame(
            [
                {
                    "Holding": ctx.names.get(i, i),
                    "Type": asset_type(ctx.listings.get(i), ctx.names.get(i, "")),
                    "Weight": pct(w),
                    "Status": "left out" if i in left_out else "analysed",
                }
                for i, w in sorted(a.saved.items(), key=lambda t: -t[1])
            ]
        )
        c1.dataframe(holdings, hide_index=True, use_container_width=True)
        by_type = split_by_type(a.saved, ctx.listings)
        c1.dataframe(
            pd.DataFrame({"Asset type": list(by_type), "Share": [pct(v) for v in by_type.values()]}),
            hide_index=True,
        )
        alloc = {ctx.names.get(i, i): w for i, w in a.saved.items()}
        c2.plotly_chart(
            charts.donut_ui(alloc, f"{a.label} allocation"),
            use_container_width=True,
            key=f"{key}_donut_{a.label}",
        )

    st.subheader("2. Volatility")
    _measure_table(r, VOLATILITY, key, meanings)
    st.plotly_chart(charts.vol_gauge_ui(r), use_container_width=True, key=f"{key}_gauge")

    st.subheader("3. Other risk and return measures")
    _measure_table(r, OTHER, key, meanings)
    for a in r.portfolios:
        title = (
            f"{a.label}: how the holdings move together"
            if r.is_comparison
            else "How the holdings move together"
        )
        if a.correlation is None:
            if len(a.weights) > 1:
                st.caption(f"{title}: not shown for portfolios with more than 6 analysed holdings.")
            continue
        st.plotly_chart(
            charts.correlation_ui(a.correlation, ctx.names, title),
            use_container_width=True,
            key=f"{key}_corr_{a.label}",
        )
        st.caption(" · ".join(charts.correlation_key(a.correlation, ctx.names)))

    st.subheader("4. Possible future returns")
    st.caption(
        f"From {r.portfolios[0].simulation['simulations']:,} simulations built from real price history. "
        "Total returns over each period, not yearly rates."
    )
    months = list(TABLE_HORIZONS)
    if r.is_comparison:
        header = ["Outcome"] + [f"{a.label} {m} m" for m in months for a in r.portfolios]
        portfolio = [None] + [i for _ in months for i in range(len(r.portfolios))]
        body, better = [], []
        for label, _ in PERCENTILE_ROWS:
            vals, hits = [label], [False]
            for m in months:
                rr = rows_for(r, [x for x in return_measures(m) if x.label.startswith(label + " (")])[0]
                vals += rr.values
                hits += [False, rr.winner == 1]
            body.append(vals)
            better.append(hits)
    else:
        header = ["Outcome"] + [f"{m} months" for m in months]
        portfolio, better = [None] * len(header), None
        body = [
            [label] + [pct(r.current.horizons[m][label], True) for m in months]
            for label, _ in PERCENTILE_ROWS
        ]
    st.markdown(tables.table(header, body, portfolio, better, key, meanings), unsafe_allow_html=True)
    st.markdown(f"##### At a glance ({r.horizon_months} months)")
    for col, (n, (label, shown, best)) in zip(st.columns(4), enumerate(at_a_glance(r)), strict=True):
        with col.container(border=True, key=f"card_glance_{key}_{n}"):
            lines = "<br>".join(
                "<span style='white-space:nowrap'>"
                + (f"{tables.mark(i)}{html.escape(a.label)}: " if r.is_comparison else "")
                + f"<strong>{v}</strong>"
                + ("&nbsp;\u2713" if best == i else "")
                + "</span>"
                for i, (a, v) in enumerate(zip(r.portfolios, shown, strict=True))
            )
            st.markdown(
                f"<div class='cw-glance-row'><small>{tables.metric_link(label, key, meanings)}</small>"
                f"<br>{lines}</div>",
                unsafe_allow_html=True,
            )
    if r.is_comparison:
        st.markdown(f"##### Possible returns over {r.horizon_months} months, side by side")
        st.caption("Both charts in each row use the same scale, so they can be compared directly.")
    for chart, name in ((charts.fan_ui, "fan"), (charts.histogram_ui, "hist")):
        cols = st.columns(len(r.portfolios))
        for i, col in enumerate(cols):
            col.plotly_chart(chart(r, i), use_container_width=True, key=f"{key}_{name}_{i}")
    st.plotly_chart(charts.bars_ui(r), use_container_width=True, key=f"{key}_bars")

    n = 5
    if r.is_comparison:
        st.subheader("5. Comparison")
        st.info(r.sentence)
        if r.better_on:
            st.markdown("Where the model does better: " + ", ".join(r.better_on) + ".")
        if r.worse_on:
            st.markdown("Where the current portfolio does better: " + ", ".join(r.worse_on) + ".")
        n = 6
    notes = data_notes(r, ctx.names)
    if notes:
        st.subheader(f"{n}. Data notes")
        st.markdown("\n".join(f"- {x}" for x in notes))
        n += 1
    st.subheader(f"{n}. What these measures mean")
    st.markdown(tables.glossary_html(terms, key), unsafe_allow_html=True)
    components.html(tables.GLOSSARY_JS, height=0)
    _download(data, f"{key}_bottom")
    st.caption(DISCLAIMER)


PAGE_ICONS = {
    "Clients": ":material/group:",
    "Read a CAS": ":material/upload_file:",
    "Model portfolio": ":material/tune:",
    "Analyse": ":material/insights:",
    "Compare": ":material/compare_arrows:",
}


# -- routing --------------------------------------------------------------------------------------
if not keep_session_alive():
    landing_page()
else:
    PAGES = {
        "Clients": clients_page,
        "Read a CAS": cas_page,
        "Model portfolio": model_page,
        "Analyse": analyse_page,
        "Compare": compare_page,
    }
    with st.sidebar:
        st.markdown(theme.BRAND, unsafe_allow_html=True)
        choice = st.radio(
            "Page",
            list(PAGES),
            key="page",
            label_visibility="collapsed",
            format_func=lambda p: f"{PAGE_ICONS[p]} {p}",
            width="stretch",
        )
        with st.container(key="side_foot"):
            st.caption(f"Logged in as {SS['session'].email}")
            if st.button("Log out", icon=":material/logout:", use_container_width=True):
                log_out("You're logged out.")
                st.rerun()
    idle_watch()
    PAGES[choice]()
