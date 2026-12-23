"""Running an analysis, the on-screen report, and the clean view for showing it to a client."""

from __future__ import annotations

import html
import logging
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd
import streamlit as st

from conifer_harness import charts, services, tables, theme
from conifer_harness.adviser import state
from conifer_harness.analysis import (
    DEFAULT_HORIZON,
    PERCENTILE_ROWS,
    TABLE_HORIZONS,
    AnalysisError,
    Report,
    analyse_portfolio,
    compare_portfolios,
)
from conifer_harness.classify import asset_type, split_by_type
from conifer_harness.measures import (
    OTHER,
    VOLATILITY,
    at_a_glance,
    glossary,
    pct,
    return_measures,
    rows_for,
)
from conifer_harness.report import DISCLAIMER, TITLE, ReportContext, build_pdf, data_notes
from conifer_harness.store import StoreError
from conifer_harness.supa import RestError

SS = st.session_state
log = logging.getLogger(__name__)
KEEP_REPORTS = 12  # reports kept in this session, so going back to one is instant


@dataclass(frozen=True)
class Source:
    """A portfolio to analyse, saved or not."""

    title: str
    weights: dict[str, float]
    id: str | None = None  # None: not saved, so its runs aren't recorded either
    names: dict[str, str] = field(default_factory=dict)  # names read from a statement

    @property
    def key(self) -> tuple:
        return (self.id,) if self.id else (self.title, tuple(sorted(self.weights.items())))


def names_and_listings(isins: set[str], extra: dict[str, str] | None = None):
    listings = services.prices().names(isins)
    names = {**(extra or {}), **{i: x.name for i, x in listings.items()}}
    return names, listings


def finish(
    report: Report,
    titles: list[str],
    client: str,
    extra_names: dict | None = None,
    prepared_by: str | None = None,
) -> dict:
    isins = set().union(*(set(a.saved) | set(a.weights) for a in report.portfolios))
    names, listings = names_and_listings(isins, extra_names)
    rf = services.risk_free()
    ctx = ReportContext(client, titles, names, listings, prepared_by or SS["session"].email, rf.describe())
    return {"report": report, "ctx": ctx, "pdf": build_pdf(report, ctx)}


def _build(source: Source, model: Source | None, client: str, horizon: int, worst: bool) -> dict:
    rf = services.risk_free().rate
    if model is None:
        report = analyse_portfolio(
            state.normalised(source.weights),
            services.prices(),
            label="Portfolio",
            horizon_months=horizon,
            seed=state.my_seed(),
            risk_free=rf,
        )
        titles, saved, against = [source.title], source.id, None
    else:
        report = compare_portfolios(
            state.normalised(source.weights),
            state.normalised(model.weights),
            services.prices(),
            horizon,
            10_000,
            state.my_seed(),
            rf,
            worst_case_only=worst,
        )
        titles, saved, against = [source.title, model.title], model.id, source.id
    data = finish(report, titles, client, {**source.names, **(model.names if model else {})})
    if saved and (model is None or against):
        last = report.portfolios[-1]
        try:
            state.store().record_run(
                saved, against, last.simulation, report.prices_as_of, report.engine_version
            )
        except RestError as exc:
            log.warning("run not recorded (%s)", exc.status)
            data["unrecorded"] = True
    return data


def _key(source: Source, model: Source | None, horizon: int, worst: bool) -> tuple:
    return (source.key, model.key if model else None, horizon, worst)


def result(
    source: Source, model: Source | None, client: str, horizon: int, worst: bool = False, run: bool = True
) -> dict | None:
    """{"data": ...} or {"error": ...}, kept for the session so each report runs (and is recorded)
    once. With run=False, only a result that's already there."""
    reports = SS.setdefault("reports", {})
    key = _key(source, model, horizon, worst)
    if key not in reports and run:
        try:
            with st.spinner("Loading prices and simulating…"):
                reports[key] = {"data": _build(source, model, client, horizon, worst)}
        except (AnalysisError, StoreError) as exc:
            reports[key] = {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001  (the rest of the client's page must stay usable)
            log.error("report failed: %s", type(exc).__name__)
            reports[key] = {"error": "The report couldn't be built right now. Try again in a minute."}
        while len(reports) > KEEP_REPORTS:
            reports.pop(next(iter(reports)))
    return reports.get(key)


def _show_result(found: dict, forget: Callable[[], None], key: str) -> None:
    if "error" in found:
        st.error(found["error"])
        st.button("Try again", key=f"{key}_retry", on_click=forget)
    else:
        show_report(found["data"], key, present=True)


def _forget(key: tuple) -> None:
    SS.get("reports", {}).pop(key, None)


def horizon_slider(key: str) -> int:
    SS.setdefault(key, DEFAULT_HORIZON)
    return st.slider("Main horizon for the charts (months)", 1, 60, key=key)


def report_panel(source: Source, client: str, key: str) -> None:
    """The report on one portfolio, run as soon as it's opened."""
    horizon = horizon_slider(f"keep_{key}_horizon")
    found = result(source, None, client, horizon)
    _show_result(found, lambda: _forget(_key(source, None, horizon, False)), f"{key}_report")


def compare_panel(source: Source, models: dict[str, str], load: Callable, client: str, key: str) -> None:
    """The portfolio beside a model. models: id -> name to show; load(id) gives its Source."""
    pick_key, worst_key = f"keep_{key}_model", f"keep_{key}_worst"
    if SS.get(pick_key) not in models:
        SS.pop(pick_key, None)
    pick = st.selectbox("Model portfolio", list(models), format_func=models.get, key=pick_key)
    cols = st.columns(2)
    with cols[0]:
        horizon = horizon_slider(f"keep_{key}_cmp_horizon")
    worst = cols[1].toggle("Verdict on bad case only", key=worst_key)
    model = load(pick)
    clicked = st.button("Run comparison", type="primary", key=f"{key}_compare")
    found = result(source, model, client, horizon, worst, run=clicked)
    if found:
        _show_result(found, lambda: _forget(_key(source, model, horizon, worst)), f"{key}_cmp")


# -- the clean view for showing a client -----------------------------------------------------------
def present_view(data: dict) -> None:
    """Large figures and charts only. Saved names can hold a nickname, so none is shown here."""
    r: Report = data["report"]
    ctx: ReportContext = data["ctx"]
    with st.container(key="present"):
        st.button("Exit", key="present_exit", icon=":material/close:", on_click=state.stop_presenting)
        st.title("The portfolio beside a model" if r.is_comparison else "The portfolio at a glance")
        st.caption(f"Possible outcomes over {r.horizon_months} months. Prices as of {r.prices_as_of}.")
        glance = at_a_glance(r)
        for i, a in enumerate(r.portfolios):
            if r.is_comparison:
                st.markdown(f"{tables.mark(i)}**{a.label}**", unsafe_allow_html=True)
            figures = [(label, shown[i]) for label, shown, _ in glance]
            figures += [(k.capitalize(), f"{a.diversification[k]:.0f}") for k in SCORES]
            st.markdown(theme.figures(figures), unsafe_allow_html=True)
        st.caption("Spread, independence and offset run from 0 to 100. Higher means better diversified.")
        if r.is_comparison:
            st.info(r.sentence)
        for col, i in zip(st.columns(len(r.portfolios)), range(len(r.portfolios)), strict=True):
            col.plotly_chart(_large(charts.fan_ui(r, i)), key=f"present_fan_{i}", config=PLAIN)
        for col, a in zip(st.columns(len(r.portfolios)), r.portfolios, strict=True):
            alloc = {ctx.names.get(i, i): w for i, w in sorted(a.saved.items(), key=lambda t: -t[1])}
            title = f"{a.label}: what it holds" if r.is_comparison else "What it holds"
            col.plotly_chart(
                _large(charts.donut_ui(alloc, title)), key=f"present_donut_{a.label}", config=PLAIN
            )
        for x in data_notes(r, ctx.names):
            st.caption(x)
        st.caption(DISCLAIMER)


SCORES = ("spread", "independence", "offset")
PLAIN = {"displayModeBar": False}


def _large(fig):
    band = "Middle 80% of outcomes"  # the full wording doesn't fit a phone at this size
    fig.for_each_trace(lambda t: t.update(name=band) if (t.name or "").startswith(band) else None)
    return fig.update_layout(height=560, font={"size": 16}, legend={"font": {"size": 15}})


# -- the full report --------------------------------------------------------------------------------
def download(data: dict, where: str) -> None:  # where: a unique key suffix
    r = data["report"]
    kind = "comparison" if r.is_comparison else "analysis"
    st.download_button(
        "Download PDF report",
        data["pdf"],
        file_name=f"conifer-{kind}-{r.prices_as_of}.pdf",
        mime="application/pdf",
        type="primary",
        key=f"pdf_{where}",
    )


def _measure_table(report: Report, measures, key: str, meanings: dict[str, str]) -> None:
    rows = rows_for(report, measures)
    if report.is_comparison:
        header = ["Measure", *[a.label for a in report.portfolios]]
        portfolio = [None, 0, 1]
        better = [[False, False, r.winner == 1] for r in rows]
    else:
        header, portfolio, better = ["Measure", "Value"], [None, None], None
    body = [[r.label, *r.values] for r in rows]
    st.markdown(tables.table(header, body, portfolio, better, key, meanings), unsafe_allow_html=True)


def show_report(data: dict, key: str = "report", present: bool = False) -> None:
    r: Report = data["report"]
    ctx: ReportContext = data["ctx"]
    terms = glossary(r, ctx.risk_free_text)
    meanings = dict(terms)
    st.divider()
    st.header(TITLE)
    lines = [f"Client: **{ctx.client}**"]
    for a, title in zip(r.portfolios, ctx.titles, strict=True):
        lines.append(f"{a.label if r.is_comparison else 'Portfolio'}: **{title}**")
    st.markdown("  \n".join(lines))
    st.caption(
        f"Prepared by {ctx.prepared_by} · prices as of {r.prices_as_of} · "
        f"history {r.history_start} to {r.history_end} · engine {r.engine_version}"
    )
    with st.container(horizontal=True):
        download(data, f"{key}_top")
        if present:
            st.button(
                "Present",
                key=f"present_{key}",
                icon=":material/slideshow:",
                on_click=state.present,
                args=(data,),
                help="A clean view to show the client: no nicknames, no other clients, nothing to edit.",
            )
    if data.get("unrecorded"):
        st.caption("This run couldn't be added to your record of runs. The figures aren't affected.")
    if r.is_comparison:
        st.caption("\u2713 and bold mark the figures where the model portfolio does better.")

    st.subheader("1. Components")
    for n_p, (a, title) in enumerate(zip(r.portfolios, ctx.titles, strict=True)):
        if r.is_comparison:
            st.markdown(f"{tables.mark(n_p)}**{a.label}: {html.escape(title)}**", unsafe_allow_html=True)
        left_out = {e.isin: e.reason for e in a.excluded}
        c1, c2 = st.columns([3, 2])
        holdings = pd.DataFrame(
            [
                {
                    "Holding": ctx.names.get(i, i),
                    "Type": asset_type(ctx.listings.get(i), ctx.names.get(i, "")),
                    "Weight": pct(w),
                    "Status": "left out" if i in left_out else "analysed",
                }
                for i, w in sorted(a.saved.items(), key=lambda t: -t[1])
            ]
        )
        c1.dataframe(holdings, hide_index=True, use_container_width=True)
        by_type = split_by_type(a.saved, ctx.listings)
        c1.dataframe(
            pd.DataFrame({"Asset type": list(by_type), "Share": [pct(v) for v in by_type.values()]}),
            hide_index=True,
        )
        alloc = {ctx.names.get(i, i): w for i, w in a.saved.items()}
        c2.plotly_chart(
            charts.donut_ui(alloc, f"{a.label} allocation"),
            use_container_width=True,
            key=f"{key}_donut_{a.label}",
        )

    st.subheader("2. Volatility")
    _measure_table(r, VOLATILITY, key, meanings)
    st.plotly_chart(charts.vol_gauge_ui(r), use_container_width=True, key=f"{key}_gauge")

    st.subheader("3. Other risk and return measures")
    _measure_table(r, OTHER, key, meanings)
    for a in r.portfolios:
        title = (
            f"{a.label}: how the holdings move together"
            if r.is_comparison
            else "How the holdings move together"
        )
        if a.correlation is None:
            if len(a.weights) > 1:
                st.caption(f"{title}: not shown for portfolios with more than 6 analysed holdings.")
            continue
        st.plotly_chart(
            charts.correlation_ui(a.correlation, ctx.names, title),
            use_container_width=True,
            key=f"{key}_corr_{a.label}",
        )
        st.caption(" · ".join(charts.correlation_key(a.correlation, ctx.names)))

    st.subheader("4. Possible future returns")
    st.caption(
        f"From {r.portfolios[0].simulation['simulations']:,} simulations built from real price history. "
        "Total returns over each period, not yearly rates."
    )
    months = list(TABLE_HORIZONS)
    if r.is_comparison:
        header = ["Outcome"] + [f"{a.label} {m} m" for m in months for a in r.portfolios]
        portfolio = [None] + [i for _ in months for i in range(len(r.portfolios))]
        body, better = [], []
        for label, _ in PERCENTILE_ROWS:
            vals, hits = [label], [False]
            for m in months:
                rr = rows_for(r, [x for x in return_measures(m) if x.label.startswith(label + " (")])[0]
                vals += rr.values
                hits += [False, rr.winner == 1]
            body.append(vals)
            better.append(hits)
    else:
        header = ["Outcome"] + [f"{m} months" for m in months]
        portfolio, better = [None] * len(header), None
        body = [
            [label] + [pct(r.current.horizons[m][label], True) for m in months]
            for label, _ in PERCENTILE_ROWS
        ]
    st.markdown(tables.table(header, body, portfolio, better, key, meanings), unsafe_allow_html=True)
    st.markdown(f"##### At a glance ({r.horizon_months} months)")
    for col, (n, (label, shown, best)) in zip(st.columns(4), enumerate(at_a_glance(r)), strict=True):
        with col.container(border=True, key=f"card_glance_{key}_{n}"):
            lines = "<br>".join(
                "<span style='white-space:nowrap'>"
                + (f"{tables.mark(i)}{html.escape(a.label)}: " if r.is_comparison else "")
                + f"<strong>{v}</strong>"
                + ("&nbsp;\u2713" if best == i else "")
                + "</span>"
                for i, (a, v) in enumerate(zip(r.portfolios, shown, strict=True))
            )
            st.markdown(
                f"<div class='cw-glance-row'><small>{tables.metric_link(label, key, meanings)}</small>"
                f"<br>{lines}</div>",
                unsafe_allow_html=True,
            )
    if r.is_comparison:
        st.markdown(f"##### Possible returns over {r.horizon_months} months, side by side")
        st.caption("Both charts in each row use the same scale, so they can be compared directly.")
    for chart, name in ((charts.fan_ui, "fan"), (charts.histogram_ui, "hist")):
        cols = st.columns(len(r.portfolios))
        for i, col in enumerate(cols):
            col.plotly_chart(chart(r, i), use_container_width=True, key=f"{key}_{name}_{i}")
    st.plotly_chart(charts.bars_ui(r), use_container_width=True, key=f"{key}_bars")

    n = 5
    if r.is_comparison:
        st.subheader("5. Comparison")
        st.info(r.sentence)
        if r.better_on:
            st.markdown("Where the model does better: " + ", ".join(r.better_on) + ".")
        if r.worse_on:
            st.markdown("Where the current portfolio does better: " + ", ".join(r.worse_on) + ".")
        n = 6
    notes = data_notes(r, ctx.names)
    if notes:
        st.subheader(f"{n}. Data notes")
        st.markdown("\n".join(f"- {x}" for x in notes))
        n += 1
    st.subheader(f"{n}. What these measures mean")
    st.markdown(tables.glossary_html(terms, key), unsafe_allow_html=True)
    download(data, f"{key}_bottom")
    st.caption(DISCLAIMER)
