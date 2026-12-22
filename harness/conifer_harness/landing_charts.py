"""The landing page's illustration: two holdings that swing a lot, and their mix, which swings
less. Made-up numbers, labelled as such on the chart."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from conifer_harness.charts import COLORS


def together_illustration() -> go.Figure:
    t = np.linspace(0, 4 * np.pi, 160)
    a = 100 + 12 * np.sin(t) + 2.5 * t
    b = 100 - 12 * np.sin(t + 0.25) + 2.5 * t
    mix = (a + b) / 2
    fig = go.Figure()
    fig.add_scatter(x=t, y=a, name="Holding A", line={"color": "#60A5FA", "width": 2})
    fig.add_scatter(x=t, y=b, name="Holding B", line={"color": "#A78BFA", "width": 2})
    fig.add_scatter(x=t, y=mix, name="A + B together", line={"color": COLORS[0], "width": 4})
    fig.update_layout(
        height=260,
        margin={"l": 10, "r": 10, "t": 30, "b": 10},
        legend={"orientation": "h", "y": -0.05},
        title={"text": "Illustration (made-up numbers)", "font": {"size": 12}},
        xaxis={"visible": False},
        yaxis={"visible": False},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig
