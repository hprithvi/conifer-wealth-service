"""Reading your statements: upload, confirm the holdings, then save them or just look at the report.
Also the walkthrough on a made-up statement, which saves nothing.

The unsaved work lives in SS["intake"]; nothing reaches the database before Save.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from conifer_harness import landing
from conifer_harness.cas_flow import read_statements, summarise, values_by_isin
from conifer_harness.investor import models, state
from conifer_harness.investor.report_view import Source, compare_panel, report_panel
from conifer_harness.investor.state import SS, go, md
from conifer_harness.sample_cas import SAMPLE_BANNER, read_sample
from conifer_harness.store import StoreError

CAS_IMAGE_DIR = Path(__file__).parents[2] / "static" / "cas"
KIND_LABELS = {"etf": "ETF", "mutual_fund": "Mutual fund", "stock": "Stock"}
SAMPLE_MODEL_SEED = 11
READ_ONLY = ["name", "isin", "kind", "variant", "group", "value", "sources", "note"]


def start() -> None:
    """Button callback: begin with an empty upload page."""
    SS["uploads"] = SS.get("uploads", 0) + 1  # a fresh uploader, not the last files
    go("statement")
    SS["intake"] = {"v": 0}


def start_sample() -> None:
    go("statement")
    SS["intake"] = {"v": 0, "sample": True}
    _read(SS["intake"], read_sample())


def _read(it: dict, result: dict) -> None:
    it.update(result=result, kept=None, picks={})


def discard() -> None:
    """Back to the portfolio, dropping the statement."""
    SS.pop("intake", None)
    go("home")


def statement_page() -> None:
    it = SS.get("intake")
    if not it:
        go("home")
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


def upload_page(it: dict) -> None:
    st.button("Back", key="intake_back", icon=":material/arrow_back:", type="tertiary", on_click=discard)
    st.title("Add your statement")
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
            help="CAMS/KFintech: the password you chose. NSDL/CDSL: your PAN in capitals.",
        )
        for i, f in enumerate(files or [])
    ]
    st.caption(
        "The PDF and its password stay in memory while it's read; neither is saved or logged. "
        "Only the holdings and their weights are kept, and only if you save them."
    )
    read = st.button("Read statements", type="primary", key="cas_read")
    with st.expander("How to get a CAS"):
        cas_guide()
    try:
        if read:
            with st.spinner("Reading the statements\u2026"):
                result = read_statements(
                    [(f.name, f.getvalue(), pw) for f, pw in zip(files or [], passwords, strict=True)]
                )
            _read(it, result)
            st.rerun()
    except ValueError as exc:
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
    """The lines the reader couldn't match, with the investor's choice for each."""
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
              icon=":material/arrow_back:", type="tertiary", on_click=discard)  # fmt: skip
    st.title("Confirm the holdings")
    noun = "statements" if len(result.get("statements", [])) > 1 else "statement"
    st.markdown(f"{result['source']} {noun}, values as of {result['statementDate'] or 'unknown date'}")
    if sample:
        st.info(f"{SAMPLE_BANNER} Nothing in this walkthrough is saved.", icon=":material/science:")
    for w in result["warnings"]:
        st.warning(w)
    _totals(result)
    picks = _matches(it)
    kept = _holdings(it)
    values = values_by_isin(result, kept, picks)

    st.subheader("4. See the report")
    it["live"] = {"kept": kept, "picks": picks}
    it["values"] = values
    if not values:
        st.warning("Keep at least one holding to see a report.")
    if sample:
        st.button("See the report", type="primary", key="cas_analyse", disabled=not values,
                  on_click=go, args=("unsaved",))  # fmt: skip
        return
    saved = state.my_portfolio()
    if saved:
        st.caption("Saving replaces the portfolio you saved before. Conifer keeps one at a time.")
    else:
        st.caption("Saving keeps each holding's ISIN and percentage weight, and nothing else from the CAS.")
    buttons = st.container(horizontal=True)
    save = buttons.button("Save and see report", type="primary", key="cas_save", disabled=not values)
    buttons.button("See report without saving", key="cas_analyse", disabled=not values,
                   on_click=go, args=("unsaved",))  # fmt: skip
    if not save:
        return
    try:
        state.save_mine(_label(result), values)
    except StoreError as exc:
        st.error(str(exc))
        return
    SS.pop("intake", None)
    SS["keep_tab_mine"] = "Report"
    state.flash(f"Saved {state.count(len(values), 'holding')}.")
    go("home")
    st.rerun()


def _label(result: dict) -> str:
    """The portfolio's name on its report, such as 'Statement of 2026-11-30'."""
    return f"Statement of {result['statementDate'] or date.today().isoformat()}"


# -- the report before saving ----------------------------------------------------------------------
def sample_model() -> Source:
    weights = landing.random_portfolio(np.random.default_rng(SAMPLE_MODEL_SEED))
    return Source("Sample model (randomly generated)", weights)


def unsaved_page() -> None:
    it = SS.get("intake")
    if not it or not it.get("values"):
        go("home")
        st.rerun()
    sample = it.get("sample")
    st.button("Back to the holdings", key="unsaved_back", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("statement",))  # fmt: skip
    st.title("Sample report" if sample else "Not saved yet")
    if sample:
        st.info(f"{SAMPLE_BANNER} Nothing here is saved.", icon=":material/science:")
        st.button("Add my statement", type="primary", key="sample_done", on_click=start)
    else:
        st.caption("Go back to the holdings to save this portfolio.")
    names = {h["isin"]: h["name"] for h in it["result"]["holdings"]}
    for u in it["result"]["unmatched"]:
        names.update({c["isin"]: c["name"] for c in u["candidates"]})
    title = "Sample statement" if sample else f"{_label(it['result'])} (not saved)"
    source = Source(title, it["values"], names=names)
    report, compare = st.tabs(["Report", "Compare with a model"], key="keep_tab_unsaved", on_change="rerun")
    if report.open:
        with report:
            report_panel(source, "unsaved")
    if compare.open:
        with compare:
            if sample:
                choices, load = {"sample": "Sample model"}, lambda _: sample_model()
            else:
                choices, load = {p.id: p.label for p in state.my_models()}, models.model_source
            if not choices:
                st.info("No models yet. Build one on the Models page.")
            else:
                compare_panel(source, choices, load, "unsaved")
