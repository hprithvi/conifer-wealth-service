"""Home: the adviser's clients beside a preview of the chosen one, or a first-visit welcome."""

from __future__ import annotations

from datetime import UTC, date, datetime

import streamlit as st

from conifer_harness import services, theme
from conifer_harness.adviser import state, statements
from conifer_harness.adviser.state import SS, go, md, store
from conifer_harness.findings import short_names
from conifer_harness.measures import pct
from conifer_harness.store import Client, Portfolio

TOP_HOLDINGS = 5
EARLIER = 3  # older statements listed in the preview


def _saved(p: Portfolio) -> date:
    return date.fromisoformat(p.created_at[:10])  # the database's date, in UTC


def saved_on(p: Portfolio) -> str:
    day = _saved(p)
    return f"{day.day} {day:%b %Y}"


def saved_ago(p: Portfolio, today: date | None = None) -> str:
    days = ((today or datetime.now(UTC).date()) - _saved(p)).days
    if days <= 0:
        return "Saved today"
    return "Saved yesterday" if days == 1 else f"Saved {days} days ago"


def _about(p: Portfolio) -> str:
    size = f" \u00b7 {state.count(p.size, 'holding')}" if p.size is not None else ""
    return saved_on(p) + size


def _choose(client_id: str) -> None:
    SS["chosen_client"] = client_id


def _open(client_id: str, portfolio_id: str | None = None, tab: str = "Report") -> None:
    """Button callback: the client's page, on this portfolio and tab."""
    if portfolio_id:
        SS[f"keep_pick_{client_id}"] = portfolio_id
        SS[f"keep_tab_{client_id}"] = tab
    go("client", id=client_id)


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
    if clients:
        top = st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
        with top.container(width="content", gap=None):
            st.title("Clients", anchor=False)
            st.caption(state.count(len(clients), "client"))
        top.button("New client", type="primary", key="new_client", on_click=statements.start)
    else:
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
    saved: dict[str, list[Portfolio]] = {}
    for p in store().portfolios_with_sizes():  # newest first
        if p.kind == "current" and p.client_id:
            saved.setdefault(p.client_id, []).append(p)
    side, main = st.columns([4, 7], gap="medium")
    with side:
        query = st.text_input("Search clients", key="keep_client_search", placeholder="Nickname")
        shown = [c for c in clients if query.strip().lower() in c.nickname.lower()]
        if shown:
            chosen = next((c for c in shown if c.id == SS.get("chosen_client")), shown[0])
            _client_list(shown, chosen, saved)
        else:
            st.info("No client matches that search.")
        st.button("Try the sample statement", key="cas_sample", type="tertiary",
                  on_click=statements.start_sample)  # fmt: skip
    if shown:
        with main.container(border=True, key="preview"):
            _preview(chosen, saved.get(chosen.id, []))


def _client_list(shown: list[Client], chosen: Client, saved: dict[str, list[Portfolio]]) -> None:
    with st.container(key="client_list", gap="xxsmall"):
        for c in shown:
            about = saved_ago(saved[c.id][0]) if c.id in saved else "No statement yet"
            # theme.py puts the bold nickname on a line of its own
            st.button(f"**{md(c.nickname)}** {about}", key=f"pick_{c.id}", width="stretch",
                      type="primary" if c.id == chosen.id else "tertiary",
                      on_click=_choose, args=(c.id,))  # fmt: skip


def _preview(client: Client, saved: list[Portfolio]) -> None:
    st.header(md(client.nickname), anchor=False)
    if not saved:
        st.markdown("No statement yet. Add one to see their holdings and report.")
        row = st.container(horizontal=True)
        row.button("Add statement", key="preview_add", type="primary",
                   on_click=statements.start, args=(client,))  # fmt: skip
        row.button("Rename or delete", key=f"open_{client.id}", type="tertiary",
                   on_click=_open, args=(client.id,))  # fmt: skip
        return
    latest = saved[0]
    st.caption(f"Saved {_about(latest)}")
    row = st.container(horizontal=True)
    row.button("Open report", key=f"open_{client.id}", type="primary",
               on_click=_open, args=(client.id, latest.id))  # fmt: skip
    row.button("Compare with a model", key="preview_compare",
               on_click=_open, args=(client.id, latest.id, "Compare with a model"))  # fmt: skip
    row.button("Add new statement", key="preview_add", on_click=statements.start, args=(client,))
    _largest(state.weights(latest.id))
    if len(saved) > 1:
        st.subheader("Earlier statements", anchor=False)
        with st.container(key="earlier", gap=None):
            for p in saved[1 : EARLIER + 1]:
                st.button(f"Saved {_about(p)}", key=f"earlier_{p.id}", type="tertiary",
                          on_click=_open, args=(client.id, p.id))  # fmt: skip


def _largest(weights: dict[str, float]) -> None:
    top = sorted(weights.items(), key=lambda t: -t[1])[:TOP_HOLDINGS]
    if not top:
        return
    try:
        listings = services.prices().names([i for i, _ in top])
    except Exception:  # the prices database is down: the clients page still works, with ISINs
        listings = {}
    names = short_names([i for i, _ in top], {i: x.name for i, x in listings.items()})
    st.subheader("Largest holdings", anchor=False)
    st.html(theme.bars([(names[i], w, pct(w)) for i, w in top]))
    others = len(weights) - len(top)
    if others:
        rest = pct(sum(weights.values()) - sum(w for _, w in top))
        word = "holding makes" if others == 1 else f"{others} holdings make"
        st.caption(f"The other {word} up {rest}.")
