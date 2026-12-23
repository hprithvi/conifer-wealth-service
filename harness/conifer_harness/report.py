"""The portfolio analysis report as a PDF, built in memory with fpdf2 and matplotlib charts.

Sections, in order: components, volatility, other measures, possible future returns, the
comparison (two portfolios only), data notes and what the measures mean. In a comparison the
model's figure is highlighted wherever it does better. Colours and font are the app's (theme.py).

The PDF holds the client's nickname, never a real name or PAN, and nothing from the CAS beyond
the holdings' weights.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime

from fpdf import FPDF

from conifer_harness import charts, theme
from conifer_harness.analysis import PERCENTILE_ROWS, TABLE_HORIZONS, Report
from conifer_harness.classify import asset_type, split_by_type
from conifer_harness.measures import (
    OTHER,
    VOLATILITY,
    Row,
    at_a_glance,
    glossary,
    glossary_term,
    pct,
    return_measures,
    rows_for,
)
from conifer_harness.prices import Listing

TITLE = "Conifer Wealth \u2013 Portfolio Analysis Report"
DISCLAIMER = "This is analysis, not investment advice."


def _rgb(color: str, alpha: float = 1.0) -> tuple[int, int, int]:
    """A theme colour for fpdf, mixed with white to give the app's translucent tints."""
    parts = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return tuple(round(255 - (255 - c) * alpha) for c in parts)


FIELD = _rgb(theme.FIELD)
ON_FIELD = _rgb(theme.ON_FIELD)
ON_FIELD_SOFT = _rgb(theme.ON_FIELD_SOFT)
LINK = _rgb(theme.GREEN_DARK)
TEXT = _rgb(theme.TEXT)
MUTED = _rgb(theme.MUTED)
RULE = _rgb(theme.RULE)
# Portfolio A is green and B blue, tinted as in the app's report tables.
MARK = (_rgb(theme.GREEN), _rgb(theme.BLUE))
COL_FILL = (_rgb(theme.GREEN, 0.07), _rgb(theme.BLUE, 0.07))
BETTER_FILL_A = _rgb(theme.GREEN, 0.18)  # where Portfolio A does better (At a glance only)
BETTER_FILL = _rgb(theme.BLUE, 0.18)  # where the model (Portfolio B) does better, with bold text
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
    "\u2026": "...",
}


def latin1(text: str) -> str:
    """The report's font covers little beyond Latin-1; replace or drop anything else."""
    for a, b in REPLACEMENTS.items():
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("latin-1", "ignore").decode("latin-1")


_ISIN_PREFIX = re.compile(r"^(IN[A-Z0-9]{10}): ")


def readable_note(note: str, names: dict[str, str]) -> str:
    """'INE040A01034: prices before ...' -> 'HDFC Bank Limited: prices before ...'."""
    return _ISIN_PREFIX.sub(lambda m: f"{names.get(m.group(1), m.group(1))}: ", note)


_GAPS = re.compile(r"\b(\d+) gaps longer than (\d+) days")


def _plain(note: str) -> str:
    """Tidy engine wording: '1 gaps longer than 10 days' -> '1 gap in prices longer than 10 days'."""
    return _GAPS.sub(
        lambda m: (
            f"{m.group(1)} gap{'s' if m.group(1) != '1' else ''} in prices longer than {m.group(2)} days"
        ),
        note,
    )


def data_notes(report: Report, names: dict[str, str]) -> list[str]:
    """Short plain notes. In a comparison a note that applies to both portfolios is listed once."""
    found: dict[str, list[str]] = {}
    for a in report.portfolios:
        notes = [f"{names.get(e.isin, e.isin)} ({pct(e.weight)}) left out: {e.reason}" for e in a.excluded]
        notes += [_plain(readable_note(w, names)) for w in a.warnings]
        for n in dict.fromkeys(notes):
            found.setdefault(n, []).append(a.label)
    if not report.is_comparison:
        return list(found)
    every = len(report.portfolios)
    return [
        n if len(labels) == every else f"{n} ({' and '.join(labels)} only)" for n, labels in found.items()
    ]


@dataclass
class ReportContext:
    client: str
    titles: list[str]  # saved name of each portfolio, in report order
    names: dict[str, str]  # ISIN or price column -> holding name
    listings: dict[str, Listing]
    prepared_by: str
    risk_free_text: str


class _Pdf(FPDF):
    def footer(self) -> None:
        self.set_y(-14)
        self.set_draw_color(*RULE)
        self.line(self.l_margin, self.get_y() - 1.5, self.w - self.r_margin, self.get_y() - 1.5)
        self.set_font(theme.FONT, "", 8)
        self.set_text_color(*MUTED)
        self.cell(self.epw / 2, 5, latin1(DISCLAIMER))
        self.cell(self.epw / 2, 5, f"Page {self.page_no()}/{{nb}}", align="R")
        self.set_text_color(*TEXT)


def _fit(pdf: FPDF, text: str, width: float) -> str:
    text = latin1(text)
    while pdf.get_string_width(text) > width - 2 and len(text) > 4:
        text = text[:-4] + "..."
    return text


def _table(
    pdf: FPDF,
    header: list[str],
    rows: list[list[str]],
    widths: list[float],
    fills: list[list[bool]] | None = None,
    portfolio: list[int | None] | None = None,
    link_metrics: bool = False,
) -> None:
    """portfolio[c] is 0 for a Portfolio A column, 1 for B: those carry the portfolio's marker, a
    coloured top line and a tint. With link_metrics, first-column metric names link to their
    glossary entry."""
    portfolio = portfolio or [None] * len(header)
    links: dict[str, int] = getattr(pdf, "glossary_links", {})
    if pdf.get_y() + 7 + 6 * min(len(rows), 4) > pdf.h - 22:  # keep the header with its first rows
        pdf.add_page()
    pdf.set_font(theme.FONT, "B", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.set_draw_color(*RULE)
    for h, w, p in zip(header, widths, portfolio, strict=True):
        x, y = pdf.get_x(), pdf.get_y()
        if p is None:
            pdf.cell(w, 7, _fit(pdf, h, w), border="B")
            continue
        pdf.set_fill_color(*COL_FILL[p])
        pdf.cell(w, 7, "", border="B", fill=True)
        pdf.set_fill_color(*MARK[p])
        pdf.rect(x, y, w, 0.5, style="F")
        if p == 0:  # a circle for A and a square for B, as on screen
            pdf.ellipse(x + 1.2, y + 2.6, 2, 2, style="F")
        else:
            pdf.rect(x + 1.2, y + 2.6, 2, 2, style="F")
        pdf.set_xy(x + 3.4, y)
        pdf.cell(w - 3.4, 7, _fit(pdf, h, w - 3.4))
    pdf.set_text_color(*TEXT)
    pdf.ln(7)
    for r, row in enumerate(rows):
        if pdf.get_y() > pdf.h - 28:
            pdf.add_page()
        for c, (value, w) in enumerate(zip(row, widths, strict=True)):
            hit = bool(fills and fills[r][c])
            p = portfolio[c]
            pdf.set_font(theme.FONT, "B" if hit else "", 8.5)
            if hit:
                pdf.set_fill_color(*(BETTER_FILL_A if p == 0 else BETTER_FILL))
            elif p is not None:
                pdf.set_fill_color(*COL_FILL[p])
            term = glossary_term(value) if link_metrics and c == 0 else None
            link = links.get(term, "") if term else ""
            if link:
                pdf.set_text_color(*LINK)
            pdf.cell(w, 6, _fit(pdf, value, w), border="B", fill=hit or p is not None, link=link)
            pdf.set_text_color(*TEXT)
        pdf.ln()
    pdf.set_font(theme.FONT, "", 9)


def _heading(pdf: FPDF, text: str, size: float = 15) -> None:
    if pdf.get_y() > pdf.h - 60:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_font(theme.FONT, "B", size)
    pdf.set_char_spacing(-0.02 * size)  # tight headings, as in the app
    pdf.cell(0, 8, latin1(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_char_spacing(0)
    pdf.ln(0.8)
    pdf.set_font(theme.FONT, "", 9)


def _para(pdf: FPDF, text: str, size: float = 9) -> None:
    pdf.set_font(theme.FONT, "", size)
    pdf.multi_cell(0, 4.6, latin1(text), align="L", new_x="LMARGIN", new_y="NEXT")


def _image(pdf: FPDF, png: bytes, width: float) -> None:
    # Height from the PNG header so a page break can come before an image rather than through it.
    w_px = int.from_bytes(png[16:20], "big")
    h_px = int.from_bytes(png[20:24], "big")
    height = width * h_px / w_px
    if pdf.get_y() + height > pdf.h - 20:
        pdf.add_page()
    x = (pdf.w - width) / 2
    pdf.image(io.BytesIO(png), x=x, w=width)
    pdf.ln(2)


def _measure_table(pdf: FPDF, report: Report, rows: list[Row]) -> None:
    if report.is_comparison:
        header = ["Measure"] + [a.label for a in report.portfolios]
        fills = [[False, False, r.winner == 1] for r in rows]
        _table(pdf, header, [[r.label, *r.values] for r in rows], [90, 45, 45], fills, [None, 0, 1], True)
    else:
        _table(
            pdf, ["Measure", "Value"], [[r.label, r.values[0]] for r in rows], [110, 70], link_metrics=True
        )


def _components(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    _heading(pdf, "1. Components")
    for a, title in zip(report.portfolios, ctx.titles, strict=True):
        if report.is_comparison:
            _heading(pdf, f"{a.label}: {title}", 11)
        left_out = {e.isin: e.reason for e in a.excluded}
        rows = [
            [
                ctx.names.get(i, i),
                asset_type(ctx.listings.get(i), ctx.names.get(i, "")),
                pct(w),
                "left out" if i in left_out else "analysed",
            ]
            for i, w in sorted(a.saved.items(), key=lambda t: -t[1])
        ]
        _table(pdf, ["Holding", "Type", "Weight", "Status"], rows, [100, 34, 22, 24])
        by_type = split_by_type(a.saved, ctx.listings)
        pdf.ln(2)
        _table(pdf, ["Asset type", "Share"], [[k, pct(v)] for k, v in by_type.items()], [60, 30])
        alloc = {ctx.names.get(i, i): w for i, w in sorted(a.saved.items(), key=lambda t: -t[1])}
        if len(alloc) > 10:
            top = dict(list(alloc.items())[:9])
            top["Other holdings"] = sum(list(alloc.values())[9:])
            alloc = top
        pdf.ln(3)
        _image(pdf, charts.donut_png(alloc, f"{a.label} allocation"), 165)


def _volatility(pdf: FPDF, report: Report) -> None:
    _heading(pdf, "2. Volatility")
    _measure_table(pdf, report, rows_for(report, VOLATILITY))
    pdf.ln(2)
    _image(pdf, charts.vol_gauge_png(report), 150)


def _other(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    _heading(pdf, "3. Other risk and return measures")
    _measure_table(pdf, report, rows_for(report, OTHER))
    for a in report.portfolios:
        title = (
            f"{a.label}: how the holdings move together"
            if report.is_comparison
            else ("How the holdings move together")
        )
        if a.correlation is None:
            if len(a.weights) > 1:
                pdf.ln(1)
                _para(pdf, f"{title}: not shown for portfolios with more than 6 analysed holdings.", 8)
            continue
        _heading(pdf, title, 11)
        _image(pdf, charts.correlation_png(a.correlation, ctx.names, ""), 115)
        for line in charts.correlation_key(a.correlation, ctx.names):
            _para(pdf, line, 8)


def _future(pdf: FPDF, report: Report) -> None:
    _heading(pdf, "4. Possible future returns")
    _para(
        pdf,
        f"From {report.portfolios[0].simulation['simulations']:,} simulations built from real price "
        f"history ({report.history_start} to {report.history_end}). Total returns, not yearly rates.",
        8.5,
    )
    pdf.ln(1)
    months = list(TABLE_HORIZONS)
    if report.is_comparison:
        header = ["Outcome"] + [f"{a.label} {m} m" for m in months for a in report.portfolios]
        rows, fills = [], []
        for label, _ in PERCENTILE_ROWS:
            vals, hits = [label], [False]
            for m in months:
                rs = rows_for(report, [x for x in return_measures(m) if x.label.startswith(label + " (")])
                vals += rs[0].values
                hits += [False, rs[0].winner == 1]
            rows.append(vals)
            fills.append(hits)
        portfolio = [None] + [i for _ in months for i in range(len(report.portfolios))]
        _table(pdf, header, rows, [36] + [24] * (2 * len(months)), fills, portfolio, True)
    else:
        a = report.current
        rows = [[label] + [pct(a.horizons[m][label], True) for m in months] for label, _ in PERCENTILE_ROWS]
        header = ["Outcome"] + [f"{m} months" for m in months]
        _table(pdf, header, rows, [60] + [40] * len(months), link_metrics=True)
    pdf.ln(2)
    _para(pdf, f"At a glance ({report.horizon_months} months):", 8.5)
    glance = at_a_glance(report)
    labels = [a.label for a in report.portfolios]
    _table(
        pdf,
        ["", *labels],
        [[label, *shown] for label, shown, _ in glance],
        [60] + [40] * len(labels),
        [[False, *[best == i for i in range(len(labels))]] for _, _, best in glance],
        [None, *(range(len(labels)) if report.is_comparison else [None])],
        True,
    )
    pdf.ln(2)
    if report.is_comparison:
        _para(
            pdf,
            f"Possible returns over {report.horizon_months} months, side by side (same scale in each row):",
            8.5,
        )
    _image(pdf, charts.fan_png(report), 175)
    _image(pdf, charts.histogram_png(report), 175)
    _image(pdf, charts.bars_png(report), 175)


def _comparison(pdf: FPDF, report: Report) -> None:
    _heading(pdf, "5. Comparison")
    _para(pdf, report.sentence or "")
    if report.better_on:
        _para(pdf, "Where the model does better: " + ", ".join(report.better_on) + ".")
    if report.worse_on:
        _para(pdf, "Where the current portfolio does better: " + ", ".join(report.worse_on) + ".")
    _para(pdf, "Highlighted figures in this report are where the model portfolio does better.", 8)


def _notes(pdf: FPDF, report: Report, ctx: ReportContext, number: int) -> None:
    notes = data_notes(report, ctx.names)
    if not notes:
        return
    _heading(pdf, f"{number}. Data notes")
    for n in notes:
        _para(pdf, "- " + n, 8)


def _glossary(pdf: FPDF, report: Report, ctx: ReportContext, number: int) -> None:
    _heading(pdf, f"{number}. What these measures mean")
    for term, text in glossary(report, ctx.risk_free_text):
        if pdf.get_y() > pdf.h - 32:  # keep a term with its explanation
            pdf.add_page()
        link = getattr(pdf, "glossary_links", {}).get(term)
        if link is not None:
            pdf.set_link(link, y=pdf.get_y(), page=pdf.page_no())
        pdf.set_font(theme.FONT, "B", 8.5)
        pdf.multi_cell(0, 4.4, latin1(term), new_x="LMARGIN", new_y="NEXT")
        _para(pdf, text, 8.5)
        pdf.ln(0.8)


def _masthead(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """The title and who the report is for, on an evergreen band across the top of page 1."""
    who = [f"Client: {ctx.client}"]
    for a, title in zip(report.portfolios, ctx.titles, strict=True):
        who.append(f"{a.label}: {title}" if report.is_comparison else f"Portfolio: {title}")
    generated = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    made = [
        f"Prepared by {ctx.prepared_by}    Generated {generated}",
        f"Prices as of {report.prices_as_of}    History used {report.history_start} to "
        f"{report.history_end}    Engine {report.engine_version}",
    ]
    height = 34 + 5.5 * len(who) + 4.5 * len(made)
    pdf.set_fill_color(*FIELD)
    pdf.rect(0, 0, pdf.w, height, style="F")
    pdf.set_y(11)
    pdf.set_text_color(*ON_FIELD)
    pdf.set_font(theme.FONT, "B", 21)
    pdf.set_char_spacing(-0.6)
    pdf.cell(0, 11, latin1(TITLE), new_x="LMARGIN", new_y="NEXT")
    pdf.set_char_spacing(0)
    pdf.ln(2)
    pdf.set_font(theme.FONT, "", 10.5)
    for line in who:
        pdf.cell(0, 5.5, _fit(pdf, line, pdf.epw), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font(theme.FONT, "", 8.5)
    pdf.set_text_color(*ON_FIELD_SOFT)
    for line in made:
        pdf.cell(0, 4.5, _fit(pdf, line, pdf.epw), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*TEXT)
    pdf.set_y(height + 2)


def build_pdf(report: Report, ctx: ReportContext, compress: bool = True) -> bytes:
    pdf = _Pdf(format="A4")
    pdf.set_compression(compress)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title(latin1(TITLE))
    for style, file in theme.FONT_FILES.items():
        pdf.add_font(theme.FONT, style, file)
    pdf.set_text_color(*TEXT)
    pdf.add_page()

    _masthead(pdf, report, ctx)

    # Metric names in the tables link to their entry in "What these measures mean".
    pdf.glossary_links = {term: pdf.add_link() for term, _ in glossary(report, ctx.risk_free_text)}
    _components(pdf, report, ctx)
    _volatility(pdf, report)
    _other(pdf, report, ctx)
    _future(pdf, report)
    n = 5
    if report.is_comparison:
        _comparison(pdf, report)
        n = 6
    _notes(pdf, report, ctx, n)
    _glossary(pdf, report, ctx, n + 1 if any(a.excluded or a.warnings for a in report.portfolios) else n)
    return bytes(pdf.output())
