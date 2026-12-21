"""PDF of a model-versus-current comparison, built in memory with fpdf2.

The PDF holds the client's nickname, never a real name or PAN, and nothing from the CAS beyond
the holdings' weights.
"""

from __future__ import annotations

import unicodedata
from datetime import UTC, datetime

from fpdf import FPDF

from conifer_harness.analysis import ComparisonResult, PortfolioAnalysis

DISCLAIMER = "This is analysis, not investment advice."
REPLACEMENTS = {
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u00b7": "-",
    "\u20b9": "Rs ",
    "\u2265": ">=",
    "\u2264": "<=",
    "\u00d7": "x",
}


def latin1(text: str) -> str:
    """The built-in PDF fonts only cover Latin-1; replace or drop anything else."""
    for a, b in REPLACEMENTS.items():
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("latin-1", "ignore").decode("latin-1")


def pct(x: float, signed: bool = False) -> str:
    return f"{x:+.1%}" if signed else f"{x:.1%}"


class _Pdf(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(90)
        self.cell(0, 5, latin1(f"{DISCLAIMER}  Page {self.page_no()}/{{nb}}"), align="C")


def _table(pdf: FPDF, header: list[str], rows: list[list[str]], widths: list[float]) -> None:
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(232, 240, 234)
    for h, w in zip(header, widths, strict=True):
        pdf.cell(w, 7, latin1(h), border=1, fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for row in rows:
        if pdf.get_y() > pdf.h - 30:
            pdf.add_page()
        for value, w in zip(row, widths, strict=True):
            text = latin1(value)
            while pdf.get_string_width(text) > w - 2 and len(text) > 4:
                text = text[:-4] + "..."
            pdf.cell(w, 6, text, border=1)
        pdf.ln()


def _heading(pdf: FPDF, text: str) -> None:
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, latin1(text), new_x="LMARGIN", new_y="NEXT")


def _holdings_rows(a: PortfolioAnalysis, names: dict[str, str], saved: dict[str, float]) -> list[list[str]]:
    rows = [[names.get(i, i), i, pct(w), "analysed"] for i, w in sorted(saved.items(), key=lambda t: -t[1])]
    left_out = {e.isin for e in a.excluded}
    for r in rows:
        if r[1] in left_out:
            r[3] = "left out"
    return rows


def build_pdf(
    result: ComparisonResult,
    *,
    client: str,
    current_label: str,
    model_label: str,
    current_saved: dict[str, float],
    model_saved: dict[str, float],
    names: dict[str, str],
    prepared_by: str = "",
    compress: bool = True,
) -> bytes:
    pdf = _Pdf(format="A4")
    pdf.set_compression(compress)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()
    pdf.set_title("Conifer portfolio comparison")

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Conifer portfolio comparison", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    for line in (
        f"Client: {client}",
        f"Current portfolio: {current_label}    Model portfolio: {model_label}",
        f"Prepared by: {prepared_by}    Generated: {generated}" if prepared_by else f"Generated: {generated}",
        f"Prices as of: {result.prices_as_of}    "
        f"History used: {result.history_start} to {result.history_end}",
        f"Horizon: {result.horizon_months} months    "
        f"Simulations: {result.current.simulation['simulations']:,}    "
        f"Seed: {result.seed}    Engine: {result.engine_version}",
    ):
        pdf.cell(0, 5, latin1(line), new_x="LMARGIN", new_y="NEXT")

    _heading(pdf, "Verdict")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 5, latin1(result.sentence), new_x="LMARGIN", new_y="NEXT")

    _heading(pdf, "Side by side")
    c, m = result.current, result.model
    h = result.horizon_months
    rows = [
        [
            "Spread (0-100, higher is better)",
            f"{c.diversification['spread']:.0f}",
            f"{m.diversification['spread']:.0f}",
        ],
        [
            "Independence (0-100)",
            f"{c.diversification['independence']:.0f}",
            f"{m.diversification['independence']:.0f}",
        ],
        ["Offset (0-100)", f"{c.diversification['offset']:.0f}", f"{m.diversification['offset']:.0f}"],
        [
            f"Bad case, 10th percentile ({h} months)",
            pct(c.simulation["p10"], True),
            pct(m.simulation["p10"], True),
        ],
        [
            f"Middle, 50th percentile ({h} months)",
            pct(c.simulation["p50"], True),
            pct(m.simulation["p50"], True),
        ],
        [
            f"Good case, 90th percentile ({h} months)",
            pct(c.simulation["p90"], True),
            pct(m.simulation["p90"], True),
        ],
        ["Annual volatility", pct(c.annual_volatility), pct(m.annual_volatility)],
        ["Largest past fall (max drawdown)", pct(c.max_drawdown), pct(m.max_drawdown)],
        ["Historical Sharpe ratio", f"{c.historical_sharpe:.2f}", f"{m.historical_sharpe:.2f}"],
        ["Projected Sharpe ratio (from history)", f"{c.projected_sharpe:.2f}", f"{m.projected_sharpe:.2f}"],
        ["Share of portfolio analysed", pct(c.coverage), pct(m.coverage)],
    ]
    _table(pdf, ["Measure", "Current", "Model"], rows, [100, 40, 40])

    for title, a, saved in (
        ("Current portfolio holdings", c, current_saved),
        ("Model portfolio holdings", m, model_saved),
    ):
        _heading(pdf, title)
        _table(
            pdf, ["Holding", "ISIN", "Weight", "Status"], _holdings_rows(a, names, saved), [96, 32, 22, 30]
        )

    notes = [f"{e.isin}: left out, {e.reason}" for e in c.excluded + m.excluded] + c.warnings + m.warnings
    if notes:
        _heading(pdf, "Data notes")
        pdf.set_font("Helvetica", "", 8)
        for n in dict.fromkeys(notes):
            pdf.multi_cell(0, 4, latin1("- " + n), new_x="LMARGIN", new_y="NEXT")

    _heading(pdf, "How to read this")
    pdf.set_font("Helvetica", "", 8)
    for n in (
        "Returns are simulated by resampling blocks of 20 real consecutive trading days from the history "
        "above (block bootstrap). The 10th, 50th and 90th percentiles are total returns over the horizon. "
        "Past data does not guarantee future results.",
        "Both portfolios use the same days of history and the same seed; re-running with this seed and "
        "these prices gives the same numbers.",
        "Diversification scores use the weights of the funds and stocks held, not the stocks inside funds.",
    ):
        pdf.multi_cell(0, 4, latin1(n), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
