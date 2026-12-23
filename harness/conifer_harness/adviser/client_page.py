"""One client: their latest report, a comparison with a model, and what they hold."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from conifer_harness import services
from conifer_harness.adviser import models, state, statements
from conifer_harness.adviser.report_view import Source, compare_panel, report_panel
from conifer_harness.adviser.state import SS, go, md, store
from conifer_harness.classify import asset_type
from conifer_harness.measures import pct
from conifer_harness.store import Client, Portfolio, StoreError, short_label, with_nickname

TABS = ["Report", "Compare with a model", "Holdings"]


def models_for(saved: list[Portfolio], client_id: str | None, nickname: str) -> dict[str, str]:
    """The models that can be used for this client: the shared ones and the client's own."""
    return {p.id: short_label(p.label, nickname) for p in saved if p.client_id in (None, client_id)}


def model_source(model_id: str) -> Source:
    [label] = [p.label for p in store().portfolios(kind="model") if p.id == model_id]
    return Source(label, state.weights(model_id), model_id)


def _manage(client: Client) -> None:
    with st.popover("Rename or delete", key=f"manage_{SS.get('popovers', 0)}"):
        name = st.text_input("Nickname", value=client.nickname, max_chars=40, key=f"rename_to_{client.id}")
        if st.button("Save nickname", key="rename_client"):
            try:
                renamed = store().rename_client(client, name)
            except StoreError as exc:
                SS.pop("reports", None)  # the client may have been renamed before the error
                st.error(str(exc))
            else:
                state.names_changed()
                state.flash(f"Renamed to {md(renamed.nickname)}.")
                st.rerun()
        st.button("Delete client", key="delete_client", on_click=state.ask, args=("client", client.id))


def _confirm_client(client: Client, mine: list[Portfolio]) -> None:
    kinds = [p.kind for p in mine]
    parts = [
        state.count(n, word)
        for n, word in ((kinds.count("current"), "saved portfolio"), (kinds.count("model"), "model"))
        if n
    ]
    also = f" This also deletes {' and '.join(parts)} and the record of their runs." if parts else ""
    if state.confirm_delete(
        "client", client.id, f"**Delete {md(client.nickname)}?**{also} It can't be undone.", "Delete client"
    ):
        store().delete_client(client.id)
        if (SS.get("intake") or {}).get("client_id") == client.id:
            SS.pop("intake")
        if (SS.get("draft") or {}).get("client_id") == client.id:
            SS.pop("draft")
        state.flash(f"Deleted {md(client.nickname)}.")
        go("clients")
        st.rerun()


def client_page() -> None:
    client = next((c for c in store().clients() if c.id == state.route().get("id")), None)
    if client is None:
        go("clients")
        st.rerun()
    saved = store().portfolios()
    mine = [p for p in saved if p.client_id == client.id]
    currents = {p.id: p for p in mine if p.kind == "current"}  # newest first
    st.button("All clients", key="back_to_clients", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("clients",))  # fmt: skip
    top = st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
    top.title(md(client.nickname), width="content")
    with top.container(horizontal=True, width="content"):
        st.button("Add new statement", key="add_statement", type="secondary" if currents else "primary",
                  on_click=statements.start, args=(client,))  # fmt: skip
        _manage(client)
    state.show_flash()
    _confirm_client(client, mine)
    if not currents:
        st.info("No portfolio yet. Add a statement to see the report.")
        return

    pick_key = f"keep_pick_{client.id}"
    if SS.get(pick_key) not in currents:
        SS.pop(pick_key, None)
    first = next(iter(currents))

    def name(pid: str) -> str:
        return short_label(currents[pid].label, client.nickname) + (" (latest)" if pid == first else "")

    if len(currents) > 1:
        pid = st.selectbox("Portfolio", list(currents), format_func=name, key=pick_key)
    else:
        pid = first
        st.caption(f"Portfolio: {md(name(pid))}")
    chosen = currents[pid]
    source = Source(chosen.label, state.weights(pid), pid)

    report, compare, holdings = st.tabs(TABS, key=f"keep_tab_{client.id}", on_change="rerun")
    if report.open:
        with report:
            report_panel(source, client.nickname, client.id)
    if compare.open:
        with compare:
            choices = models_for([p for p in saved if p.kind == "model"], client.id, client.nickname)
            if choices:
                compare_panel(source, choices, model_source, client.nickname, client.id)
            else:
                st.info("No model portfolios yet.")
                st.button("Build one from these holdings", key="compare_build", type="primary",
                          on_click=models.start_from, args=(source, client.id, "Model"))  # fmt: skip
    if holdings.open:
        with holdings:
            _holdings_tab(client, chosen, source)


def _holdings_tab(client: Client, chosen: Portfolio, source: Source) -> None:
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
    st.button("Build a model from these holdings", key="model_from_client", on_click=models.start_from,
              args=(source, client.id, "Model"))  # fmt: skip
    manage_portfolio(chosen, client.nickname)


def manage_portfolio(p: Portfolio, nickname: str | None) -> None:
    """Rename or delete one portfolio or model."""
    noun = "model" if p.kind == "model" else "portfolio"
    with st.expander(f"Rename or delete this {noun}"):
        text = st.text_input("Name", value=short_label(p.label, nickname), max_chars=80, key=f"name_{p.id}")
        if nickname:
            st.caption(f"The nickname {md(nickname)} goes in front.")
        row = st.container(horizontal=True)
        rename = row.button("Save name", key=f"rename_{p.id}")
        row.button(f"Delete {noun}", key=f"delete_{p.id}", on_click=state.ask, args=(noun, p.id))
    if rename:
        try:
            label = store().rename_portfolio(p.id, with_nickname(text, nickname))
        except StoreError as exc:
            st.error(str(exc))
        else:
            state.names_changed()
            state.flash(f"Renamed to {md(label)}.")
            st.rerun()
    if state.confirm_delete(
        noun,
        p.id,
        f"**Delete {md(p.label)}?** The record of its runs goes too. It can't be undone.",
        f"Delete {noun}",
    ):
        store().delete_portfolio(p.id)
        state.flash(f"Deleted {md(p.label)}.")
        if state.route()["name"] == "model":
            go("models")
        st.rerun()
