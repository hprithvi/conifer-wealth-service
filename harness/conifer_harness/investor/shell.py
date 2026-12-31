"""The frame around the logged-in pages: the sidebar, the idle check and which page to show."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from conifer_harness import learn, theme
from conifer_harness.investor import state
from conifer_harness.investor.home import home_page
from conifer_harness.investor.models import model_edit_page, model_page, models_page
from conifer_harness.investor.state import SS, go
from conifer_harness.investor.statements import statement_page, unsaved_page

PAGES = {
    "home": home_page,
    "statement": statement_page,
    "unsaved": unsaved_page,
    "models": models_page,
    "model": model_page,
    "model_edit": model_edit_page,
    "history": learn.history_page,
    "method": learn.method_page,
}
SECTIONS = {
    "home": ("My portfolio", ":material/pie_chart:"),
    "models": ("Models", ":material/layers:"),
    "history": ("How assets have moved", ":material/school:"),
    "method": ("Methods and data", ":material/menu_book:"),
}


def _section(route: str) -> str:
    if route.startswith("model"):
        return "models"
    return route if route in SECTIONS else "home"


def _sidebar(log_out: Callable[[str], None]) -> None:
    here = _section(state.route()["name"])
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
    _sidebar(log_out)
    idle_watch()
    page = state.route()["name"]
    PAGES[page]()
    if SS.get("scrolled_for") != page:
        SS["scrolled_for"] = page
        learn.scroll_to_top(page)
