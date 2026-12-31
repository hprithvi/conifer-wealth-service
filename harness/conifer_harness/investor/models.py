"""Models: mixes to compare with what you hold. Built blank, from your holdings or from another model."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from conifer_harness import services
from conifer_harness.investor import state
from conifer_harness.investor.report_view import Source, report_panel
from conifer_harness.investor.state import SS, go, md, store
from conifer_harness.store import Portfolio, StoreError, check_label, prefixed_label

KIND_LABELS = {"etf": "ETF", "mutual_fund": "Mutual fund", "stock": "Stock"}


def to_percent(weights: dict[str, float]) -> dict[str, float]:
    """Weights as percentages with 2 decimals, each at least 0.01, adding up to exactly 100."""
    total = sum(weights.values())
    cents = {k: max(1, round(v / total * 10_000)) for k, v in weights.items()}
    cents[max(cents, key=cents.get)] += 10_000 - sum(cents.values())
    return {k: v / 100 for k, v in cents.items()}


def split_equally(picks: list[dict]) -> list[dict]:
    shares = to_percent({p["isin"]: 1.0 for p in picks}) if picks else {}
    return [{**p, "weight": shares[p["isin"]]} for p in picks]


def model_source(model_id: str) -> Source:
    [label] = [p.label for p in state.my_models() if p.id == model_id]
    return Source(label, state.weights(model_id), model_id)


# -- starting a model -------------------------------------------------------------------------------
def start_blank() -> None:
    go("model_edit")
    SS["draft"] = {"name": "", "picks": [], "v": 0}


def start_from(source: Source, name: str) -> None:
    """Button callback: a new model with this portfolio's holdings and weights."""
    listings = services.prices().names(source.weights)
    shares = to_percent(source.weights)
    go("model_edit")
    SS["draft"] = {
        "name": name,
        "picks": [
            {"isin": i, "name": listings[i].name if i in listings else i, "weight": w}
            for i, w in sorted(shares.items(), key=lambda t: -t[1])
        ],
        "v": 0,
    }


def copy_model(model_id: str) -> None:
    start_from(Source("", state.weights(model_id), model_id), "Copy of a model")


def discard() -> None:
    SS.pop("draft", None)
    go("models")


# -- library ----------------------------------------------------------------------------------------
def models_page() -> None:
    st.title("Models")
    state.show_flash()
    st.caption("Mixes you put together yourself, to compare with what you hold. Conifer doesn't suggest any.")
    saved = state.my_models()
    row = st.container(horizontal=True)
    row.button("New model", type="primary", key="new_model", on_click=start_blank)
    draft = SS.get("draft")
    if draft and draft["picks"]:
        row.button("Continue the unsaved model", key="continue_model", on_click=go, args=("model_edit",))
    if not saved:
        st.info("No models yet. Start blank, or build one from the Holdings tab of your portfolio.")
    for p in saved:
        with st.container(border=True, key=f"row_{p.id}"):
            line = st.container(horizontal=True, vertical_alignment="center",
                                horizontal_alignment="distribute")  # fmt: skip
            with line.container(width="content", gap=None):
                st.markdown(f"**{md(p.label)}**")
                st.caption(state.count(p.size or 0, "holding"))
            with line.container(horizontal=True, width="content"):
                st.button("Open", key=f"open_{p.id}", on_click=go, args=("model",), kwargs={"id": p.id})
                st.button("Copy", key=f"copy_{p.id}", on_click=copy_model, args=(p.id,))


def model_page() -> None:
    p = next((m for m in state.my_models() if m.id == state.route().get("id")), None)
    if p is None:
        go("models")
        st.rerun()
    st.button("All models", key="back_to_models", icon=":material/arrow_back:", type="tertiary",
              on_click=go, args=("models",))  # fmt: skip
    st.title(md(p.label))
    state.show_flash()
    st.button("Copy to a new model", key="copy_this", on_click=copy_model, args=(p.id,))
    _manage(p)
    report_panel(Source(p.label, state.weights(p.id), p.id), p.id)


def _manage(p: Portfolio) -> None:
    with st.expander("Rename or delete this model"):
        text = st.text_input("Name", value=p.label, max_chars=80, key=f"name_{p.id}")
        row = st.container(horizontal=True)
        rename = row.button("Save name", key=f"rename_{p.id}")
        row.button("Delete model", key=f"delete_{p.id}", on_click=state.ask, args=("model", p.id))
    if rename:
        try:
            label = store().rename_portfolio(p.id, text)
        except StoreError as exc:
            st.error(str(exc))
        else:
            state.names_changed()
            state.flash(f"Renamed to {md(label)}.")
            st.rerun()
    if state.confirm_delete(
        "model",
        p.id,
        f"**Delete {md(p.label)}?** The record of its runs goes too. It can't be undone.",
        "Delete model",
    ):
        store().delete_portfolio(p.id)
        state.flash(f"Deleted {md(p.label)}.")
        go("models")
        st.rerun()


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
    draft["live"] = {"name": draft["name"], "picks": draft["picks"]}
    if not draft["picks"]:
        _start_choices()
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
    label = prefixed_label(name, None, date.today())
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
            check_label(label)
            weights = {p["isin"]: p["weight"] for p in picks}
            saved = state.save_model("model_save", label, weights)
        saved = saved or state.duplicate_prompt("model_save")
    except StoreError as exc:
        st.error(str(exc))
        return
    if saved:
        SS.pop("draft", None)
        state.flash(f"Model saved: {md(saved[1])}.")
        go("models")
        st.rerun()


def _start_choices() -> None:
    """Begin from something that exists: your portfolio, or another model."""
    options: dict[str, tuple[str, str]] = {}
    mine = state.my_portfolio()
    if mine:
        options[mine.id] = ("My portfolio", "My model")
    options.update({p.id: (f"Model: {p.label}", "Copy of a model") for p in state.my_models()})
    if not options:
        return
    pick = st.selectbox(
        "Start from",
        [None, *options],
        format_func=lambda i: "Blank" if i is None else options[i][0],
        key="model_start",
    )
    if pick:
        start_from(Source("", state.weights(pick), pick), options[pick][1])
        st.rerun()
