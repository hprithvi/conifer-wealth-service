"""The frame around the logged-in pages: the sidebar, the idle check and which page to show."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from conifer_harness import theme
from conifer_harness.adviser import state
from conifer_harness.adviser.client_page import client_page
from conifer_harness.adviser.clients import clients_page
from conifer_harness.adviser.models import model_edit_page, model_page, models_page
from conifer_harness.adviser.report_view import present_view
from conifer_harness.adviser.state import SS, go
from conifer_harness.adviser.statements import statement_page, unsaved_page

PAGES = {
    "clients": clients_page,
    "client": client_page,
    "statement": statement_page,
    "unsaved": unsaved_page,
    "models": models_page,
    "model": model_page,
    "model_edit": model_edit_page,
}
SECTIONS = {"clients": ("Clients", ":material/group:"), "models": ("Models", ":material/layers:")}


def _sidebar(log_out: Callable[[str], None]) -> None:
    here = "models" if state.route()["name"].startswith("model") else "clients"
    with st.sidebar:
        st.markdown(theme.BRAND, unsafe_allow_html=True)
        with st.container(key="nav", gap="xsmall"):
            for name, (label, icon) in SECTIONS.items():
                kind = "primary" if name == here else "tertiary"
                st.button(label, key=f"nav_{name}", icon=icon, type=kind, width="stretch",
                          on_click=go, args=(name,))  # fmt: skip
        with st.container(key="account", gap="xsmall"):
            st.caption(f"Logged in as {SS['session'].email}")
            leave = st.button("Log out", key="log_out", icon=":material/logout:", type="tertiary")
        if leave:
            log_out("You're logged out.")
            st.rerun()


def run(log_out: Callable[[str], None], idle_watch: Callable[[], None]) -> None:
    state.keep_widgets()
    if SS.get("present"):  # no sidebar and nothing about any other client
        idle_watch()
        present_view(SS["present"])
        return
    _sidebar(log_out)
    idle_watch()
    PAGES[state.route()["name"]]()
