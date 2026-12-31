"""My portfolio: its report, a comparison with a model, and what it holds. Or a first-visit welcome."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import streamlit as st

from conifer_harness import services
from conifer_harness.classify import asset_type
from conifer_harness.investor import models, state, statements
from conifer_harness.investor.report_view import Source, compare_panel, report_panel
from conifer_harness.investor.state import SS, go
from conifer_harness.measures import pct
from conifer_harness.store import Portfolio

TABS = ["Report", "Compare with a model", "Holdings"]
TAB_KEY = "keep_tab_mine"


def _saved(p: Portfolio) -> date:
    return date.fromisoformat(p.created_at[:10])  # the database's date, in UTC


def saved_on(p: Portfolio) -> str:
    day = _saved(p)
    return f"{day.day} {day:%b %Y}"


def saved_ago(p: Portfolio, today: date | None = None) -> str:
    days = ((today or datetime.now(UTC).date()) - _saved(p)).days
    if days <= 0:
        return "saved today"
    return "saved yesterday" if days == 1 else f"saved {days} days ago"


def _unsaved() -> None:
    it = SS.get("intake")
    if not it or not it.get("result") or it.get("sample"):
        return
    with st.container(border=True, key="unsaved_work"):
        st.markdown("**You have a statement you haven't saved.** Starting another one replaces it.")
        row = st.container(horizontal=True)
        row.button("Continue", key="unsaved_continue", on_click=go, args=("statement",))
        row.button("Discard", key="unsaved_discard", type="tertiary", on_click=statements.discard)


def _welcome() -> None:
    st.markdown(
        "Upload your statement to see which holdings move together, which held your returns back, and the "
        "range of outcomes past prices point to. Or try a made-up one first."
    )
    row = st.container(horizontal=True)
    row.button("Add my statement", type="primary", key="add_statement", on_click=statements.start)
    row.button("Try it with a sample statement", key="cas_sample", on_click=statements.start_sample)
    st.caption("The sample shows every step, and nothing is saved.")


def _delete(saved: Portfolio) -> None:
    if state.confirm_delete(
        "portfolio",
        saved.id,
        "**Delete your portfolio?** Its holdings and the record of its runs go too. It can't be undone. Any "
        "models you built stay until you delete them on the Models page.",
        "Delete my portfolio",
    ):
        state.delete_mine()
        state.flash("Your portfolio was deleted.")
        st.rerun()


def home_page() -> None:
    saved = state.my_portfolio()
    top = st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
    top.title("My portfolio", width="content")
    if saved:
        with top.container(horizontal=True, width="content"):
            st.button("Update with a new statement", key="add_statement", on_click=statements.start)
            st.button("Delete", key="delete_mine", type="tertiary", on_click=state.ask,
                      args=("portfolio", saved.id))  # fmt: skip
    state.show_flash()
    _unsaved()
    if not saved:
        _welcome()
        return
    _delete(saved)
    st.caption(f"{state.count(saved.size or 0, 'holding')}, {saved_ago(saved)} ({saved_on(saved)})")
    source = Source(saved.label, state.weights(saved.id), saved.id)
    report, compare, holdings = st.tabs(TABS, key=TAB_KEY, on_change="rerun")
    if report.open:
        with report:
            report_panel(source, "mine")
    if compare.open:
        with compare:
            choices = {p.id: p.label for p in state.my_models()}
            if choices:
                compare_panel(source, choices, models.model_source, "mine")
            else:
                st.info("No models yet. A model is a mix you put together to compare with what you hold.")
                st.button("Build one from my holdings", key="compare_build", type="primary",
                          on_click=models.start_from, args=(source, "My model"))  # fmt: skip
    if holdings.open:
        with holdings:
            _holdings_tab(source)


def _holdings_tab(source: Source) -> None:
    listings = services.prices().names(source.weights)
    rows = [
        {
            "Holding": listings[i].name if i in listings else i,
            "Type": asset_type(listings.get(i), ""),
            "ISIN": i,
            "Weight": pct(w),
        }
        for i, w in sorted(source.weights.items(), key=lambda t: -t[1])
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.button("Build a model from these holdings", key="model_from_mine", on_click=models.start_from,
              args=(source, "My model"))  # fmt: skip
