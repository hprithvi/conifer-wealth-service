"""Pictures drawn only for the landing page: the sample's possible outcomes across the first screen,
the try-it-yourself chart, and the first page of the sample PDF."""

from __future__ import annotations

import base64
import io

import numpy as np
import plotly.graph_objects as go

from conifer_harness.analysis import PortfolioAnalysis, Report
from conifer_harness.charts import COLORS, TRADING_DAYS_PER_MONTH, _rgba
from conifer_harness.theme import LIME, MUTED, RULE

CLEAR = "rgba(0,0,0,0)"
W, H = 1440, 360


def hero_art(report: Report, paths: int = 14) -> str:
    """The first sample portfolio's simulated year as a full-width drawing, with its three end points
    in words. Paths may leave the frame; the shaded band never does."""
    fan = report.portfolios[0].fan
    lo, mid, hi = (fan.bands[k] * 100 for k in (10, 50, 90))
    spread = hi[-1] - lo[-1]
    top = max(hi.max(), hi[-1] + 0.6 * spread)
    bottom = min(lo.min(), lo[-1] - 0.45 * spread)

    def height(y):
        return (top - np.asarray(y)) / (top - bottom)

    days = np.unique(np.linspace(0, len(mid) - 1, 90).astype(int))
    x = days / (len(mid) - 1) * W

    def line(y) -> str:
        return " L".join(f"{a:.1f},{b:.1f}" for a, b in zip(x, height(y[days]) * H, strict=True))

    back = " L".join(line(lo).split(" L")[::-1])
    stroke = f'fill="none" stroke="{LIME}" vector-effect="non-scaling-stroke"'
    thin = "".join(f'<path d="M{line(p * 100)}" {stroke} opacity="0.3"/>' for p in fan.sample_paths[:paths])
    ends = (
        ("1 in 10 ended above", hi[-1], "calc({}% - 4.6rem)"),
        ("Half ended above", mid[-1], "calc({}% - 4.4rem)"),
        ("1 in 10 ended below", lo[-1], "calc({}% + 0.5rem)"),
    )
    labels = "".join(
        f'<div class="cw-end" style="top:{where.format(f"{float(height(v)) * 100:.1f}")}">'
        f"<span>{words}</span><b>{v:+.0f}%</b></div>"
        for words, v, where in ends
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">'
        f'<path d="M{line(hi)} L{back}Z" fill="{LIME}" opacity="0.17"/>{thin}'
        f'<path d="M{line(mid)}" {stroke} stroke-width="3.5"/></svg>'
    )
    # As an image, because Streamlit strips drawings written directly into HTML.
    data = base64.b64encode(svg.encode()).decode()
    return f'<div class="cw-art"><img alt="" src="data:image/svg+xml;base64,{data}">{labels}</div>'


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
