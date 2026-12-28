"""Running an analysis, the on-screen report, and the clean view for showing it to a client."""

from __future__ import annotations

import html
import logging
from collections.abc import Callable
from dataclasses import dataclass, field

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
from conifer_harness.findings import findings, short_names
from conifer_harness.measures import (
    OTHER,
    VOLATILITY,
    at_a_glance,
    glossary,
    key_figures,
    pct,
    return_measures,
    risk_measures,
    rows_for,
)
from conifer_harness.report import (
    DISCLAIMER,
    SAVED_WEIGHTS,
    SCORES_TEXT,
    TITLE,
    ReportContext,
    about,
    build_pdf,
    data_notes,
    holdings_table,
    how_to_read_risk,
    no_grid,
    single_headline,
    type_splits,
    verdict,
)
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
PLAIN = {"displayModeBar": False}
TOP_HOLDINGS = 6  # named in the clean view; the rest are summed


def present_view(data: dict) -> None:
    """For a client to look at: the range of outcomes, then what the portfolio holds and how it is
    diversified. Saved names can hold a nickname, so none is shown here."""
    r: Report = data["report"]
    ctx: ReportContext = data["ctx"]
    many = r.is_comparison
    with st.container(key="present"):
        top = st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute")
        top.title(verdict(r)[0] if many else "The portfolio at a glance", anchor=False, width="content")
        top.button("Exit", key="present_exit", icon=":material/close:", on_click=state.stop_presenting)
        if many:
            better = [f"{r.portfolios[i].label} does better on {text}." for i, text in verdict(r)[1]]
            st.markdown(" ".join(better) or "No measure differs by much.")
        months = "1 month" if r.horizon_months == 1 else f"{r.horizon_months} months"
        glance = at_a_glance(r)
        rows = [
            (f"{tables.mark(i)}{html.escape(a.label)}" if many else "", [(k, v[i]) for k, v, _ in glance])
            for i, a in enumerate(r.portfolios)
        ]
        st.markdown(tables.outcomes_html(f"Possible outcomes over {months}", rows), unsafe_allow_html=True)
        # a comparison has a row of fans above a row of holdings; one portfolio has them side by side
        cols = (
            [*st.columns(2, gap="large"), *st.columns(2, gap="large")]
            if many
            else [*st.columns(2, gap="large")]
        )
        n = len(r.portfolios)
        for i, col in enumerate(cols[:n]):
            col.plotly_chart(charts.fan_simple_ui(r, i), key=f"present_fan_{i}", config=PLAIN)
        splits = type_splits(r, ctx)
        for i, (col, a) in enumerate(zip(cols[n:], r.portfolios, strict=True)):
            with col.container(key=f"present_holds_{i}"):
                st.subheader(f"{a.label}: what it holds" if many else "What it holds", anchor=False)
                kinds = sorted(splits[i][1].items(), key=lambda t: -t[1])
                st.html(theme.bars([(k, w, pct(w, places=0)) for k, w in kinds], full=1.0))
                if len(a.saved) > 1:
                    st.subheader("Largest holdings", anchor=False)
                    _present_holdings(a.saved, ctx.names)
        st.subheader("How well it is diversified", anchor=False)
        scores = [
            (m.label.split(" (")[0], m.meaning, [m.get(a) for a in r.portfolios])
            for m in OTHER
            if m.key in SCORES
        ]
        st.markdown(tables.scores_html(scores, [a.label for a in r.portfolios]), unsafe_allow_html=True)
        st.caption("Scores run from 0 to 100. Higher means better diversified.")
        for a in r.portfolios:
            if a.excluded:
                share = sum(e.weight for e in a.excluded) / sum(a.saved.values())
                whose = f"{a.label}: " if many else ""
                st.caption(f"{whose}{pct(share)} has no usable prices, so the figures cover the rest.")
        notes = data_notes(r, ctx.names)
        if notes:
            with st.expander("Notes on the data"):
                st.markdown("\n".join(f"- {x}" for x in notes))
        st.caption(f"Simulated from past prices, up to {r.prices_as_of}. {DISCLAIMER}")


SCORES = ("spread", "independence", "offset")


def _present_holdings(weights: dict[str, float], names: dict[str, str]) -> None:
    ranked = sorted(weights.items(), key=lambda t: -t[1])
    top = ranked[:TOP_HOLDINGS]
    brief = short_names(weights, names, 40)
    st.html(theme.bars([(brief[i], w, pct(w)) for i, w in top]))
    others = ranked[TOP_HOLDINGS:]
    if others:
        word = "holding makes" if len(others) == 1 else f"{len(others)} holdings make"
        st.caption(f"The other {word} up {pct(sum(w for _, w in others))}.")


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
        header, portfolio, better = ["Measure", "Value"], [None, 0], None
    body = [[r.label, *r.values] for r in rows]
    st.markdown(
        tables.table(header, body, portfolio, better, key, meanings, marks=report.is_comparison),
        unsafe_allow_html=True,
    )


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
    st.caption(f"Prepared by {ctx.prepared_by} · prices as of {r.prices_as_of}")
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

    st.subheader("1. Summary")
    if r.is_comparison:
        st.markdown(tables.verdict_html(*verdict(r), [a.label for a in r.portfolios]), unsafe_allow_html=True)
    else:
        st.markdown(tables.headline_html(*single_headline(r)), unsafe_allow_html=True)
    st.markdown(
        tables.findings_html(findings(r, ctx.names), [a.label for a in r.portfolios]),
        unsafe_allow_html=True,
    )
    if r.is_comparison:
        _figures(r, key, meanings)
    else:
        left, right = st.columns(2)
        shown = [(label, values[0]) for label, values, _ in key_figures(r)]
        left.markdown(tables.key_figures_html(shown, key, meanings), unsafe_allow_html=True)
        right.plotly_chart(charts.fan_ui(r), use_container_width=True, key=f"{key}_fan_0")
    st.caption(
        f"Returns and the chance of a loss are simulated over {r.horizon_months} months. Volatility and "
        f"the largest past fall are from {r.history_start} to {r.history_end}."
    )
    if r.is_comparison:
        _side_by_side(r, charts.fan_ui, f"{key}_fan")

    st.subheader("2. What drives the risk")
    _side_by_side(r, lambda rep, i: charts.risk_ui(rep, ctx.names, i), f"{key}_risk")
    for a in r.portfolios:
        if charts.risk_caption(a):
            st.caption(f"{a.label}: {charts.risk_caption(a)}" if r.is_comparison else charts.risk_caption(a))
    st.caption(how_to_read_risk(r))
    left, right = st.columns(2)
    with left:
        _measure_table(r, risk_measures(), key, meanings)
        st.caption(SCORES_TEXT)
    right.plotly_chart(charts.vol_gauge_ui(r), use_container_width=True, key=f"{key}_gauge")

    st.subheader("3. Possible outcomes")
    st.caption(
        f"From {r.portfolios[0].simulation['simulations']:,} simulations built from real price history. "
        "Total returns over each period, not yearly rates."
    )
    if r.is_comparison:
        _outcomes_table(r, key, meanings)
        _side_by_side(r, charts.histogram_ui, f"{key}_hist")
    else:
        left, right = st.columns(2)
        with left:
            _outcomes_table(r, key, meanings)
        right.plotly_chart(charts.histogram_ui(r), use_container_width=True, key=f"{key}_hist_0")

    st.subheader("4. Holdings")
    st.plotly_chart(charts.types_ui(type_splits(r, ctx)), use_container_width=True, key=f"{key}_types")
    head, rows, portfolio = holdings_table(r, ctx)
    with st.expander(f"All {len(rows)} holdings" if len(rows) > 1 else "The holding"):
        st.markdown(
            tables.table(
                head, rows, portfolio, None, key, meanings, text_columns=(0, 1), marks=r.is_comparison
            ),
            unsafe_allow_html=True,
        )
        if any(a.excluded for a in r.portfolios):
            st.caption(SAVED_WEIGHTS)

    st.subheader("5. Appendix")
    with st.expander("All measures"):
        _measure_table(r, VOLATILITY + OTHER, key, meanings)
    several = [(i, a) for i, a in enumerate(r.portfolios) if len(a.weights) > 1]
    if several:
        with st.expander("How the holdings move together"):
            for i, a in several:
                if a.correlation is None:
                    continue
                title = a.label if r.is_comparison else ""
                st.plotly_chart(
                    charts.correlation_ui(a.correlation, ctx.names, title),
                    use_container_width=True,
                    key=f"{key}_corr_{i}",
                )
                st.caption(" \u00b7 ".join(charts.correlation_key(a.correlation, ctx.names)))
            for line in no_grid(r):
                st.caption(line)
    notes = data_notes(r, ctx.names)
    if notes:
        with st.expander("Data notes"):
            st.markdown("\n".join(f"- {x}" for x in notes))
    with st.expander("What these measures mean"):
        st.markdown(tables.glossary_html(terms, key), unsafe_allow_html=True)
    with st.expander("About this report"):
        st.markdown("  \n".join(about(r, ctx)))
    download(data, f"{key}_bottom")
    st.caption(DISCLAIMER)


def _side_by_side(report: Report, chart: Callable, key: str) -> None:
    """The same chart for each portfolio, on the same scale."""
    for i, col in enumerate(st.columns(len(report.portfolios))):
        col.plotly_chart(chart(report, i), use_container_width=True, key=f"{key}_{i}")


def _figures(r: Report, key: str, meanings: dict[str, str]) -> None:
    """A comparison's key figures, with a line for each portfolio."""
    items = list(enumerate(key_figures(r)))
    for start in (0, 3):  # two rows of three
        for col, (n, (label, shown, best)) in zip(st.columns(3), items[start : start + 3], strict=True):
            lines = "<br>".join(
                "<span style='white-space:nowrap'>"
                + f"{tables.mark(i)}{html.escape(a.label)}: "
                + f"<strong>{v}</strong>"
                + ("&nbsp;\u2713" if best == i else "")
                + "</span>"
                for i, (a, v) in enumerate(zip(r.portfolios, shown, strict=True))
            )
            with col.container(border=True, key=f"card_glance_{key}_{n}"):
                st.markdown(
                    f"<div class='cw-glance-row'><small>{tables.metric_link(label, key, meanings)}</small>"
                    f"<br>{lines}</div>",
                    unsafe_allow_html=True,
                )


def _outcomes_table(r: Report, key: str, meanings: dict[str, str]) -> None:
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
        portfolio, better = [None] + [0] * len(months), None
        body = [
            [label] + [pct(r.current.horizons[m][label], True) for m in months]
            for label, _ in PERCENTILE_ROWS
        ]
    st.markdown(
        tables.table(header, body, portfolio, better, key, meanings, marks=r.is_comparison),
        unsafe_allow_html=True,
    )
