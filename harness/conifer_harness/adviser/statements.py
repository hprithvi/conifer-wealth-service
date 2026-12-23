"""Reading statements for a new or existing client: upload, confirm the holdings, then save them or
just look at the report. Also the walkthrough on a made-up statement, which saves nothing.

The unsaved work lives in SS["intake"]; nothing reaches the database before Save.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from conifer_harness import landing
from conifer_harness.adviser import state
from conifer_harness.adviser.report_view import Source, compare_panel, report_panel
from conifer_harness.adviser.state import SS, go, md, store
from conifer_harness.cas_flow import read_statements, summarise, values_by_isin
from conifer_harness.sample_cas import SAMPLE_BANNER, read_sample
from conifer_harness.store import (
    Client,
    StoreError,
    check_label,
    check_nickname,
    prefixed_label,
    round_weights,
)

CAS_IMAGE_DIR = Path(__file__).parents[2] / "static" / "cas"
KIND_LABELS = {"etf": "ETF", "mutual_fund": "Mutual fund", "stock": "Stock"}
SAMPLE_MODEL_SEED = 11
READ_ONLY = ["name", "isin", "kind", "variant", "group", "value", "sources", "note"]


def start(client: Client | None = None) -> None:
    """Button callback: begin with an empty upload page, for a new client or an existing one."""
    SS["uploads"] = SS.get("uploads", 0) + 1  # a fresh uploader, not the last client's files
    go("statement")
    SS["intake"] = {
        "client_id": client.id if client else None,
        "nickname": client.nickname if client else "",
        "v": 0,
    }


def start_sample() -> None:
    go("statement")
    SS["intake"] = {"client_id": None, "nickname": landing.SAMPLE_CLIENT, "v": 0, "sample": True}
    _read(SS["intake"], read_sample())


def _read(it: dict, result: dict) -> None:
    default = f"CAS {result['statementDate'] or ''}".strip()
    it.update(result=result, kept=None, picks={}, name=default)


def discard() -> None:
    SS.pop("intake", None)
    go("clients")


def leave(it: dict) -> None:
    """Back to where the statement was started from, dropping it."""
    SS.pop("intake", None)
    if it["client_id"]:
        go("client", id=it["client_id"])
    else:
        go("clients")


def statement_page() -> None:
    it = SS.get("intake")
    if not it:
        go("clients")
        st.rerun()
    if it.get("result"):
        confirm_page(it)
    else:
        upload_page(it)


# -- upload ---------------------------------------------------------------------------------------
def cas_guide() -> None:
    st.markdown(landing.CAS_COVERAGE)
    for tab, (title, (url, steps)) in zip(
        st.tabs(list(landing.CAS_STEPS)), landing.CAS_STEPS.items(), strict=True
    ):
        with tab:
            done = 0
            for name, caption, upto in landing.CAS_IMAGES.get(title, []):
                text_col, img_col = st.columns([2, 3])
                for k in range(done, upto):
                    text_col.markdown(f"**{k + 1}.** {steps[k]}")
                img_col.image(str(CAS_IMAGE_DIR / name), caption=caption)
                done = upto
            for k in range(done, len(steps)):
                st.markdown(f"**{k + 1}.** {steps[k]}")
            st.markdown(f"[Open the official page]({url})")


def _new_nickname(text: str) -> str:
    nickname = check_nickname(text)
    if any(c.nickname == nickname for c in store().clients()):
        raise StoreError(f"You already have a client called {nickname}.")
    return nickname


def upload_page(it: dict) -> None:
    new = it["client_id"] is None
    st.button("Back", key="intake_back", icon=":material/arrow_back:", type="tertiary",
              on_click=leave, args=(it,))  # fmt: skip
    st.title("New client" if new else f"Add a statement for {md(it['nickname'])}")
    typed = it["nickname"]
    if new:
        typed = st.text_input(
            "Client nickname",
            value=it["nickname"],
            max_chars=40,
            key=f"intake_nickname_{it['v']}",
            help="Only you see it. Don't use a real name, PAN, email address or phone number.",
        )
        it["live"] = {"nickname": typed}
    st.markdown(
        "Add the **CAMS+KFintech** statement (mutual fund folios) and the **NSDL or CDSL** statement "
        "(stocks, ETFs, funds in demat) together for the whole portfolio. Up to 3 statements."
    )
    files = st.file_uploader(
        "CAS PDFs (CAMS, KFintech, NSDL or CDSL)",
        type=["pdf"],
        accept_multiple_files=True,
        key=f"cas_files_{SS.get('uploads', 0)}",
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
    st.caption(
        "The PDF and its password stay in memory while it's read; neither is saved or logged. "
        "Only the holdings and their weights are kept, and only if you save them."
    )
    buttons = st.container(horizontal=True)
    read = buttons.button("Read statements", type="primary", key="cas_read")
    skip = new and buttons.button("Skip the statement for now", key="intake_skip")
    with st.expander("How to get a CAS"):
        cas_guide()
    try:
        if skip:
            client = store().add_client(typed)
            SS.pop("intake", None)
            state.flash(f"Added {md(client.nickname)}.")
            go("client", id=client.id)
            st.rerun()
        if read:
            nickname = _new_nickname(typed) if new else typed
            with st.spinner("Reading the statements\u2026"):
                result = read_statements(
                    [(f.name, f.getvalue(), pw) for f, pw in zip(files or [], passwords, strict=True)]
                )
            it.pop("live", None)
            it["nickname"] = nickname
            _read(it, result)
            st.rerun()
    except (StoreError, ValueError) as exc:
        st.error(str(exc))
    finally:
        del passwords


# -- confirm --------------------------------------------------------------------------------------
def _totals(result: dict) -> None:
    totals = summarise(result)
    many = len(result.get("statements", [])) > 1
    st.subheader("1. Check the total")
    m = st.columns(4)
    m[0].metric("Total read", f"\u20b9{totals.total:,.0f}")
    m[1].metric("Matched", f"\u20b9{totals.matched_value:,.0f}")
    m[2].metric("Needs a match", f"\u20b9{totals.unmatched_value:,.0f}")
    m[3].metric("Left out (bonds, NPS, other)", f"\u20b9{totals.skipped_value:,.0f}")
    if many:
        st.caption(
            "Compare each value below with the total valuation printed on that statement. A fund folio in "
            "both a CAMS and an NSDL/CDSL statement is counted once, from CAMS, so the total read can be "
            "lower than the values added up."
        )
        st.dataframe(
            pd.DataFrame(result["statements"]).rename(
                columns={
                    "source": "Statement",
                    "date": "As of",
                    "holdings": "Holdings",
                    "value": "Value (\u20b9)",
                }
            ),
            hide_index=True,
            column_config={"Value (\u20b9)": st.column_config.NumberColumn(format="%.0f")},
        )
    else:
        st.caption("'Total read' should equal the total valuation printed on the statement.")
    if result["skipped"]:
        st.caption(
            "Left out of the analysis: "
            + ", ".join(
                f"{s['kind']} \u00d7{s['count']} (\u20b9{s['value']:,.0f})" for s in result["skipped"]
            )
        )


def _matches(it: dict) -> dict[str, dict]:
    """The lines the reader couldn't match, with the adviser's choice for each."""
    picks = {}
    unmatched = it["result"]["unmatched"]
    st.subheader("2. Lines that need a match")
    if not unmatched:
        st.caption("None. Every line was matched to a fund, ETF or stock.")
    for u in unmatched:
        opts = [None] + u["candidates"]
        chosen = it["picks"].get(u["id"])
        at = next((i for i, c in enumerate(opts) if c and c["isin"] == chosen), 0)
        pick = st.selectbox(
            f"{md(u['raw'])} (\u20b9{u['value']:,.0f})",
            opts,
            index=at,
            key=f"un_{u['id']}_{it['v']}",
            format_func=lambda c: (
                "Leave out" if c is None else f"{c['name']} \u00b7 {c['variant']} ({c['isin']})"
            ),
        )
        if pick:
            picks[u["id"]] = pick["isin"]
    return picks


def _holdings(it: dict) -> set[str]:
    """The full table. Returns the ids of the lines kept."""
    st.subheader("3. Keep or leave out")
    df = pd.DataFrame(it["result"]["holdings"])
    if df.empty:
        st.caption("No matched holdings.")
        return set()
    if it["kept"] is not None:
        df["included"] = df["id"].isin(it["kept"])
    df["kind"] = df["kind"].map(lambda k: KIND_LABELS.get(k, k))
    st.caption("Untick anything you don't want in the portfolio.")
    edited = st.data_editor(
        df[["included", *READ_ONLY]],
        disabled=READ_ONLY,
        hide_index=True,
        column_config={
            "included": st.column_config.CheckboxColumn("Keep"),
            "name": "Holding",
            "isin": "ISIN",
            "kind": "Type",
            "variant": "Plan",
            "group": "Category",
            "sources": st.column_config.TextColumn("From"),
            "note": st.column_config.TextColumn("How it was counted"),
            "value": st.column_config.NumberColumn("Value (\u20b9)", format="%.2f"),
        },
        key=f"cas_editor_{it['v']}",
        width="stretch",
    )
    return {i for i, keep in zip(df["id"], edited["included"], strict=True) if bool(keep)}


def confirm_page(it: dict) -> None:
    result, sample = it["result"], it.get("sample")
    st.button("Start again" if not sample else "Leave the sample", key="intake_back",
              icon=":material/arrow_back:", type="tertiary", on_click=leave, args=(it,))  # fmt: skip
    st.title("Confirm the holdings")
    noun = "statements" if len(result.get("statements", [])) > 1 else "statement"
    st.markdown(
        f"**{md(it['nickname'])}** \u00b7 {result['source']} {noun}, values as of "
        f"{result['statementDate'] or 'unknown date'}"
    )
    if sample:
        st.info(f"{SAMPLE_BANNER} Nothing in this walkthrough is saved.", icon=":material/science:")
    for w in result["warnings"]:
        st.warning(w)
    _totals(result)
    picks = _matches(it)
    kept = _holdings(it)
    values = values_by_isin(result, kept, picks)

    st.subheader("4. See the report")
    name = it["name"]
    if not sample:
        name = st.text_input("Portfolio name", value=name, max_chars=60, key=f"intake_name_{it['v']}")
    it["live"] = {"kept": kept, "picks": picks, "name": name}
    label = prefixed_label(name, it["nickname"], date.today())
    it["values"], it["label"] = values, label
    if not values:
        st.warning("Keep at least one holding to see a report.")
    if sample:
        st.button("See the report", type="primary", key="cas_analyse", disabled=not values,
                  on_click=go, args=("unsaved",))  # fmt: skip
        return
    st.caption(f"Will be saved as: **{md(label)}**")
    buttons = st.container(horizontal=True)
    save = buttons.button("Save and see report", type="primary", key="cas_save", disabled=not values)
    buttons.button("See report without saving", key="cas_analyse", disabled=not values,
                   on_click=go, args=("unsaved",))  # fmt: skip
    try:
        saved = _save(it, label, values) if save else None
        saved = saved or state.duplicate_prompt("cas_save")
    except StoreError as exc:
        st.error(str(exc))
        return
    if saved:
        pid, client_id = saved[0], it["client_id"]
        SS.pop("intake", None)
        SS[f"keep_pick_{client_id}"] = pid
        SS[f"keep_tab_{client_id}"] = "Report"
        state.flash(f"Saved {state.count(len(values), 'holding')} as {md(saved[1])}.")
        go("client", id=client_id)
        st.rerun()


def _save(it: dict, label: str, values: dict[str, float]):
    if it["client_id"] is None:
        # Check the portfolio first, so a refusal doesn't leave a client with nothing in it.
        check_label(label)
        round_weights(values)
        it["client_id"] = store().add_client(it["nickname"]).id
    return state.save_checked("cas_save", label, "current", values, it["client_id"])


# -- the report before saving ----------------------------------------------------------------------
def sample_model() -> Source:
    weights = landing.random_portfolio(np.random.default_rng(SAMPLE_MODEL_SEED))
    return Source("Sample model (randomly generated)", weights)


def unsaved_page() -> None:
    from conifer_harness.adviser.client_page import model_source, models_for

    it = SS.get("intake")
    if not it or not it.get("values"):
        go("clients")
        st.rerun()
    sample = it.get("sample")
    st.button("Back to the holdings", key="unsaved_back", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("statement",))  # fmt: skip
    st.title("Sample report" if sample else f"{md(it['nickname'])}: not saved yet")
    if sample:
        st.info(f"{SAMPLE_BANNER} Nothing here is saved.", icon=":material/science:")
        st.button("Add your first client" if not store().clients() else "New client", type="primary",
                  key="sample_done", on_click=start)  # fmt: skip
    else:
        st.caption("Go back to the holdings to save this portfolio.")
    names = {h["isin"]: h["name"] for h in it["result"]["holdings"]}
    for u in it["result"]["unmatched"]:
        names.update({c["isin"]: c["name"] for c in u["candidates"]})
    source = Source(f"{it['label']} (not saved)", it["values"], names=names)
    report, compare = st.tabs(["Report", "Compare with a model"], key="keep_tab_unsaved", on_change="rerun")
    if report.open:
        with report:
            report_panel(source, it["nickname"], "unsaved")
    if compare.open:
        with compare:
            if sample:
                models, load = {"sample": "Sample model"}, lambda _: sample_model()
            else:
                models = models_for(store().portfolios(kind="model"), it["client_id"], it["nickname"])
                load = model_source
            if not models:
                st.info("No model portfolios yet. Build one on the Models page.")
            else:
                compare_panel(source, models, load, it["nickname"], "unsaved")
