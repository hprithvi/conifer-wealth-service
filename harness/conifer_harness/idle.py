"""Idle logout: a warning before the end, then a logout even if the page is left alone.

The check runs in a fragment that reruns on a timer. Those timed reruns only read the time of the
last real interaction; they never move it, so leaving a tab open doesn't keep a login alive. Only a
full run of the page (a real click or edit) and the "Stay logged in" button count as activity.
"""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any, Literal

import streamlit as st

Phase = Literal["active", "warn", "out"]
CHECK_EVERY = "5s"
STAY_KEY = "idle_stay"


def phase(last_active: float, now: float, timeout: int, warning: int) -> tuple[Phase, int]:
    """Where an idle login stands, and the whole seconds left before logout."""
    left = int(timeout - (now - last_active))
    if left <= 0:
        return "out", 0
    return ("warn" if left <= warning else "active"), left


def countdown(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def warning_text(left: int) -> str:
    return (
        f"You'll be logged out in {countdown(left)} due to inactivity. Unsaved CAS results will be cleared."
    )


def show(state: MutableMapping[str, Any], now: float, timeout: int, warning: int) -> Phase:
    """Draw the warning when it's due and return the phase. Never touches last_active itself."""
    where, left = phase(state.get("last_active", now), now, timeout, warning)
    if where == "warn":

        def stay() -> None:
            state["last_active"] = now

        with st.container(key="idle_warning"):
            st.warning(warning_text(left), icon=":material/timer:")
            st.button("Stay logged in", key=STAY_KEY, type="primary", on_click=stay)
    return where
