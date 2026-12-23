"""Home: the adviser's clients, or a first-visit welcome when there are none."""

from __future__ import annotations

import streamlit as st

from conifer_harness.adviser import state, statements
from conifer_harness.adviser.state import SS, go, md, store


def saved_on(created_at: str) -> str:
    return created_at[:10]


def _unsaved() -> None:
    it = SS.get("intake")
    if not it or not it.get("result") or it.get("sample"):
        return
    with st.container(border=True, key="unsaved_work"):
        st.markdown(
            f"**You have an unsaved statement for {md(it['nickname'])}.** Starting another one replaces it."
        )
        row = st.container(horizontal=True)
        row.button("Continue", key="unsaved_continue", on_click=go, args=("statement",))
        row.button("Discard", key="unsaved_discard", type="tertiary", on_click=statements.discard)


def clients_page() -> None:
    clients = store().clients()
    st.title("Clients")
    state.show_flash()
    _unsaved()
    if not clients:
        st.markdown("No clients yet. Add one with their statement, or try a made-up one first.")
        row = st.container(horizontal=True)
        row.button("New client", type="primary", key="new_client", on_click=statements.start)
        row.button("Try it with a sample statement", key="cas_sample", on_click=statements.start_sample)
        st.caption(
            "The sample shows every step: confirm the holdings, read the report, compare it with a model. "
            "Nothing is saved."
        )
        return
    row = st.container(horizontal=True, vertical_alignment="bottom")
    query = row.text_input("Search clients", key="keep_client_search", placeholder="Nickname")
    row.button("New client", type="primary", key="new_client", on_click=statements.start)
    latest = {}
    for p in store().portfolios_with_sizes():  # newest first
        if p.kind == "current":
            latest.setdefault(p.client_id, p)
    shown = [c for c in clients if query.strip().lower() in c.nickname.lower()]
    if not shown:
        st.info("No client matches that search.")
    for c in shown:
        p = latest.get(c.id)
        with st.container(border=True, key=f"row_{c.id}"):
            line = st.container(horizontal=True, vertical_alignment="center",
                                horizontal_alignment="distribute")  # fmt: skip
            about = "No statement yet"
            if p:
                about = f"Latest portfolio {saved_on(p.created_at)}"
                about += f" \u00b7 {state.count(p.size, 'holding')}" if p.size is not None else ""
            with line.container(width="content", gap=None):
                st.markdown(f"**{md(c.nickname)}**")
                st.caption(about)
            line.button("Open", key=f"open_{c.id}", on_click=go, args=("client",), kwargs={"id": c.id})
    st.button("Try the sample statement", key="cas_sample", type="tertiary", on_click=statements.start_sample)
