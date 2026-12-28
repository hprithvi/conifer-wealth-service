"""Charts for the report: Plotly figures for the screen, matplotlib PNGs for the PDF.

Both are drawn from the same data, in the same colours and font, so the screen and the PDF show the
same picture.
"""

from __future__ import annotations

import io
import string

import matplotlib
import matplotlib.font_manager

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from conifer_harness.analysis import PortfolioAnalysis, Report  # noqa: E402
from conifer_harness.classify import (  # noqa: E402
    DEBT,
    EQUITY,
    GOLD,
    HYBRID,
    INTERNATIONAL,
    ORDER,
    OTHER,
    STOCKS,
)
from conifer_harness.findings import short_names  # noqa: E402
from conifer_harness.measures import VOL_BANDS  # noqa: E402
from conifer_harness.theme import FONT, FONT_FILES, MUTED, RULE, TEXT  # noqa: E402

for _file in FONT_FILES.values():
    matplotlib.font_manager.fontManager.addfont(_file)
plt.rcParams.update(
    {
        "font.family": [FONT, "DejaVu Sans"],  # the second only for characters the first lacks
        "axes.unicode_minus": False,
        "text.color": TEXT,
        "axes.labelcolor": MUTED,
        "axes.edgecolor": MUTED,
        "axes.titlelocation": "left",
        "axes.titleweight": "bold",
        "xtick.color": MUTED,
        "ytick.color": MUTED,
    }
)

TRADING_DAYS_PER_MONTH = 21
# Conifer brand: green for the current (or single) portfolio, blue for the model. Distinct in
# lightness as well as hue, so they stay apart for colour-blind readers.
COLORS = ["#0F7B57", "#3B63D1"]
TYPE_COLORS = {
    STOCKS: "#0C3B2C",
    EQUITY: "#0F9D6E",
    INTERNATIONAL: "#3B63D1",
    HYBRID: "#9DB8F2",
    DEBT: "#8A9690",
    GOLD: "#F2B33D",
    OTHER: "#D9E2DC",
}
WEIGHT_COLOR = "#B4C1BA"  # weights are grey, so the coloured bar is always the risk
VOL_COLORS = ("#10B981", "#F59E0B", "#EF4444")  # low, moderate, high


def short(name: str, n: int = 38) -> str:
    return name if len(name) <= n else name[: n - 1] + "\u2026"


def letters(n: int) -> list[str]:
    return list(string.ascii_uppercase[:n])


def _png(fig, tight: bool = True) -> bytes:
    """tight crops to what is drawn. Without it the picture is exactly the figure's size, so text
    comes out in the PDF at the size it was given."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight" if tight else None)
    plt.close(fig)
    return buf.getvalue()


def _fan_x(fan) -> np.ndarray:
    return np.arange(fan.bands[50].shape[0]) / TRADING_DAYS_PER_MONTH


# -- allocation -----------------------------------------------------------------------------------
def types_ui(splits: list[tuple[str, dict[str, float]]]) -> go.Figure:
    """One bar per portfolio, split by asset type. splits: (label, {type: share}). The legend carries
    every share, including those too thin to label."""
    fig = go.Figure()
    for kind in _kinds(splits):
        values = [split.get(kind, 0.0) * 100 for _, split in splits]
        fig.add_trace(
            go.Bar(
                name=f"{kind} {' / '.join(f'{v:.1f}%' for v in values)}",
                orientation="h", y=[label for label, _ in splits], x=values,
                marker={"color": TYPE_COLORS[kind], "line": {"color": "white", "width": 2}},
                text=[f"{v:.0f}%" if v >= 6 else "" for v in values], textposition="inside",
                insidetextanchor="middle", textangle=0,
                hovertemplate="%{y}, " + kind + ": %{x:.1f}%<extra></extra>",
            )
        )  # fmt: skip
    fig.update_layout(
        barmode="stack",
        height=130 + 45 * len(splits),
        margin={"t": 10, "b": 10, "l": 10, "r": 10},
        xaxis={"visible": False},
        yaxis={"autorange": "reversed", "showticklabels": len(splits) > 1},
        legend={"orientation": "h", "y": -0.1, "x": 0, "traceorder": "normal"},
    )
    return fig


def types_png(splits: list[tuple[str, dict[str, float]]]) -> bytes:
    """The same bars for the PDF."""
    fig, ax = plt.subplots(figsize=(7.0, 0.35 + 0.32 * len(splits)))
    left = np.zeros(len(splits))
    for kind in _kinds(splits):
        values = np.array([split.get(kind, 0.0) for _, split in splits])
        shares = " / ".join(f"{v:.1%}" for v in values)
        bars = ax.barh(
            range(len(splits)), values, left=left, height=0.72, color=TYPE_COLORS[kind],
            edgecolor="white", lw=1.5, label=f"{kind} {shares}",
        )  # fmt: skip
        for b, v in zip(bars, values, strict=True):
            if v >= 0.06:
                x, y = b.get_x() + v / 2, b.get_y() + b.get_height() / 2
                ax.text(x, y, f"{v:.0%}", ha="center", va="center", fontsize=8, color=_ink(TYPE_COLORS[kind]))
        left += values
    ax.set_xlim(0, max(1.0, float(left.max())))
    ax.set_yticks(range(len(splits)), [label if len(splits) > 1 else "" for label, _ in splits], fontsize=8)
    ax.tick_params(length=0)
    ax.set_xticks([])
    ax.invert_yaxis()
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.legend(
        loc="upper left", bbox_to_anchor=(0, 0), ncols=4, fontsize=7.5, frameon=False, handlelength=1,
        borderaxespad=0.3, columnspacing=1.4,
    )  # fmt: skip
    return _png(fig)


def _kinds(splits: list[tuple[str, dict[str, float]]]) -> list[str]:
    return [k for k in ORDER if any(k in split for _, split in splits)]


def _ink(color: str) -> str:
    """White or dark text, whichever reads better on the colour."""
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return "white" if 0.299 * r + 0.587 * g + 0.114 * b < 140 else TEXT


# -- share of risk --------------------------------------------------------------------------------
MAX_RISK_ROWS = 10  # the holdings table has the rest


def _risk_rows(a: PortfolioAnalysis, names: dict[str, str]) -> list[tuple[str, float, float]]:
    """(name, weight, share of risk) in percent, the largest share of risk first."""
    top = sorted(a.risk_share, key=lambda i: -a.risk_share[i])[:MAX_RISK_ROWS]
    short = short_names(a.risk_share, names, 36)
    return [(short[i], a.analysed[i] * 100, a.risk_share[i] * 100) for i in top]


def risk_caption(a: PortfolioAnalysis) -> str:
    if len(a.risk_share) <= MAX_RISK_ROWS:
        return ""
    return f"The {MAX_RISK_ROWS} largest shares of risk, out of {len(a.risk_share)} holdings."


def risk_ui(report: Report, names: dict[str, str], i: int = 0) -> go.Figure:
    """Each holding's weight beside its share of the portfolio's risk."""
    rows = _risk_rows(report.portfolios[i], names)
    labels = [r[0] for r in rows]
    fig = go.Figure()
    for name, k, color in (("Weight", 1, WEIGHT_COLOR), ("Share of risk", 2, COLORS[i])):
        values = [r[k] for r in rows]
        fig.add_trace(
            go.Bar(
                name=name, orientation="h", y=labels, x=values, marker_color=color,
                text=[f"{v:.0f}%" for v in values], textposition="outside", cliponaxis=False,
                hovertemplate="%{y}<br>" + name + ": %{x:.1f}%<extra></extra>",
            )
        )  # fmt: skip
    fig.update_layout(
        title=_panel_title(report, i, "weight and share of risk"),
        barmode="group",
        bargap=0.3,
        height=130 + 48 * len(rows),
        margin={"t": 50, "b": 10, "r": 40},
        xaxis={"visible": False},
        yaxis={"autorange": "reversed", "automargin": True},
        legend={"orientation": "h", "y": -0.05, "traceorder": "normal"},
    )
    return fig


def risk_png(report: Report, names: dict[str, str], i: int = 0) -> bytes:
    rows = _risk_rows(report.portfolios[i], names)
    fig, ax = plt.subplots(figsize=(4.41, 0.35 + 0.32 * len(rows)), layout="constrained")
    y = np.arange(len(rows))
    for name, k, color, off in (("Weight", 1, WEIGHT_COLOR, -0.19), ("Share of risk", 2, COLORS[i], 0.19)):
        values = [r[k] for r in rows]
        ax.barh(y + off, values, height=0.36, color=color, label=name)
        for at, v in zip(y + off, values, strict=True):
            ax.annotate(
                f"{v:.0f}%", (v, at), xytext=(3 if v >= 0 else -3, 0), textcoords="offset points",
                va="center", ha="left" if v >= 0 else "right", fontsize=7,
            )  # fmt: skip
    ax.axvline(0, color=RULE, lw=0.8)
    low, high = min(0.0, *(r[2] for r in rows)), max(max(r[1:]) for r in rows)
    ax.set_xlim(low * 1.3, high * 1.12)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=7.5, color=TEXT)
    ax.tick_params(length=0)
    ax.set_xticks([])
    ax.invert_yaxis()
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.legend(loc="outside upper left", ncols=2, fontsize=7.5, frameon=False, borderaxespad=0)
    return _png(fig, tight=False)


# -- volatility -----------------------------------------------------------------------------------
def vol_gauge_ui(report: Report) -> go.Figure:
    fig = go.Figure()
    n = len(report.portfolios)
    for i, a in enumerate(report.portfolios):
        fig.add_trace(
            go.Indicator(
                mode="gauge+number",
                value=a.annual_volatility * 100,
                number={"suffix": "%", "valueformat": ".1f"},
                title={"text": _panel_title(report, i, "annual volatility")},
                domain={"x": [i / n + 0.03, (i + 1) / n - 0.03], "y": [0, 1]},
                gauge={
                    "axis": {"range": [0, 50]},
                    "bar": {"color": COLORS[i]},
                    "steps": [
                        {"range": [lo, hi], "color": _rgba(c, 0.35)}
                        for (lo, hi, _), c in zip(VOL_BANDS, VOL_COLORS, strict=True)
                    ],
                },
            )
        )
    fig.update_layout(height=280, margin={"t": 60, "b": 10, "l": 30, "r": 30})
    return fig


def vol_gauge_png(report: Report) -> bytes:
    """Small enough to sit beside the share-of-risk chart."""
    n = len(report.portfolios)
    fig, ax = plt.subplots(figsize=(2.6, 0.55 + 0.32 * n))
    for (lo, hi, name), c in zip(VOL_BANDS, VOL_COLORS, strict=True):
        ax.axvspan(lo, hi, color=c, alpha=0.35, lw=0)
        ax.text((lo + hi) / 2, -0.62, name, ha="center", va="bottom", fontsize=7, color=MUTED)
    for i, a in enumerate(report.portfolios):
        v = a.annual_volatility * 100
        ax.barh(i, min(v, 50), height=0.4, color=COLORS[i])
        ax.text(min(v, 38) + 1, i, f"{v:.1f}%", va="center", fontsize=7.5)
    ax.set_yticks(range(n), [a.label if n > 1 else "" for a in report.portfolios], fontsize=7.5)
    ax.set_xlim(0, 50)
    ax.set_ylim(n - 0.5, -0.55)
    ax.set_xlabel("Annual volatility (%)", fontsize=7.5)
    ax.tick_params(labelsize=7, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    return _png(fig)


# -- correlation ----------------------------------------------------------------------------------
def correlation_ui(corr: pd.DataFrame, names: dict[str, str], title: str) -> go.Figure:
    keys = letters(len(corr))
    fig = go.Figure(
        go.Heatmap(
            z=corr.values,
            x=keys,
            y=keys,
            zmin=-1,
            zmax=1,
            colorscale="RdBu",
            text=np.round(corr.values, 2),
            texttemplate="%{text}",
            colorbar={"title": "Correlation"},
            hovertext=[[f"{names.get(r, r)} vs {names.get(c, c)}" for c in corr.columns] for r in corr.index],
        )
    )
    fig.update_layout(title=title, height=360, margin={"t": 50, "b": 10}, yaxis={"autorange": "reversed"})
    return fig


def correlation_png(corr: pd.DataFrame, names: dict[str, str], title: str) -> bytes:
    keys = letters(len(corr))
    size = 2.2 + 0.55 * len(corr)
    fig, ax = plt.subplots(figsize=(size + 1.2, size))
    im = ax.imshow(corr.values, cmap="RdBu", vmin=-1, vmax=1)
    for i in range(len(corr)):
        for j in range(len(corr)):
            v = corr.values[i, j]
            ax.text(
                j,
                i,
                f"{v:.2f}",
                ha="center",
                va="center",
                fontsize=8,
                color="white" if abs(v) > 0.6 else "black",
            )
    ax.set_xticks(range(len(keys)), keys, fontsize=8)
    ax.set_yticks(range(len(keys)), keys, fontsize=8)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04).ax.tick_params(labelsize=7)
    ax.set_title(title, fontsize=10)
    return _png(fig)


def correlation_key(corr: pd.DataFrame, names: dict[str, str]) -> list[str]:
    return [f"{k}: {names.get(c, c)}" for k, c in zip(letters(len(corr)), corr.columns, strict=True)]


# -- future returns -------------------------------------------------------------------------------
MARKS = (("Bottom 10%", "#B45309"), ("Median", "#111111"), ("Top 10%", "#1D4ED8"))


def _fan_range(report: Report) -> list[float]:
    """One y-axis range for every portfolio's fan, so side-by-side fans compare directly."""
    lo = min(float(a.fan.bands[10].min()) for a in report.portfolios) * 100
    hi = max(float(a.fan.bands[90].max()) for a in report.portfolios) * 100
    pad = (hi - lo) * 0.25  # room for the sample paths that stray outside the band
    return [lo - pad, hi + pad]


def _bins(report: Report, n: int = 50) -> np.ndarray:
    """Shared histogram bins (percent) covering all portfolios, trimmed to the middle 99%."""
    lo = min(np.percentile(a.fan.finals, 0.5) for a in report.portfolios) * 100
    hi = max(np.percentile(a.fan.finals, 99.5) for a in report.portfolios) * 100
    return np.linspace(lo, hi, n + 1)


def _panel_title(report: Report, i: int, what: str) -> str:
    return f"{report.portfolios[i].label}: {what}" if report.is_comparison else what[:1].upper() + what[1:]


def fan_ui(report: Report, i: int = 0) -> go.Figure:
    """The fan of possible paths for one portfolio (index i). In a comparison every panel uses the
    same y-axis range, so the two can be shown side by side."""
    a, c = report.portfolios[i], COLORS[i]
    f = a.fan
    x = _fan_x(f)
    fig = go.Figure()
    for path in f.sample_paths:
        fig.add_trace(
            go.Scatter(
                x=x, y=path * 100, mode="lines", line={"width": 0.6, "color": c},
                opacity=0.3, showlegend=False, hoverinfo="skip",
            )
        )  # fmt: skip
    for lo, hi, op, name in ((10, 90, 0.35, "Middle 80% of outcomes (bottom 10% to top 10%)"),):
        fig.add_trace(
            go.Scatter(
                x=x, y=f.bands[hi] * 100, mode="lines", line={"width": 0}, showlegend=False, hoverinfo="skip"
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x, y=f.bands[lo] * 100, mode="lines", line={"width": 0}, fill="tonexty",
                fillcolor=_rgba(c, op), name=name,
            )
        )  # fmt: skip
    fig.add_trace(
        go.Scatter(
            x=x,
            y=f.bands[50] * 100,
            mode="lines",
            name="Median",
            line={"width": 3, "color": c, "dash": "dash" if i == 1 else "solid"},
        )
    )
    fig.add_hline(y=0, line_color="#888", line_width=1)
    fig.update_layout(
        title=_panel_title(report, i, f"possible paths over {report.horizon_months} months"),
        xaxis_title="Months from today",
        yaxis_title="Cumulative return (%)",
        yaxis_range=_fan_range(report),
        height=420,
        margin={"t": 50, "b": 40},
        legend={"orientation": "h", "y": -0.22},
    )
    return fig


def fan_simple_ui(report: Report, i: int = 0) -> go.Figure:
    """The fan for showing a client: the band and its median, each labelled where it ends. Panels of a
    comparison share a y-axis range."""
    a, c = report.portfolios[i], COLORS[i]
    bands, x = a.fan.bands, _fan_x(a.fan)
    fig = go.Figure()
    for q, style in ((90, {}), (10, {"fill": "tonexty", "fillcolor": _rgba(c, 0.22)})):
        fig.add_trace(
            go.Scatter(x=x, y=bands[q] * 100, mode="lines", line={"width": 0}, hoverinfo="skip", **style)
        )
    fig.add_trace(
        go.Scatter(x=x, y=bands[50] * 100, mode="lines", line={"width": 4, "color": c}, hoverinfo="skip")
    )
    lo = min(float(p.fan.bands[10].min()) for p in report.portfolios) * 100
    hi = max(float(p.fan.bands[90].max()) for p in report.portfolios) * 100
    pad = max(hi - lo, 1.0) * 0.08
    fig.add_hline(y=0, line_color=MUTED, line_width=1)
    ends = a.horizons[report.horizon_months]
    gap = (hi - lo + 2 * pad) * 0.13  # two lines of text
    middle = ends["Median"] * 100
    for label, at in (
        ("Top 10%", max(ends["Top 10%"] * 100, middle + gap)),
        ("Median", middle),
        ("Bottom 10%", min(ends["Bottom 10%"] * 100, middle - gap)),
    ):
        fig.add_annotation(
            x=1, xref="paper", y=at, text=f"{label}<br><b>{ends[label]:+.1%}</b>", showarrow=False,
            xanchor="left", xshift=8, align="left", font={"size": 15, "color": TEXT},
        )  # fmt: skip
    fig.update_layout(
        title=_panel_title(report, i, "range of outcomes"),
        title_font_size=20,
        showlegend=False,
        height=460,
        margin={"t": 56, "b": 50, "l": 10, "r": 100},
        font={"size": 15},
        xaxis={"title": "Months from today", "range": [0, float(x[-1])], "showgrid": False},
        yaxis={"range": [lo - pad, hi + pad], "ticksuffix": "%", "nticks": 6, "automargin": True},
    )
    return fig


def density(finals: np.ndarray, grid: np.ndarray) -> np.ndarray:
    """Gaussian kernel density of returns (both in percent) on a grid, Silverman's bandwidth. Used
    instead of a histogram so the spread reads as one smooth shape."""
    x = np.asarray(finals, dtype=float)
    h = 1.06 * x.std() * len(x) ** -0.2 or 1.0
    z = (grid[:, None] - x[None, :]) / h
    return np.exp(-0.5 * z * z).sum(axis=1) / (len(x) * h * np.sqrt(2 * np.pi))


def _density_grid(report: Report) -> tuple[np.ndarray, list[np.ndarray]]:
    bins = _bins(report)
    grid = np.linspace(bins[0], bins[-1], 240)
    return grid, [density(a.fan.finals * 100, grid) for a in report.portfolios]


# Portfolio B is drawn with a hatched fill and dashed median, so A and B differ without colour too.
PATTERN_B_UI = {"shape": "/", "size": 7, "solidity": 0.25}


def histogram_ui(report: Report, i: int = 0) -> go.Figure:
    """Smooth spread of final returns for one portfolio, with bottom 10% / median / top 10% marked.
    Shared axes across a comparison's panels."""
    a, c = report.portfolios[i], COLORS[i]
    grid, dens = _density_grid(report)
    fill = {"fillcolor": _rgba(c, 0.35)}
    if i == 1:
        fill["fillpattern"] = {**PATTERN_B_UI, "fgcolor": c}
    fig = go.Figure(
        go.Scatter(
            x=grid, y=dens[i], mode="lines", line={"color": c, "width": 2.5}, fill="tozeroy",
            showlegend=False, hoverinfo="skip", **fill,
        )
    )  # fmt: skip
    h = a.horizons[report.horizon_months]
    for k, (label, color) in enumerate(MARKS):
        x = h[label] * 100
        fig.add_vline(x=x, line_dash="dash", line_color=color)
        fig.add_annotation(  # staggered so the three labels never overlap
            x=x, y=1.0 - 0.09 * k, yref="paper", text=f"{label}: {h[label]:+.1%}",
            showarrow=False, xanchor="left", xshift=4, font={"color": color}, bgcolor="rgba(255,255,255,0.9)",
        )  # fmt: skip
    fig.update_layout(
        title=_panel_title(report, i, f"spread of {report.horizon_months}-month returns"),
        xaxis_title="Return (%)",
        yaxis_title="Likelihood",
        xaxis_range=[grid[0], grid[-1]],
        yaxis_range=[0, max(float(d.max()) for d in dens) * 1.35],  # room for the labels
        yaxis_showticklabels=False,
        height=360,
        margin={"t": 50},
    )
    return fig


def fan_png(report: Report) -> bytes:
    n = len(report.portfolios)
    fig, axes = plt.subplots(1, n, figsize=(7.0, 3.2 if n > 1 else 3.6), sharey=True, squeeze=False)
    for i, (a, ax) in enumerate(zip(report.portfolios, axes[0], strict=True)):
        f, c = a.fan, COLORS[i]
        x = _fan_x(f)
        for path in f.sample_paths:
            ax.plot(x, path * 100, color=c, lw=0.5, alpha=0.15)
        ax.fill_between(x, f.bands[10] * 100, f.bands[90] * 100, color=c, alpha=0.25, lw=0, label="10-90%")
        ax.plot(x, f.bands[50] * 100, color=c, lw=2.2, ls="--" if i == 1 else "-", label="Median")
        ax.axhline(0, color="#888", lw=0.8)
        ax.set_xlabel("Months from today", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=6.5, frameon=False, loc="upper left")
        ax.set_title(_panel_title(report, i, f"paths over {report.horizon_months} months"), fontsize=9)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0][0].set_ylabel("Cumulative return (%)", fontsize=8)
    axes[0][0].set_ylim(*_fan_range(report))
    return _png(fig)


def histogram_png(report: Report) -> bytes:
    """One panel for each portfolio. A single one is half a page wide, to sit beside its table."""
    n = len(report.portfolios)
    fig, axes = plt.subplots(1, n, figsize=(3.5 * n, 2.9), sharex=True, sharey=True, squeeze=False)
    grid, dens = _density_grid(report)
    for i, (a, ax) in enumerate(zip(report.portfolios, axes[0], strict=True)):
        c = COLORS[i]
        ax.fill_between(grid, dens[i], color=c, alpha=0.3, lw=0, hatch="///" if i == 1 else None)
        ax.plot(grid, dens[i], color=c, lw=1.8)
        h = a.horizons[report.horizon_months]
        for label, color in MARKS:
            ax.axvline(h[label] * 100, color=color, ls="--", lw=1.1, label=f"{label}: {h[label]:+.1%}")
        ax.set_xlabel("Return (%)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.set_yticks([])
        ax.legend(fontsize=6.5, loc="upper left", framealpha=0.95, edgecolor="none")
        ax.set_title(_panel_title(report, i, f"spread of {report.horizon_months}-month returns"), fontsize=9)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
    axes[0][0].set_ylabel("Likelihood", fontsize=8)
    axes[0][0].set_ylim(0, max(float(d.max()) for d in dens) * 1.45)  # room for the legend
    axes[0][0].set_xlim(grid[0], grid[-1])
    return _png(fig)


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"
