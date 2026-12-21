"""Conifer test harness (Streamlit). Run from the repo root:  streamlit run harness/app.py

Advisers log in with an emailed code, keep clients by nickname, read a client's CAS into a saved
portfolio, build model portfolios and compare them, and download the comparison as a PDF.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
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

from conifer_harness import services  # noqa: E402
from conifer_harness.analysis import AnalysisError, compare_portfolios  # noqa: E402
from conifer_harness.cas_flow import read_statement, summarise, values_by_isin  # noqa: E402
from conifer_harness.report import DISCLAIMER, build_pdf  # noqa: E402
from conifer_harness.store import StoreError  # noqa: E402
from conifer_harness.supa import AuthError  # noqa: E402

RESEND_COOLDOWN = 60
SS = st.session_state

st.set_page_config(page_title="Conifer test harness", page_icon="🌲", layout="wide")


# -- session --------------------------------------------------------------------------------------
def log_out(message: str | None = None) -> None:
    session = SS.get("session")
    if session:
        services.auth().sign_out(session)
    for key in list(SS.keys()):
        del SS[key]
    if message:
        SS["flash"] = message


def keep_session_alive() -> bool:
    """True if a user is logged in after enforcing the idle timeout and refreshing the token."""
    session = SS.get("session")
    if not session:
        return False
    now = time.time()
    if now - SS.get("last_active", now) > services.idle_timeout_seconds():
        log_out("You were logged out after a period of inactivity.")
        return False
    SS["last_active"] = now
    if session.expiring():
        try:
            SS["session"] = services.auth().refresh(session)
        except AuthError as exc:
            log_out(str(exc))
            return False
    return True


def store():
    return services.store(SS["session"])


# -- login ----------------------------------------------------------------------------------------
def login_page() -> None:
    st.title("Log in to Conifer")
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
            SS["session"], SS["last_active"] = session, time.time()
            st.rerun()


# -- clients --------------------------------------------------------------------------------------
def clients_page() -> None:
    st.title("Clients")
    st.caption("Clients are kept by nickname only. Don't enter real names, PAN, email or phone numbers.")
    with st.form("add_client", clear_on_submit=True):
        nickname = st.text_input("New client nickname", max_chars=40)
        if st.form_submit_button("Add client"):
            try:
                store().add_client(nickname)
                st.success(f"Added {nickname.strip()}.")
            except StoreError as exc:
                st.error(str(exc))
    clients = store().clients()
    if not clients:
        st.info("No clients yet.")
        return
    portfolios = store().portfolios()
    for c in clients:
        mine = [p for p in portfolios if p.client_id == c.id]
        with st.expander(f"{c.nickname} · {len(mine)} saved portfolio(s)"):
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


def pick_client(key: str, allow_none: bool = False):
    clients = store().clients()
    options = ([None] if allow_none else []) + clients
    if not options:
        st.warning("Add a client on the Clients page first.")
        return None, False
    choice = st.selectbox(
        "Client",
        options,
        key=key,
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
    with st.form("cas_form"):
        file = st.file_uploader("CAS PDF (CAMS, KFintech, NSDL or CDSL)", type=["pdf"])
        password = st.text_input(
            "PDF password",
            type="password",
            help="CAMS/KFintech: the password you chose. NSDL/CDSL: your PAN in capitals.",
        )
        submitted = st.form_submit_button("Read statement", type="primary")
    if submitted:
        if not file:
            st.error("Choose a PDF first.")
        else:
            try:
                with st.spinner("Reading the statement…"):
                    SS["cas_result"] = read_statement(file.getvalue(), password)
                SS.pop("cas_saved", None)
            except ValueError as exc:
                SS.pop("cas_result", None)
                st.error(str(exc))
            finally:
                del password
    result = SS.get("cas_result")
    if not result:
        return

    totals = summarise(result)
    st.subheader(f"{result['source']} statement, values as of {result['statementDate'] or 'unknown date'}")
    for w in result["warnings"]:
        st.warning(w)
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
            df[["included", "name", "isin", "kind", "variant", "group", "value"]],
            disabled=["name", "isin", "kind", "variant", "group", "value"],
            hide_index=True,
            column_config={
                "included": st.column_config.CheckboxColumn("Keep"),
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
    label = st.text_input(
        "Portfolio name", value=f"CAS {result['statementDate'] or ''}".strip(), max_chars=80
    )
    if st.button("Save as the client's current portfolio", type="primary", disabled=not values):
        try:
            pid = store().save(label, "current", values, client.id)
            SS["cas_saved"] = pid
            SS.pop("cas_result", None)
            st.success(f"Saved {len(values)} holdings for {client.nickname}.")
        except StoreError as exc:
            st.error(str(exc))


# -- model portfolio ------------------------------------------------------------------------------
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
            cols[1].caption(h.kind.replace("_", " "))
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
    label = st.text_input("Model name", max_chars=80, key="model_label")
    c1, c2 = st.columns(2)
    if c1.button("Remove holdings with 0%"):
        for k in [k for k, p in picks.items() if p["weight"] <= 0]:
            picks.pop(k)
        st.rerun()
    if c2.button("Save model portfolio", type="primary"):
        weights = {k: p["weight"] for k, p in picks.items() if p["weight"] > 0}
        if abs(total - 100) >= 0.01 or len(weights) != len(picks):
            st.error("Weights must all be above 0% and add up to 100%.")
            return
        try:
            store().save(label, "model", weights, client.id if client else None)
            SS["model_picks"] = {}
            SS.pop("model_editor", None)
            SS["model_flash"] = f"Model saved: {label.strip()}."
            st.rerun()
        except StoreError as exc:
            st.error(str(exc))


# -- compare --------------------------------------------------------------------------------------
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
    fmt = lambda p: f"{p.label} ({p.created_at[:10]})"  # noqa: E731
    cur = st.selectbox("Client's portfolio", currents, format_func=fmt, key="cmp_cur")
    mod = st.selectbox("Model portfolio", models, format_func=fmt, key="cmp_mod")
    c = st.columns(4)
    horizon = c[0].slider("Horizon (months)", 1, 60, 12)
    sims = c[1].selectbox("Simulations", [2_000, 10_000, 20_000], index=1, key="cmp_sims")
    seed_text = c[2].text_input("Seed (blank = new)", "", key="cmp_seed")
    worst = c[3].toggle("Verdict on bad case only")
    if st.button("Run comparison", type="primary"):
        seed = int(seed_text) if seed_text.strip().isdigit() else None
        cur_w, mod_w = s.holdings(cur.id), s.holdings(mod.id)
        try:
            with st.spinner("Loading prices and simulating…"):
                result = compare_portfolios(
                    cur_w,
                    mod_w,
                    services.prices(),
                    horizon,
                    sims,
                    seed,
                    services.risk_free_rate(),
                    worst_case_only=worst,
                )
        except AnalysisError as exc:
            st.error(str(exc))
            return
        s.record_run(mod.id, cur.id, result.model.simulation, result.prices_as_of, result.engine_version)
        names = {i: x.name for i, x in services.prices().names(set(cur_w) | set(mod_w)).items()}
        SS["cmp"] = {
            "result": result,
            "cur": cur,
            "mod": mod,
            "cur_w": cur_w,
            "mod_w": mod_w,
            "names": names,
            "client": client.nickname,
        }
    data = SS.get("cmp")
    if not data or data["cur"].id != cur.id or data["mod"].id != mod.id:
        return
    show_comparison(data)


def show_comparison(data: dict) -> None:
    r = data["result"]
    st.subheader("Verdict")
    st.info(r.sentence)
    st.caption(
        f"Prices as of {r.prices_as_of} · history {r.history_start} to {r.history_end} · "
        f"seed {r.seed} · engine {r.engine_version}"
    )
    rows = []
    for label, f in [
        ("Spread", lambda a: f"{a.diversification['spread']:.0f}"),
        ("Independence", lambda a: f"{a.diversification['independence']:.0f}"),
        ("Offset", lambda a: f"{a.diversification['offset']:.0f}"),
        (f"10th percentile ({r.horizon_months} m)", lambda a: f"{a.simulation['p10']:+.1%}"),
        (f"50th percentile ({r.horizon_months} m)", lambda a: f"{a.simulation['p50']:+.1%}"),
        (f"90th percentile ({r.horizon_months} m)", lambda a: f"{a.simulation['p90']:+.1%}"),
        ("Annual volatility", lambda a: f"{a.annual_volatility:.1%}"),
        ("Largest past fall", lambda a: f"{a.max_drawdown:.1%}"),
        ("Historical Sharpe", lambda a: f"{a.historical_sharpe:.2f}"),
        ("Projected Sharpe", lambda a: f"{a.projected_sharpe:.2f}"),
        ("Share analysed", lambda a: f"{a.coverage:.1%}"),
    ]:
        rows.append({"Measure": label, "Current": f(r.current), "Model": f(r.model)})
    st.table(pd.DataFrame(rows).set_index("Measure"))
    for title, a in (("Current", r.current), ("Model", r.model)):
        for e in a.excluded:
            st.warning(f"{title}: {data['names'].get(e.isin, e.isin)} ({e.weight:.1%}) left out: {e.reason}")
        for w in a.warnings:
            st.caption(f"{title}: {w}")
    pdf = build_pdf(
        r,
        client=data["client"],
        current_label=data["cur"].label,
        model_label=data["mod"].label,
        current_saved=data["cur_w"],
        model_saved=data["mod_w"],
        names=data["names"],
        prepared_by=SS["session"].email,
    )
    st.download_button(
        "Download PDF report",
        pdf,
        file_name=f"conifer-comparison-{r.prices_as_of}.pdf",
        mime="application/pdf",
        type="primary",
    )
    st.caption(DISCLAIMER)


# -- routing --------------------------------------------------------------------------------------
if not keep_session_alive():
    login_page()
else:
    PAGES = {
        "Clients": clients_page,
        "Read a CAS": cas_page,
        "Model portfolio": model_page,
        "Compare": compare_page,
    }
    with st.sidebar:
        st.write(f"Logged in as **{SS['session'].email}**")
        choice = st.radio("Page", list(PAGES), key="page")
        if st.button("Log out"):
            log_out("You're logged out.")
            st.rerun()
    PAGES[choice]()
