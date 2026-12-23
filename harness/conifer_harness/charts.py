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

from conifer_harness.analysis import TABLE_HORIZONS, Report  # noqa: E402
from conifer_harness.theme import FONT, FONT_FILES, MUTED, TEXT  # noqa: E402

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
PIE = [  # brand greens and blues first, then supporting hues
    "#10B981", "#2563EB", "#14B8A6", "#8B5CF6", "#F59E0B", "#06B6D4",
    "#84CC16", "#6366F1", "#F472B6", "#A3A3A3", "#34D399", "#60A5FA",
]  # fmt: skip
VOL_BANDS = [(0, 15, "#10B981", "Low"), (15, 25, "#F59E0B", "Moderate"), (25, 50, "#EF4444", "High")]
# 6 and 12 months: light and dark green
SHADES = ["#7DBFA3", "#0F7B57"]
BAR_ROWS = ["Bottom 10%", "Median", "Top 10%", "Mean"]


def short(name: str, n: int = 38) -> str:
    return name if len(name) <= n else name[: n - 1] + "\u2026"


def letters(n: int) -> list[str]:
    return list(string.ascii_uppercase[:n])


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _fan_x(fan) -> np.ndarray:
    return np.arange(fan.bands[50].shape[0]) / TRADING_DAYS_PER_MONTH


# -- allocation -----------------------------------------------------------------------------------
def donut_ui(weights: dict[str, float], title: str) -> go.Figure:
    fig = go.Figure(
        go.Pie(
            labels=list(weights),
            values=list(weights.values()),
            hole=0.45,
            marker={"colors": PIE},
            textinfo="percent",
            sort=False,
        )
    )
    fig.update_layout(
        title=title,
        height=440,
        margin={"t": 50, "b": 10, "l": 10, "r": 10},
        legend={"orientation": "h", "y": -0.05, "x": 0, "font": {"size": 11}},
    )
    return fig


def donut_png(weights: dict[str, float], title: str) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    vals = list(weights.values())
    wedges, _ = ax.pie(
        vals,
        colors=PIE[: len(vals)] * 3,
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.42, "edgecolor": "white"},
    )
    for w, v in zip(wedges, vals, strict=True):
        if v >= 0.04:
            ang = np.deg2rad((w.theta2 + w.theta1) / 2)
            ax.text(0.79 * np.cos(ang), 0.79 * np.sin(ang), f"{v:.0%}", ha="center", va="center", fontsize=7)
    ax.legend(
        wedges,
        [short(k, 46) for k in weights],
        loc="center left",
        bbox_to_anchor=(1.0, 0.5),
        fontsize=7,
        frameon=False,
    )
    ax.set_title(title, fontsize=10)
    ax.set_aspect("equal")
    return _png(fig)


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
                title={"text": f"{a.label}: annual volatility"},
                domain={"x": [i / n + 0.03, (i + 1) / n - 0.03], "y": [0, 1]},
                gauge={
                    "axis": {"range": [0, 50]},
                    "bar": {"color": COLORS[i]},
                    "steps": [{"range": [lo, hi], "color": _rgba(c, 0.35)} for lo, hi, c, _ in VOL_BANDS],
                },
            )
        )
    fig.update_layout(height=280, margin={"t": 60, "b": 10, "l": 30, "r": 30})
    return fig


def vol_gauge_png(report: Report) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 1.0 + 0.45 * len(report.portfolios)))
    for lo, hi, c, name in VOL_BANDS:
        ax.axvspan(lo, hi, color=c, alpha=0.35, lw=0)
        ax.text((lo + hi) / 2, len(report.portfolios) - 0.35, name, ha="center", fontsize=7, color=MUTED)
    for i, a in enumerate(report.portfolios):
        v = a.annual_volatility * 100
        ax.barh(i, v, height=0.35, color=COLORS[i])
        ax.text(v + 0.6, i, f"{v:.1f}%", va="center", fontsize=8)
    ax.set_yticks(range(len(report.portfolios)), [a.label for a in report.portfolios], fontsize=8)
    ax.set_xlim(0, 50)
    ax.set_ylim(-0.6, len(report.portfolios) - 0.1)
    ax.invert_yaxis()
    ax.set_xlabel("Annual volatility (%)", fontsize=8)
    ax.tick_params(axis="x", labelsize=7)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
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
    n = len(report.portfolios)
    fig, axes = plt.subplots(1, n, figsize=(7.0, 2.9), sharex=True, sharey=True, squeeze=False)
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


def _bar_series(report: Report, colors: list[str], shades: list[str]) -> list[tuple[str, list[float], str]]:
    if report.is_comparison:
        m = report.horizon_months
        return [
            (a.label, [a.horizons[m][r] * 100 for r in BAR_ROWS], colors[i])
            for i, a in enumerate(report.portfolios)
        ]
    a = report.current
    months = [m for m in TABLE_HORIZONS if m in a.horizons]
    return [
        (f"{m} months", [a.horizons[m][r] * 100 for r in BAR_ROWS], shades[i % 2])
        for i, m in enumerate(months)
    ]


def _bars_title(report: Report) -> str:
    if report.is_comparison:
        return f"Possible returns over {report.horizon_months} months, side by side"
    return "Possible returns by horizon"


def _bar_pattern(report: Report, k: int) -> dict | None:
    if not (report.is_comparison and k == 1):
        return None
    return {**PATTERN_B_UI, "fillmode": "overlay", "fgcolor": "rgba(255,255,255,0.6)", "solidity": 0.3}


def bars_ui(report: Report) -> go.Figure:
    fig = go.Figure(
        [
            go.Bar(
                name=n, x=BAR_ROWS, y=v, marker_color=c,
                marker_pattern=_bar_pattern(report, k),
            )
            for k, (n, v, c) in enumerate(_bar_series(report, COLORS, SHADES))
        ]
    )  # fmt: skip
    fig.update_layout(
        barmode="group",
        title=_bars_title(report),
        yaxis_title="Return (%)",
        height=380,
        margin={"t": 50},
    )
    return fig


def bars_png(report: Report) -> bytes:
    series = _bar_series(report, COLORS, SHADES)
    fig, ax = plt.subplots(figsize=(7.0, 2.8))
    width = 0.8 / len(series)
    x = np.arange(len(BAR_ROWS))
    for i, (n, v, c) in enumerate(series):
        hatch = "///" if report.is_comparison and i == 1 else None
        ax.bar(
            x + (i - (len(series) - 1) / 2) * width,
            v,
            width,
            color=c,
            label=n,
            hatch=hatch,
            edgecolor="white",
        )
    ax.axhline(0, color="#555", lw=0.8)
    ax.set_xticks(x, BAR_ROWS, fontsize=8)
    ax.set_ylabel("Return (%)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.legend(fontsize=7, frameon=False)
    ax.set_title(_bars_title(report), fontsize=10)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return _png(fig)


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"
