"""What the logged-in pages share: where the adviser is, unsaved work, and saving with a name check.

Moving between pages goes through go(), used as a button callback. It first keeps the edits on the
page being left, because Streamlit forgets a widget's value once the widget isn't drawn.
"""

from __future__ import annotations

import re

import streamlit as st

from conifer_harness import services

SS = st.session_state
KEEP = "keep_"  # widgets whose key starts with this keep their value while they're off the page


def store():
    return services.store(SS["session"])


def my_seed() -> int:
    """This login's fixed simulation seed, from the database; never shown."""
    if "seed" not in SS:
        SS["seed"] = store().simulation_seed()
    return SS["seed"]


def keep_widgets() -> None:
    for key in list(SS.keys()):
        if str(key).startswith(KEEP):
            SS[key] = SS[key]


# -- moving around --------------------------------------------------------------------------------
def route() -> dict:
    return SS.setdefault("route", {"name": "clients"})


def commit() -> None:
    """Make the edits seen so far the starting point for the next time the page is drawn."""
    for key in ("intake", "draft"):
        work = SS.get(key)
        if work and "live" in work:
            work.update(work.pop("live"))
            work["v"] += 1


def go(name: str, **where) -> None:
    commit()
    for key in ("confirm", "cas_save_dup", "model_save_dup"):
        SS.pop(key, None)
    SS["route"] = {"name": name, **where}


def flash(message: str) -> None:
    SS["flash_page"] = message


def show_flash() -> None:
    if SS.get("flash_page"):
        st.success(SS.pop("flash_page"))


def present(data: dict) -> None:
    commit()
    SS["present"] = data


def stop_presenting() -> None:
    SS.pop("present", None)


def ask(kind: str, item_id: str) -> None:
    SS["confirm"] = (kind, item_id)
    close_popover()


def close_popover() -> None:
    """A popover stays open, over the answer, until its key changes."""
    SS["popovers"] = SS.get("popovers", 0) + 1


def confirm_delete(kind: str, item_id: str, question: str, label: str) -> bool:
    """The question before anything is deleted. True once the adviser has said yes."""
    if SS.get("confirm") != (kind, item_id):
        return False
    with st.container(border=True, key=f"confirm_{kind}"):
        st.markdown(question)
        row = st.container(horizontal=True)
        yes = row.button(label, type="primary", key="confirm_yes")
        row.button("Keep it", key="confirm_no", on_click=SS.pop, args=("confirm", None))
    if yes:
        SS.pop("confirm", None)
    return yes


# -- small helpers --------------------------------------------------------------------------------
def md(text: str) -> str:
    """Text an adviser typed, safe to put inside Markdown."""
    return re.sub(r"([\\`*_\[\]<>#$:~|])", r"\\\1", text)


def count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def normalised(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values())
    return {k: v / total for k, v in values.items()}


def weights(portfolio_id: str) -> dict[str, float]:
    """A saved portfolio's weights. They never change once saved, so they're read once a session."""
    kept = SS.setdefault("weights", {})
    if portfolio_id not in kept:
        kept[portfolio_id] = store().holdings(portfolio_id)
    return kept[portfolio_id]


def names_changed() -> None:
    """Reports carry the names they were made with, so a rename makes them out of date."""
    SS.pop("reports", None)
    close_popover()


# -- saving ---------------------------------------------------------------------------------------
def save_checked(key: str, label: str, kind: str, weights: dict[str, float], client_id: str | None):
    """Save, unless this client already has a portfolio of this kind with the same name: then ask
    whether to replace it or keep both. Returns (id, label) once saved, else None."""
    pending = SS.get(f"{key}_dup")
    if pending is None:
        existing = store().same_name(label, kind, client_id)
        if existing is None:
            return store().save(label, kind, weights, client_id), label
        SS[f"{key}_dup"] = {
            "label": label,
            "kind": kind,
            "weights": weights,
            "client_id": client_id,
            "old": existing.id,
        }
        st.rerun()
    return None


def duplicate_prompt(key: str):
    """The 'Replace it or save as a new copy?' question for a pending save. Returns (id, label)."""
    pending = SS.get(f"{key}_dup")
    if not pending:
        return None
    st.warning(
        f"There's already a portfolio called **{md(pending['label'])}**. Replace it or save as a new copy?"
    )
    c1, c2, c3 = st.columns(3)
    args = (pending["kind"], pending["weights"], pending["client_id"])
    if c1.button("Replace it", type="primary", key=f"{key}_replace"):
        SS.pop(f"{key}_dup")
        return store().replace(pending["old"], pending["label"], *args), pending["label"]
    if c2.button("Save as a new copy", key=f"{key}_copy"):
        SS.pop(f"{key}_dup")
        label = store().copy_name(pending["label"], pending["kind"], pending["client_id"])
        return store().save(label, *args), label
    if c3.button("Cancel", key=f"{key}_cancel"):
        SS.pop(f"{key}_dup")
        st.rerun()
    return None
