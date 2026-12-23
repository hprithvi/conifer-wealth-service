"""Pictures drawn only for the landing page: ten dominoes falling together on the first
screen, the try-it-yourself chart, and the first page of the sample PDF."""

from __future__ import annotations

import io

import numpy as np
import plotly.graph_objects as go

from conifer_harness.analysis import PortfolioAnalysis
from conifer_harness.charts import COLORS, TRADING_DAYS_PER_MONTH, _rgba
from conifer_harness.theme import MUTED, RULE

CLEAR = "rgba(0,0,0,0)"


def hero_art() -> str:
    """Ten dominoes, nine of which fall together: a drawing (static/landing/falling-together.svg, from
    scripts/draw_hero.py), not data, so it carries no figures. The callouts sit by what they name."""
    alt = "Ten dominoes in a row: nine are falling together and one still stands"
    return (
        f'<div class="cw-art"><img alt="{alt}" src="app/static/landing/falling-together.svg">'
        '<div class="cw-end cw-holds">One holds</div>'
        '<div class="cw-end cw-falls">Nine fall together</div></div>'
    )


def mix_chart(mine: PortfolioAnalysis, start: PortfolioAnalysis | None) -> go.Figure:
    """The range of outcomes for the visitor's portfolio, with the starting portfolio's range dashed
    behind it (None while they are the same)."""
    fan, green = mine.fan, COLORS[0]
    fans = [fan] if start is None else [fan, start.fan]
    x = np.arange(len(fan.bands[50])) / TRADING_DAYS_PER_MONTH
    fig = go.Figure()
    if start is not None:
        for k in (90, 10):
            fig.add_scatter(
                x=x, y=start.fan.bands[k] * 100, mode="lines", hoverinfo="skip",
                line={"color": MUTED, "width": 1.5, "dash": "dash"},
            )  # fmt: skip
    hover = "%{y:+.1f}%"
    edge = {"width": 0, "color": green}
    fig.add_scatter(x=x, y=fan.bands[90] * 100, mode="lines", line=edge, name="Top 10%", hovertemplate=hover)
    fig.add_scatter(
        x=x, y=fan.bands[10] * 100, mode="lines", line=edge, fill="tonexty", fillcolor=_rgba(green, 0.2),
        name="Bottom 10%", hovertemplate=hover,
    )  # fmt: skip
    fig.add_scatter(
        x=x, y=fan.bands[50] * 100, mode="lines", line={"width": 3, "color": green}, name="Median",
        hovertemplate=hover,
    )  # fmt: skip
    fig.add_hline(y=0, line_color=MUTED, line_width=1)
    lows = [f.bands[10].min() * 100 for f in fans]
    highs = [f.bands[90].max() * 100 for f in fans]
    pad = (max(highs) - min(lows)) * 0.06
    fig.update_layout(
        height=330,
        margin={"l": 0, "r": 8, "t": 10, "b": 40},
        showlegend=False,
        hovermode="x unified",
        paper_bgcolor=CLEAR,
        plot_bgcolor=CLEAR,
        xaxis={
            "title": "Months from today", "dtick": 3, "showgrid": False, "range": [0, x[-1]],
            "hoverformat": ".1f", "fixedrange": True,
        },
        yaxis={
            "ticksuffix": "%", "gridcolor": RULE, "zeroline": False, "fixedrange": True,
            "range": [min(lows) - pad, max(highs) + pad],
        },
    )  # fmt: skip
    return fig


def page_image(pdf: bytes, page: int = 0, scale: float = 1.7) -> bytes:
    """One page of a PDF as a PNG."""
    import pypdfium2

    doc = pypdfium2.PdfDocument(pdf)
    try:
        out = io.BytesIO()
        doc[page].render(scale=scale).to_pil().save(out, format="PNG", optimize=True)
        return out.getvalue()
    finally:
        doc.close()
