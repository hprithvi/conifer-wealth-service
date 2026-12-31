"""Two pages anyone can read, logged in or not: how asset classes have moved, and how Conifer works."""

from __future__ import annotations

import html
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from conifer_harness import asset_history as history
from conifer_harness.theme import MUTED, RULE, TEXT

METHOD_FILE = Path(__file__).resolve().parents[1] / "content" / "how-conifer-works.md"
UP, DOWN = "59, 99, 209", "180, 83, 9"  # blue and burnt orange: told apart by colour-blind readers too


def scroll_to_top(page: str) -> None:
    """Streamlit keeps the scroll position when the page changes, so a button low on one page would open
    the next one halfway down. The page's name makes the script new, so it runs on every change."""
    st.html(
        f"""<script>/* {page} */document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);</script>""",
        unsafe_allow_javascript=True,
    )


def signed(x: float) -> str:
    return f"{x:+.1f}%".replace("-", "\u2212")


def growth_chart() -> go.Figure:
    """What 100 rupees became. Only assets with all ten years, each named where its line ends."""
    fig = go.Figure()
    x = [history.YEARS[0] - 1, *history.YEARS]
    ends = []
    for a in history.ASSETS:
        if not a.complete:
            continue
        y = a.growth()
        ends.append((y[-1], a))
        fig.add_scatter(
            x=x, y=y, mode="lines", name=a.name, line={"color": a.color, "width": 2.5},
            hovertemplate="\u20b9%{y:.0f}",
        )  # fmt: skip
    low, high = 60, max(end for end, _ in ends) * 1.06
    at = low
    for end, a in sorted(ends, key=lambda t: t[0]):  # spread out, so no two names overlap
        at = max(end, at + (high - low) * 0.065)
        short = a.name.removeprefix("Government ").capitalize()  # leaves the lines more room on a phone
        fig.add_annotation(
            x=1, xref="paper", y=at, text=f"{short} <b>\u20b9{end:.0f}</b>", showarrow=False, xanchor="left",
            xshift=8, font={"size": 14, "color": TEXT},
        )  # fmt: skip
    fig.add_hline(y=100, line_color=MUTED, line_width=1)
    fig.update_layout(
        height=430, margin={"l": 0, "r": 130, "t": 10, "b": 50}, hovermode="x unified",
        legend={"orientation": "h", "y": -0.12},
        xaxis={
            "tickvals": [x[0], 2020, x[-1]], "showgrid": False, "fixedrange": True, "range": [x[0], x[-1]],
        },
        yaxis={"gridcolor": RULE, "tickprefix": "\u20b9", "range": [low, high], "fixedrange": True},
    )  # fmt: skip
    return fig


def _cell(value: float | None) -> str:
    if value is None:
        return '<td class="cw-num">\u2013</td>'
    strength = min(abs(value) / 60, 1) * 0.4 + 0.04
    shade = f"rgba({UP if value >= 0 else DOWN}, {strength:.2f})"
    return f'<td class="cw-num" style="background:{shade}">{signed(value)}</td>'


def years_html() -> str:
    """Every calendar year, tinted by size: blue for a gain, orange for a loss."""
    head = "".join(f'<th class="cw-num">{html.escape(a.name)}</th>' for a in history.ASSETS)
    rows = "".join(
        f"<tr><td>{y}</td>{''.join(_cell(a.returns.get(y)) for a in history.ASSETS)}</tr>"
        for y in reversed(history.YEARS)
    )
    return (
        f'<div class="cw-table-wrap"><table class="cw-table"><thead><tr><th>Year</th>{head}</tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def summary_html() -> str:
    rows = []
    for a in history.ASSETS:
        (best, up), (worst, down) = a.best(), a.worst()
        years = "" if a.complete else f" ({len(a.returns)} years)"
        cells = (
            f"{signed(a.yearly())}{years}", f"{signed(up)} in {best}", f"{signed(down)} in {worst}",
            f"{signed(a.fall)}<small>{a.fell}</small>",
        )  # fmt: skip
        rows.append(
            f"<tr><td><strong>{html.escape(a.name)}</strong><small>{html.escape(a.about)}</small></td>"
            f"<td>{a.group}</td>" + "".join(f'<td class="cw-num">{c}</td>' for c in cells) + "</tr>"
        )
    head = "".join(
        f'<th class="{c}">{h}</th>'
        for h, c in (
            ("Asset", ""), ("Group", ""), ("Growth a year", "cw-num"), ("Best year", "cw-num"),
            ("Worst year", "cw-num"), ("Largest fall", "cw-num"),
        )
    )  # fmt: skip
    return (
        f'<div class="cw-table-wrap"><table class="cw-table"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def history_page() -> None:
    st.title(history.TITLE, anchor=False)
    st.info(history.BANNER, icon=":material/school:")
    st.markdown(history.INTRO)
    st.subheader("What \u20b9100 at the end of 2015 became", anchor=False)
    st.plotly_chart(growth_chart(), use_container_width=True, key="history_growth",
                    config={"displayModeBar": False})  # fmt: skip
    st.caption("Silver isn't drawn, because Indian silver ETFs only have full years from 2023.")
    st.subheader("Gains and falls", anchor=False)
    st.markdown(summary_html(), unsafe_allow_html=True)
    st.subheader("Year by year", anchor=False)
    st.markdown(years_html(), unsafe_allow_html=True)
    st.subheader("What the ten years show", anchor=False)
    for start in range(0, len(history.LESSONS), 2):
        for col, (title, text) in zip(
            st.columns(2, gap="large"), history.LESSONS[start : start + 2], strict=False
        ):
            col.markdown(f"**{title}**  \n{text}")
    st.subheader("Where the figures come from", anchor=False)
    lines = [f"- **{a.name}:** {a.tracks}, as calculated by [TipSheet]({a.url})." for a in history.ASSETS]
    lines += [f"- [{name}]({url}) {what}." for name, url, what in history.SOURCES]
    st.markdown("\n".join(lines))
    st.markdown("\n".join(f"- {n}" for n in history.NOTES))


def method_page() -> None:
    st.markdown(METHOD_FILE.read_text(encoding="utf-8"))
