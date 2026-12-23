"""The model library, and building a model: blank, from a client's holdings or from another model."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from conifer_harness import services
from conifer_harness.adviser import state
from conifer_harness.adviser.report_view import Source, report_panel
from conifer_harness.adviser.state import SS, go, md, store
from conifer_harness.adviser.statements import KIND_LABELS
from conifer_harness.store import StoreError, prefixed_label, short_label

SHARED = "Shared (any client)"


def to_percent(weights: dict[str, float]) -> dict[str, float]:
    """Weights as percentages with 2 decimals, each at least 0.01, adding up to exactly 100."""
    total = sum(weights.values())
    cents = {k: max(1, round(v / total * 10_000)) for k, v in weights.items()}
    cents[max(cents, key=cents.get)] += 10_000 - sum(cents.values())
    return {k: v / 100 for k, v in cents.items()}


def split_equally(picks: list[dict]) -> list[dict]:
    shares = to_percent({p["isin"]: 1.0 for p in picks}) if picks else {}
    return [{**p, "weight": shares[p["isin"]]} for p in picks]


# -- starting a model -------------------------------------------------------------------------------
def start_blank() -> None:
    go("model_edit")
    SS["draft"] = {"client_id": None, "name": "", "picks": [], "v": 0}


def start_from(source: Source, client_id: str | None, name: str) -> None:
    """Button callback: a new model with this portfolio's holdings and weights. One made from a
    client's holdings stays with that client unless the adviser picks Shared."""
    listings = services.prices().names(source.weights)
    shares = to_percent(source.weights)
    go("model_edit")
    SS["draft"] = {
        "client_id": client_id,
        "name": name,
        "picks": [
            {"isin": i, "name": listings[i].name if i in listings else i, "weight": w}
            for i, w in sorted(shares.items(), key=lambda t: -t[1])
        ],
        "v": 0,
    }


def copy_model(model_id: str, client_id: str | None) -> None:
    start_from(Source("", state.weights(model_id), model_id), client_id, "Copy of a model")


def discard() -> None:
    SS.pop("draft", None)
    go("models")


# -- library ----------------------------------------------------------------------------------------
def models_page() -> None:
    st.title("Models")
    state.show_flash()
    st.caption("Portfolios to compare your clients' holdings with. Shared models work for every client.")
    saved = [p for p in store().portfolios_with_sizes() if p.kind == "model"]
    nicknames = {c.id: c.nickname for c in store().clients()}
    row = st.container(horizontal=True)
    row.button("New model", type="primary", key="new_model", on_click=start_blank)
    draft = SS.get("draft")
    if draft and draft["picks"]:
        row.button("Continue the unsaved model", key="continue_model", on_click=go, args=("model_edit",))
    if not saved:
        st.info("No models yet. Start blank, or open a client and build one from their holdings.")
    for p in saved:
        owner = nicknames.get(p.client_id)
        with st.container(border=True, key=f"row_{p.id}"):
            line = st.container(horizontal=True, vertical_alignment="center",
                                horizontal_alignment="distribute")  # fmt: skip
            with line.container(width="content", gap=None):
                st.markdown(f"**{md(short_label(p.label, owner))}**")
                size = f" \u00b7 {state.count(p.size, 'holding')}" if p.size is not None else ""
                st.caption((f"For {md(owner)}" if owner else "Shared") + size)
            with line.container(horizontal=True, width="content"):
                st.button("Open", key=f"open_{p.id}", on_click=go, args=("model",), kwargs={"id": p.id})
                st.button("Copy", key=f"copy_{p.id}", on_click=copy_model, args=(p.id, p.client_id))


def model_page() -> None:
    from conifer_harness.adviser.client_page import manage_portfolio

    p = next((m for m in store().portfolios(kind="model") if m.id == state.route().get("id")), None)
    if p is None:
        go("models")
        st.rerun()
    owner = next((c.nickname for c in store().clients() if c.id == p.client_id), None)
    st.button("All models", key="back_to_models", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("models",))  # fmt: skip
    st.title(md(short_label(p.label, owner)))
    state.show_flash()
    st.caption(f"Model for {md(owner)}" if owner else "Shared model")
    st.button("Copy to a new model", key="copy_this", on_click=copy_model, args=(p.id, p.client_id))
    manage_portfolio(p, owner)
    report_panel(Source(p.label, state.weights(p.id), p.id), owner or "Any client (shared model)", p.id)


# -- editor -----------------------------------------------------------------------------------------
def _change(picks: list[dict]) -> None:
    """Replace the draft's holdings; the table is redrawn from them."""
    state.commit()
    SS["draft"]["picks"] = picks
    SS["draft"]["v"] += 1


def _current() -> list[dict]:
    draft = SS["draft"]
    return draft.get("live", draft)["picks"]


def _add(isin: str, name: str) -> None:
    if all(p["isin"] != isin for p in _current()):
        _change([*_current(), {"isin": isin, "name": name, "weight": 0.0}])


def _equal() -> None:
    _change(split_equally(_current()))


def _drop_zeros() -> None:
    _change([p for p in _current() if p["weight"] > 0])


def _search(held: set[str]) -> None:
    query = st.text_input(
        "Search funds, ETFs and stocks", placeholder="e.g. Parag Parikh Flexi Cap Direct", key="model_search"
    )
    if len(query.strip()) < 2:
        return
    try:
        hits = services.prices().search(query)
    except Exception:  # noqa: BLE001
        st.error("Couldn't search the price database.")
        return
    if not hits:
        st.caption("Nothing found. Try fewer words.")
    for h in hits[:15]:
        cols = st.columns([6, 2, 1])
        cols[0].write(f"{md(h.name)}  \n`{h.isin}`")
        cols[1].caption(KIND_LABELS.get(h.kind, h.kind))
        cols[2].button(
            "Add", key=f"add_{h.isin}", disabled=h.isin in held, on_click=_add, args=(h.isin, h.name)
        )


def model_edit_page() -> None:
    draft = SS.get("draft")
    if not draft:
        go("models")
        st.rerun()
    v = draft["v"]
    st.button("All models", key="back_to_models", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("models",))  # fmt: skip
    st.title("Build a model")
    nicknames = {c.id: c.nickname for c in store().clients()}
    choices = [None, *nicknames]
    who = draft["client_id"] if draft["client_id"] in nicknames else None
    client_id = st.selectbox(
        "For",
        choices,
        index=choices.index(who),
        format_func=lambda c: SHARED if c is None else nicknames[c],
        key=f"model_client_{v}",
    )
    draft["live"] = {"client_id": client_id, "name": draft["name"], "picks": draft["picks"]}
    if not draft["picks"]:
        _start_choices(nicknames)
    _search({p["isin"] for p in draft["picks"]})
    if not draft["picks"]:
        st.info("Search above and add holdings.")
        return
    st.markdown("#### Weights (%)")
    edited = st.data_editor(
        pd.DataFrame(draft["picks"])[["name", "isin", "weight"]],
        hide_index=True,
        disabled=["isin", "name"],
        key=f"model_editor_{v}",
        column_config={
            "name": "Holding",
            "isin": "ISIN",
            "weight": st.column_config.NumberColumn("Weight %", min_value=0.0, max_value=100.0, step=0.01),
        },
        width="stretch",
    )
    picks = [{**p, "weight": float(w or 0)} for p, w in zip(draft["picks"], edited["weight"], strict=True)]
    draft["live"]["picks"] = picks
    total = sum(p["weight"] for p in picks)
    right = abs(total - 100) < 0.005
    (st.success if right else st.warning)(f"Total: {total:.2f}% (must be 100%)")
    row = st.container(horizontal=True)
    row.button("Split equally", key="model_equal", on_click=_equal)
    row.button("Remove holdings with 0%", key="model_drop", on_click=_drop_zeros,
               disabled=all(p["weight"] > 0 for p in picks))  # fmt: skip
    name = st.text_input("Model name", value=draft["name"], max_chars=60, key=f"model_label_{v}")
    draft["live"]["name"] = name
    label = prefixed_label(name, nicknames.get(client_id), date.today())
    st.caption(f"Will be saved as: **{md(label)}**")
    row = st.container(horizontal=True)
    save = row.button("Save model", type="primary", key="model_save")
    row.button("Discard", key="model_discard", type="tertiary", on_click=discard)
    try:
        saved = None
        if save:
            if not name.strip():
                raise StoreError("Give the model a name.")
            if not right or any(p["weight"] <= 0 for p in picks):
                raise StoreError("Weights must all be above 0% and add up to 100%.")
            weights = {p["isin"]: p["weight"] for p in picks}
            saved = state.save_checked("model_save", label, "model", weights, client_id)
        saved = saved or state.duplicate_prompt("model_save")
    except StoreError as exc:
        st.error(str(exc))
        return
    if saved:
        SS.pop("draft", None)
        state.flash(f"Model saved: {md(saved[1])}.")
        go("models")
        st.rerun()


def _start_choices(nicknames: dict[str, str]) -> None:
    """Begin from something that exists: a client's latest holdings, or another model."""
    options: dict[str, tuple[str, str | None, str]] = {}
    seen = set()
    for p in store().portfolios():  # newest first
        owner = nicknames.get(p.client_id)
        if p.kind == "model":
            tag = f"Model: {short_label(p.label, owner)}" + (f" ({owner})" if owner else "")
            options[p.id] = (tag, p.client_id, "Copy of a model")
        elif p.client_id not in seen:
            seen.add(p.client_id)
            options[p.id] = (f"{owner}'s latest holdings", p.client_id, "Model")
    if not options:
        return
    pick = st.selectbox(
        "Start from",
        [None, *options],
        format_func=lambda i: "Blank" if i is None else options[i][0],
        key="model_start",
    )
    if pick:
        _, client_id, name = options[pick]
        start_from(Source("", state.weights(pick), pick), client_id, name)
        st.rerun()
