"""The portfolio analysis report as a PDF, built in memory with fpdf2 and matplotlib charts.

Page 1 stands on its own: what stands out, the key figures and the range of outcomes, opening with
how volatile the portfolio is, or with the verdict when two are compared. A single portfolio then
has the pairs that move together and what held returns back. Then what drives the risk, the possible
outcomes and the holdings, and an appendix with every measure, the data notes and what the measures
mean. In a comparison's tables the model's figure is highlighted wherever it does better. Colours
and font are the app's (theme.py).

The PDF names no one but the login it was prepared for, and holds nothing from the CAS beyond the
holdings' weights.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from conifer.engine.compare import Verdict
from fpdf import FPDF

from conifer_harness import charts, issues, theme
from conifer_harness.analysis import MAX_CORRELATION_ASSETS, PERCENTILE_ROWS, TABLE_HORIZONS, Report
from conifer_harness.classify import asset_type, split_by_type
from conifer_harness.findings import Finding, cut_middle, findings, short_names
from conifer_harness.measures import (
    OTHER,
    RISK_SHARE,
    VOLATILITY,
    Row,
    at_a_glance,
    glossary,
    glossary_term,
    key_figures,
    pct,
    return_measures,
    risk_measures,
    rows_for,
    vol_band,
)
from conifer_harness.prices import Listing

TITLE = "Conifer Wealth \u2013 Portfolio Analysis Report"
DISCLAIMER = "This is data and analysis, not investment advice."
HOW_TO_READ_RISK = (
    "Share of risk is how much of the portfolio's ups and downs come from a holding. When it is well above "
    "the holding's weight, that holding adds more than its part of the risk."
)
SCORES_TEXT = "Spread, independence and offset run from 0 to 100. Higher means better diversified."
SAVED_WEIGHTS = "Weights are as saved. Shares of risk cover only the holdings that could be analysed."
BAND = 18.0  # height of the evergreen band on page 1, in mm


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
PANEL = _rgb(theme.PANEL)
# Portfolio A is green and B blue, tinted as in the app's report tables.
MARK = (_rgb(theme.GREEN), _rgb(theme.BLUE))
COL_FILL = (_rgb(theme.GREEN, 0.07), _rgb(theme.BLUE, 0.07))
BETTER_FILL_A = _rgb(theme.GREEN, 0.18)  # where Portfolio A does better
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


_GAPS = re.compile(r"\b(\d+) gaps longer than (\d+) days(?:: ([0-9-]+ to [0-9-]+(?:, [0-9-]+ to [0-9-]+)*))?")


def _day(d: date, year: bool) -> str:
    return f"{d.day} {d:%b}" + (f" {d.year}" if year else "")


def _span(text: str) -> str:
    """'2026-03-03 to 2026-03-20' -> 'from 3 Mar to 20 Mar 2026'."""
    a, b = (date.fromisoformat(x) for x in text.split(" to "))
    return f"from {_day(a, a.year != b.year)} to {_day(b, True)}"


def _plain_gaps(m: re.Match) -> str:
    n, days, spans = int(m.group(1)), m.group(2), m.group(3)
    if not spans:  # older wording without dates
        return f"{n} gap{'s' if n != 1 else ''} in prices longer than {days} days"
    shown = spans.split(", ")
    parts = [_span(s) for s in shown]
    text = "no prices " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])
    more = n - len(shown)
    if more:
        text += f", and {more} more gap{'s' if more != 1 else ''}"
    return text + "; the move across each gap was left out of the simulation and the measures"


def _plain(note: str) -> str:
    """Tidy engine wording: '1 gaps longer than 10 days: 2026-03-03 to 2026-03-20' ->
    'no prices from 3 Mar to 20 Mar 2026; the move across each gap was left out of ...'."""
    return _GAPS.sub(_plain_gaps, note)


def data_notes(report: Report, names: dict[str, str]) -> list[str]:
    """Short plain notes. In a comparison a note that applies to both portfolios is listed once."""
    found: dict[str, list[str]] = {}
    for a in report.portfolios:
        notes = [f"{names.get(e.isin, e.isin)} ({pct(e.weight)}) left out: {e.reason}" for e in a.excluded]
        notes += [_plain(readable_note(w, names)) for w in a.warnings]
        for n in dict.fromkeys(notes):
            found.setdefault(n, []).append(a.label)
    if report.gap_days_left_out:
        n = report.gap_days_left_out
        found.setdefault(
            f"{n} day{'s' if n != 1 else ''} of history left out because a holding's prices had a gap "
            "(see Price gaps)",
            [a.label for a in report.portfolios],
        )
    if not report.is_comparison:
        return list(found)
    every = len(report.portfolios)
    return [
        n if len(labels) == every else f"{n} ({' and '.join(labels)} only)" for n, labels in found.items()
    ]


@dataclass
class ReportContext:
    titles: list[str]  # saved name of each portfolio, in report order
    names: dict[str, str]  # ISIN or price column -> holding name
    listings: dict[str, Listing]
    prepared_for: str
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


def _fit(pdf: FPDF, text: str, width: float, middle: bool = False) -> str:
    """Shortened to the width, at the end or in the middle."""
    text = latin1(text)
    if middle:
        whole = text
        while pdf.get_string_width(text) > width - 2 and len(text) > 12:
            text = cut_middle(whole, len(text) - 1)
        return text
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
    text_columns: tuple[int, ...] = (0,),
    marks: bool = True,
) -> None:
    """Drawn from the current x. Every column is right-aligned but the text_columns. portfolio[c] is 0
    for a Portfolio A column, 1 for B: those carry the portfolio's marker, a coloured top line and a
    tint, or without marks only the line and tint. With link_metrics, first-column metric names link
    to their glossary entry."""
    portfolio = portfolio or [None] * len(header)
    links: dict[str, int] = getattr(pdf, "glossary_links", {})
    left = pdf.get_x()
    if pdf.get_y() + 7 + 6 * min(len(rows), 4) > pdf.h - 22:  # keep the header with its first rows
        pdf.add_page()
        pdf.set_x(left)
    _table_header(pdf, header, widths, portfolio, text_columns, marks)
    for r, row in enumerate(rows):
        if pdf.get_y() > pdf.h - 28:
            pdf.add_page()
            pdf.set_x(left)
            _table_header(pdf, header, widths, portfolio, text_columns, marks)
        pdf.set_x(left)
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
            pdf.cell(
                w, 6, _fit(pdf, value, w, middle=c == 0), border="B", fill=hit or p is not None,
                link=link,
                align="L" if c in text_columns else "R",
            )  # fmt: skip
            pdf.set_text_color(*TEXT)
        pdf.ln()
    pdf.set_font(theme.FONT, "", 9)


def _table_header(
    pdf: FPDF,
    header: list[str],
    widths: list[float],
    portfolio: list[int | None],
    text_columns: tuple[int, ...],
    marks: bool,
) -> None:
    """A header with a line break in it gets two lines."""
    left = pdf.get_x()
    lines = max(h.count("\n") for h in header) + 1
    height = 3 + 4 * lines
    pdf.set_font(theme.FONT, "B", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.set_draw_color(*RULE)
    for c, (h, w, p) in enumerate(zip(header, widths, portfolio, strict=True)):
        x, y = pdf.get_x(), pdf.get_y()
        align = "L" if c in text_columns else "R"
        if p is None:
            pdf.cell(w, height, "", border="B")
            parts = h.split("\n")
            for n, part in enumerate(parts, lines - len(parts)):  # ends on the last line, by its figures
                pdf.set_xy(x, y + 4 * n)
                pdf.cell(w, 7, _fit(pdf, part, w), align=align)
            pdf.set_xy(x + w, y)
            continue
        pdf.set_fill_color(*COL_FILL[p])
        pdf.cell(w, height, "", border="B", fill=True)
        pdf.set_fill_color(*MARK[p])
        pdf.rect(x, y, w, 0.5, style="F")
        indent = 3.4 if marks else 0.0
        if marks:
            _mark(pdf, p, x + 1.2, y + 2.6)
        for n, part in enumerate(h.split("\n")):
            pdf.set_xy(x + indent, y + 4 * n)
            pdf.cell(w - indent, 7, _fit(pdf, part, w - indent), align=align)
        pdf.set_xy(x + w, y)
    pdf.set_text_color(*TEXT)
    pdf.ln(height)
    pdf.set_x(left)


def _mark(pdf: FPDF, p: int, x: float, y: float) -> None:
    """A circle for A and a square for B, as on screen."""
    pdf.set_fill_color(*MARK[p])
    if p == 0:
        pdf.ellipse(x, y, 2, 2, style="F")
    else:
        pdf.rect(x, y, 2, 2, style="F")


def _heading(pdf: FPDF, text: str, size: float = 15, room: float = 60) -> None:
    """On a new page if there isn't room below for what it introduces."""
    if pdf.get_y() > pdf.h - room:
        pdf.add_page()
    pdf.ln(3)
    pdf.set_font(theme.FONT, "B", size)
    pdf.set_char_spacing(-0.02 * size)  # tight headings, as in the app
    pdf.cell(0, 8, latin1(text), new_x="LMARGIN", new_y="NEXT")
    pdf.set_char_spacing(0)
    pdf.ln(0.8)
    pdf.set_font(theme.FONT, "", 9)


def _para(pdf: FPDF, text: str, size: float = 9, width: float = 0) -> None:
    pdf.set_font(theme.FONT, "", size)
    x = pdf.get_x()
    pdf.multi_cell(width, 0.51 * size, latin1(text), align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(x)


def _shape(png: bytes) -> float:
    """Height over width, from the PNG header."""
    return int.from_bytes(png[20:24], "big") / int.from_bytes(png[16:20], "big")


def _image(pdf: FPDF, png: bytes, width: float, x: float | None = None) -> None:
    """Centred unless x is given. A page break can come before an image but never through it; one that
    nearly fits is made a little smaller instead."""
    room = pdf.h - 20.5 - pdf.get_y()
    if 0.8 * width * _shape(png) <= room:
        width = min(width, room / _shape(png))
    height = width * _shape(png)
    if pdf.get_y() + height > pdf.h - 20:
        pdf.add_page()
    pdf.image(io.BytesIO(png), x=(pdf.w - width) / 2 if x is None else x, w=width, h=height)
    pdf.ln(2)


# -- page 1 ---------------------------------------------------------------------------------------
def _masthead(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """A slim evergreen band that says who the report is for, then the portfolio's name."""
    pdf.set_fill_color(*FIELD)
    pdf.rect(0, 0, pdf.w, BAND, style="F")
    pdf.set_text_color(*ON_FIELD)
    pdf.set_font(theme.FONT, "B", 14)
    pdf.set_char_spacing(-0.3)
    pdf.set_xy(pdf.l_margin, 0)
    pdf.cell(118, BAND, latin1(TITLE))
    pdf.set_char_spacing(0)
    pdf.set_font(theme.FONT, "", 8.5)
    pdf.set_text_color(*ON_FIELD_SOFT)
    pdf.cell(0, BAND, _fit(pdf, f"Prepared for {ctx.prepared_for}", pdf.epw - 118), align="R")
    pdf.set_text_color(*TEXT)
    pdf.set_xy(pdf.l_margin, BAND + 4)
    pdf.set_font(theme.FONT, "B", 11)
    pdf.cell(110, 6, "Two portfolios compared" if report.is_comparison else "Your portfolio")
    pdf.set_font(theme.FONT, "", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 6, f"Prices as of {report.prices_as_of}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(*TEXT)
    for i, (a, title) in enumerate(zip(report.portfolios, ctx.titles, strict=True)):
        line = f"{a.label}: {title}" if report.is_comparison else f"Portfolio: {title}"
        if report.is_comparison:
            _mark(pdf, i, pdf.l_margin + 1, pdf.get_y() + 1.5)
            pdf.set_x(pdf.l_margin + 4)
        pdf.cell(0, 5, _fit(pdf, line, pdf.epw - 4), new_x="LMARGIN", new_y="NEXT")


def _summary(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """Findings, key figures and the range of outcomes: everything on page 1."""
    _heading(pdf, "1. Summary")
    if report.is_comparison:
        headline, lines, note = verdict(report)
        better = [(i, f"{report.portfolios[i].label} does better on {text}") for i, text in lines]
        _banner(pdf, headline, better, note)
    else:
        headline, text, note = single_headline(report)
        _banner(pdf, headline, [(None, text)], note)
    _findings(pdf, report, findings(report, ctx.names))
    _figures(pdf, report)
    _para(
        pdf,
        f"Returns and the chance of a loss are simulated over {report.horizon_months} months. Volatility "
        f"and the largest past fall are from {report.history_start} to {report.history_end}."
        + (" The better figure in each box is in bold." if report.is_comparison else ""),
        7.5,
    )
    pdf.ln(2)
    png = charts.fan_png(report)
    room = pdf.h - 21 - pdf.get_y()  # shrinks to what is left, so the summary stays on one page
    _image(pdf, png, min(172, room / _shape(png)))


def verdict(report: Report) -> tuple[str, list[tuple[int, str]], str]:
    """The verdict as a headline, what each portfolio does better on (by index), and a note."""
    level = "about as risky as" if report.verdict == Verdict.SIMILAR else f"{report.verdict} than"
    headline = f"The model portfolio is {level} the current one"
    # the engine's names carry a detail the key figures already give
    current, model = (
        ", ".join(x.replace(" (10th percentile)", "") for x in better)
        for better in (report.worse_on, report.better_on)
    )
    lines = [(i, text) for i, text in enumerate((current, model)) if text]
    note = f"Based on past data. {DISCLAIMER}"
    if not lines:
        note = f"No measure differs by much. {note}"
    return headline, lines, note


def single_headline(report: Report) -> tuple[str, str, str]:
    """For one portfolio: how volatile it is, the range of outcomes in a sentence, and a note."""
    volatility = report.current.annual_volatility
    band, covers = vol_band(volatility)
    glance = {label: shown[0] for label, shown, _ in at_a_glance(report)}
    months = "1 month" if report.horizon_months == 1 else f"{report.horizon_months} months"
    return (
        f"Volatility is {band.lower()}: {pct(volatility)} a year",
        f"Over {months} the median outcome is {glance['Median return']}, and the bad case is "
        f"{glance['Bad case (bottom 10%)']}.",
        f"{band} means {covers} a year. Based on past data. {DISCLAIMER}",
    )


def _banner(pdf: FPDF, headline: str, lines: list[tuple[int | None, str]], note: str) -> None:
    """lines: (the portfolio it is about, if one of two, and the text)."""
    top, height = pdf.get_y(), 15.5 + 5 * len(lines)
    pdf.set_fill_color(*PANEL)
    pdf.rect(pdf.l_margin, top, pdf.epw, height, style="F")
    pdf.set_xy(pdf.l_margin + 2, top + 2)
    pdf.set_font(theme.FONT, "B", 13)
    pdf.cell(0, 6, latin1(headline))
    pdf.set_xy(pdf.l_margin + 2, top + 9)
    for i, text in lines:
        if i is not None:
            _mark(pdf, i, pdf.l_margin + 3, pdf.get_y() + 1.5)
        pdf.set_x(pdf.l_margin + (2 if i is None else 6))
        pdf.set_font(theme.FONT, "", 9)
        pdf.cell(0, 5, _fit(pdf, text, pdf.epw - 8), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin + 2)
    pdf.set_font(theme.FONT, "", 7.5)
    pdf.set_text_color(*MUTED)
    pdf.cell(0, 4.5, latin1(note))
    pdf.set_text_color(*TEXT)
    pdf.set_xy(pdf.l_margin, top + height + 3)


def _findings(pdf: FPDF, report: Report, found: list[Finding]) -> None:
    """Two to a row, each under a rule: a title, a line for each portfolio with its figure on the
    right, and how to read it."""
    gap = 8.0
    width = (pdf.epw - gap) / 2
    for n in range(0, len(found), 2):
        top = bottom = pdf.get_y()
        for k, f in enumerate(found[n : n + 2]):
            _finding(pdf, report, f, pdf.l_margin + k * (width + gap), top, width)
            bottom = max(bottom, pdf.get_y())
        pdf.set_xy(pdf.l_margin, bottom + 3)


def _finding(pdf: FPDF, report: Report, f: Finding, x: float, y: float, width: float) -> None:
    pdf.set_draw_color(*RULE)
    pdf.line(x, y, x + width, y)
    pdf.set_xy(x, y + 1.5)
    pdf.set_font(theme.FONT, "B", 10)
    pdf.cell(width, 5.5, _fit(pdf, f.title, width))
    pdf.set_xy(x, y + 7.5)
    for line in f.lines:
        at = pdf.get_y()
        pdf.set_font(theme.FONT, "B", 9)
        figure = pdf.get_string_width(latin1(line.figure)) + 3
        pdf.set_xy(x + width - figure, at)
        pdf.cell(figure, 4.6, latin1(line.figure), align="R")
        indent, text = 0.0, line.text
        if line.portfolio is not None:
            _mark(pdf, line.portfolio, x + 1, at + 1.3)
            indent, text = 3.5, f"{report.portfolios[line.portfolio].label}: {text}"
        pdf.set_xy(x + indent, at)
        pdf.set_font(theme.FONT, "", 9)
        pdf.multi_cell(width - indent - figure, 4.6, latin1(text), align="L")
        pdf.set_xy(x, max(pdf.get_y(), at + 4.6) + 0.6)
    pdf.set_font(theme.FONT, "", 7.5)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(width, 3.8, latin1(f.note), align="L", new_x="LEFT", new_y="NEXT")
    pdf.set_text_color(*TEXT)


def _figures(pdf: FPDF, report: Report) -> None:
    """The key figures in one row of boxes, with a line for each portfolio."""
    items = key_figures(report)
    gap = 2.0
    width = (pdf.epw - gap * (len(items) - 1)) / len(items)
    top, line = pdf.get_y(), 6.5
    height = 11 + line * len(report.portfolios)
    for n, (label, shown, best) in enumerate(items):
        x = pdf.l_margin + n * (width + gap)
        pdf.set_fill_color(*PANEL)
        pdf.rect(x, top, width, height, style="F")
        pdf.set_xy(x, top + 1.5)
        pdf.set_font(theme.FONT, "", 7.5)
        pdf.set_text_color(*MUTED)
        pdf.multi_cell(width, 3.6, latin1(label), align="L")
        pdf.set_text_color(*TEXT)
        for i, value in enumerate(shown):
            y = top + 9.5 + i * line
            if report.is_comparison:
                _mark(pdf, i, x + 1.5, y + 2.2)
            pdf.set_xy(x + (4 if report.is_comparison else 0), y)
            pdf.set_font(theme.FONT, "B" if best == i or not report.is_comparison else "", 12)
            pdf.cell(width - 4, line, latin1(value))
    pdf.set_xy(pdf.l_margin, top + height + 1.5)


# -- what to look at first --------------------------------------------------------------------------
def _issues(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """For one portfolio: the cards shown first on screen, then every holding's return."""
    if report.is_comparison:
        return
    a = report.current
    pdf.add_page()
    _heading(pdf, issues.TITLE)
    _para(pdf, issues.NOTE, 8.5)
    pdf.ln(2)
    _findings(pdf, report, issues.issues(a, ctx.names))
    _heading(pdf, "What each holding returned", 11)
    header, rows = issues.returns_table(a, short_names(ctx.names, ctx.names, 60))
    number = 24.0
    widths = [pdf.epw - number * (len(header) - 1), *[number] * (len(header) - 1)]
    _table(pdf, header, rows, widths, marks=False)
    pdf.ln(1)
    _para(pdf, issues.basis(a), 8)


# -- the evidence ---------------------------------------------------------------------------------
def _measure_table(pdf: FPDF, report: Report, rows: list[Row], widths: tuple[float, float]) -> None:
    """widths: of the measure's name, and of each value."""
    body = [[r.label, *r.values] for r in rows]
    if report.is_comparison:
        header = ["Measure"] + [a.label for a in report.portfolios]
        fills = [[False, False, r.winner == 1] for r in rows]
        _table(pdf, header, body, [widths[0], widths[1], widths[1]], fills, [None, 0, 1], True)
    else:
        _table(
            pdf, ["Measure", "Value"], body, list(widths), portfolio=[None, 0], link_metrics=True, marks=False
        )


def _risk(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """The charts on the left; the figures, and how to read them, on the right."""
    pdf.add_page()
    _heading(pdf, "2. What drives the risk")
    top, page, chart = pdf.get_y(), pdf.page_no(), 112
    for i, a in enumerate(report.portfolios):
        if report.is_comparison:
            _mark(pdf, i, pdf.l_margin + 1, pdf.get_y() + 1.5)
            pdf.set_x(pdf.l_margin + 4)
        pdf.set_font(theme.FONT, "B", 9)
        what = f"{a.label}: weight and share of risk" if report.is_comparison else "Weight and share of risk"
        pdf.cell(chart - 4, 5, _fit(pdf, what, chart - 4), new_x="LMARGIN", new_y="NEXT")
        _image(pdf, charts.risk_png(report, ctx.names, i), chart, pdf.l_margin)
        if charts.risk_caption(a):
            _para(pdf, charts.risk_caption(a), 8, chart)
            pdf.ln(2)
    bottom = pdf.get_y()

    side, normal = pdf.l_margin + chart + 6, pdf.l_margin
    room = pdf.epw - chart - 6
    pdf.set_xy(side, top)
    pdf.set_left_margin(side)
    value = 22 if report.is_comparison else 18
    names = room - value * len(report.portfolios)
    rows = [replace(r, label=r.label.split(" (")[0]) for r in rows_for(report, risk_measures())]
    _measure_table(pdf, report, rows, (names, value))
    pdf.ln(2)
    _image(pdf, charts.vol_gauge_png(report), room, side)
    _para(pdf, how_to_read_risk(report), 8)
    pdf.ln(1)
    _para(pdf, SCORES_TEXT, 8)
    pdf.set_left_margin(normal)
    if pdf.page_no() == page:
        pdf.set_y(max(bottom, pdf.get_y()))
    pdf.ln(2)


def how_to_read_risk(report: Report) -> str:
    text = HOW_TO_READ_RISK
    if any(a.excluded for a in report.portfolios):
        text += " Weights here are scaled up to 100% after leaving out holdings without usable prices."
    return text


def _future(pdf: FPDF, report: Report) -> None:
    _heading(pdf, "3. Possible outcomes", room=80 if report.is_comparison else 115)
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
        _table(pdf, header, rows, [pdf.epw - 144] + [36] * 4, fills, portfolio, True)
        _para(pdf, "Highlighted figures are where the model portfolio does better.", 8)
        pdf.ln(3)
        _image(pdf, charts.histogram_png(report), 175)
    else:  # the table, with the spread of returns beside it
        a = report.current
        rows = [[label] + [pct(a.horizons[m][label], True) for m in months] for label, _ in PERCENTILE_ROWS]
        header, top, left = ["Outcome"] + [f"{m} months" for m in months], pdf.get_y(), 84.0
        _table(pdf, header, rows, [left - 52, 26, 26], portfolio=[None, 0, 0], link_metrics=True, marks=False)
        bottom = pdf.get_y()
        pdf.set_y(top)
        _image(pdf, charts.histogram_png(report), pdf.epw - left - 6, pdf.l_margin + left + 6)
        pdf.set_y(max(bottom, pdf.get_y()))


def _holdings(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    _heading(pdf, "4. Holdings")
    _image(pdf, charts.types_png(type_splits(report, ctx)), 175)
    n = len(report.portfolios)
    numbers = [21.0] * n + [26.0] * n  # weights, then shares of risk
    widths = [pdf.epw - 25 - sum(numbers), 25.0, *numbers]
    # A name too long for its column loses "Direct Plan - Growth" before anything else.
    pdf.set_font(theme.FONT, "", 8.5)
    names = {i: ctx.names.get(i, i) for a in report.portfolios for i in a.saved}
    brief = short_names(names, names, 60)
    names = {i: x if pdf.get_string_width(latin1(x)) < widths[0] - 2 else brief[i] for i, x in names.items()}
    header, rows, portfolio = holdings_table(report, ctx, names)
    _table(pdf, header, rows, widths, portfolio=portfolio, text_columns=(0, 1), marks=report.is_comparison)
    if any(a.excluded for a in report.portfolios):
        pdf.ln(1)
        _para(pdf, SAVED_WEIGHTS, 8)


def type_splits(report: Report, ctx: ReportContext) -> list[tuple[str, dict[str, float]]]:
    return [(a.label, split_by_type(a.saved, ctx.listings, ctx.names)) for a in report.portfolios]


def holdings_table(
    report: Report, ctx: ReportContext, shown: dict[str, str] | None = None
) -> tuple[list[str], list[list[str]], list[int | None]]:
    """Header, rows and each column's portfolio, for the screen and the PDF. A comparison has one row
    per holding in either portfolio, so what differs can be read across. shown: names to print, when
    they differ from the full ones."""
    shown = shown or ctx.names
    many = report.is_comparison
    header, portfolio = ["Holding", "Type"], [None, None]
    for what in ("weight", RISK_SHARE.lower()):
        for i, a in enumerate(report.portfolios):
            header.append(f"{a.label}\n{what}" if many else what.capitalize())
            portfolio.append(i)
    isins = sorted(
        set().union(*(a.saved for a in report.portfolios)),
        key=lambda i: ([-a.saved.get(i, 0.0) for a in report.portfolios], ctx.names.get(i, i)),
    )
    rows = []
    for i in isins:
        row = [shown.get(i, i), asset_type(ctx.listings.get(i), ctx.names.get(i, ""))]
        row += [pct(a.saved[i]) if i in a.saved else "-" for a in report.portfolios]
        for a in report.portfolios:
            row.append(pct(a.risk_share[i]) if i in a.risk_share else "left out" if i in a.saved else "-")
        rows.append(row)
    return header, rows, portfolio


# -- the appendix ---------------------------------------------------------------------------------
def _appendix(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    pdf.add_page()
    _heading(pdf, "5. Appendix")
    _heading(pdf, "All measures", 11)
    _measure_table(pdf, report, rows_for(report, VOLATILITY + OTHER), (90, 45))
    _correlations(pdf, report, ctx)
    notes = data_notes(report, ctx.names)
    if notes:
        _heading(pdf, "Data notes", 11)
        for n in notes:
            _para(pdf, "- " + n, 8)
    _glossary(pdf, report, ctx)
    _heading(pdf, "About this report", 11)
    for line in about(report, ctx):
        _para(pdf, line, 8.5)


def _correlations(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    """The grids, side by side in a comparison, each with its key below."""
    several = [a for a in report.portfolios if len(a.weights) > 1]
    if not several:
        return
    width = 86.0
    shown = [a for a in several if a.correlation is not None]
    grids = [(a, charts.correlation_png(a.correlation, ctx.names, "")) for a in shown]
    if grids:
        tallest = max(width * _shape(png) + 4.1 * len(a.correlation) for a, png in grids)
        if pdf.get_y() + 18 + tallest > pdf.h - 20:  # keep the title with its grids
            pdf.add_page()
    _heading(pdf, "How the holdings move together", 11)
    top = bottom = pdf.get_y()
    for n, (a, png) in enumerate(grids):
        x = pdf.l_margin + n * (width + 8)
        pdf.set_xy(x, top)
        if report.is_comparison:
            pdf.set_font(theme.FONT, "B", 9)
            pdf.cell(width, 5, _fit(pdf, a.label, width))
            pdf.set_xy(x, top + 6)
        _image(pdf, png, width, x)
        for line in charts.correlation_key(a.correlation, ctx.names):
            pdf.set_x(x)
            pdf.set_font(theme.FONT, "", 8)
            pdf.cell(width, 4.1, _fit(pdf, line, width, middle=True))
            pdf.ln(4.1)
        bottom = max(bottom, pdf.get_y())
    pdf.set_xy(pdf.l_margin, bottom + (1 if grids else 0))
    for line in no_grid(report):
        _para(pdf, line, 8)


def no_grid(report: Report) -> list[str]:
    """Why a portfolio with several holdings has no correlation grid."""
    text = f"not shown for portfolios with more than {MAX_CORRELATION_ASSETS} analysed holdings."
    return [
        f"{a.label}: {text}" if report.is_comparison else text.capitalize()
        for a in report.portfolios
        if a.correlation is None and len(a.weights) > 1
    ]


def about(report: Report, ctx: ReportContext) -> list[str]:
    return [
        f"Prepared for {ctx.prepared_for}.",
        f"Prices as of {report.prices_as_of}. History used: {report.history_start} to {report.history_end}.",
        f"Calculated with Conifer engine {report.engine_version}.",
    ]


def _glossary(pdf: FPDF, report: Report, ctx: ReportContext) -> None:
    _heading(pdf, "What these measures mean", 11)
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


def build_pdf(report: Report, ctx: ReportContext, compress: bool = True) -> bytes:
    pdf = _Pdf(format="A4")
    pdf.set_compression(compress)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_title(latin1(TITLE))
    pdf.set_creation_date(datetime.now(UTC))
    for style, file in theme.FONT_FILES.items():
        pdf.add_font(theme.FONT, style, file)
    pdf.set_text_color(*TEXT)
    pdf.add_page()

    # Metric names in the tables link to their entry in "What these measures mean".
    pdf.glossary_links = {term: pdf.add_link() for term, _ in glossary(report, ctx.risk_free_text)}
    _masthead(pdf, report, ctx)
    _summary(pdf, report, ctx)
    _issues(pdf, report, ctx)
    _risk(pdf, report, ctx)
    _future(pdf, report)
    _holdings(pdf, report, ctx)
    _appendix(pdf, report, ctx)
    return bytes(pdf.output())
