"""HTML tables and glossary for the on-screen report, so metric names can link to their meaning
and Portfolio A and B columns can carry their own marker and tint."""

from __future__ import annotations

import html

from conifer_harness.findings import Finding
from conifer_harness.measures import anchor, glossary_term

# Portfolio markers: A is a green circle, B a blue square, so they differ in shape as well as colour.
MARKS = ('<span class="cw-mark cw-mark-a"></span>', '<span class="cw-mark cw-mark-b"></span>')


def mark(i: int) -> str:
    return MARKS[i] if 0 <= i < len(MARKS) else ""


def metric_link(label: str, key: str, meanings: dict[str, str]) -> str:
    """The metric name as an in-page link to its glossary entry, with its meaning on hover."""
    term = glossary_term(label)
    text = html.escape(label)
    if term is None:
        return text
    tip = html.escape(meanings.get(term, ""), quote=True)
    return f'<a class="cw-metric" href="#{key}-g-{anchor(term)}" title="{tip}">{text}</a>'


def table(
    header: list[str],
    rows: list[list[str]],
    portfolio: list[int | None],
    better: list[list[bool]] | None,
    key: str,
    meanings: dict[str, str],
    text_columns: tuple[int, ...] = (0,),
    marks: bool = True,
) -> str:
    """portfolio[c] is 0 for a Portfolio A column, 1 for B, None otherwise. Metric names in the first
    column become links. Every column is right-aligned but the text_columns. Without marks the columns
    keep their tint but not the A and B markers, for a report on one portfolio."""

    def cls(c: int, hit: bool = False) -> str:
        parts = [_cls(portfolio[c]), "" if c in text_columns else "cw-num", "cw-better" if hit else ""]
        return " ".join(x for x in parts if x)

    head = "".join(
        f'<th class="{cls(c)}">{mark(portfolio[c]) if marks and portfolio[c] is not None else ""}'
        + html.escape(h).replace("\n", "<br>")
        + "</th>"
        for c, h in enumerate(header)
    )
    body = []
    for r, row in enumerate(rows):
        cells = []
        for c, v in enumerate(row):
            hit = bool(better and better[r][c])
            text = metric_link(v, key, meanings) if c == 0 else ("\u2713 " if hit else "") + html.escape(v)
            cells.append(f'<td class="{cls(c, hit)}">{text}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    rows_html = "".join(body)
    return (
        f'<div class="cw-table-wrap"><table class="cw-table"><thead><tr>{head}</tr></thead>'
        f"<tbody>{rows_html}</tbody></table></div>"
    )


def _cls(p: int | None) -> str:
    return {0: "cw-col-a", 1: "cw-col-b"}.get(p, "") if p is not None else ""


def verdict_html(headline: str, better: list[tuple[int, str]], note: str, labels: list[str]) -> str:
    rows = "".join(
        f"<li>{mark(i)}<span><strong>{html.escape(labels[i])}</strong> does better on "
        f"{html.escape(text)}</span></li>"
        for i, text in better
    )
    return (
        f'<div class="cw-verdict"><strong class="cw-verdict-head">{html.escape(headline)}</strong>'
        f"<ul>{rows}</ul><small>{html.escape(note)}</small></div>"
    )


def headline_html(headline: str, text: str, note: str) -> str:
    """The same panel for one portfolio."""
    return (
        f'<div class="cw-verdict"><strong class="cw-verdict-head">{html.escape(headline)}</strong>'
        f"<p>{html.escape(text)}</p><small>{html.escape(note)}</small></div>"
    )


def key_figures_html(items: list[tuple[str, str]], key: str, meanings: dict[str, str]) -> str:
    """One portfolio's key figures, two to a row."""
    cells = "".join(
        f"<div><small>{metric_link(label, key, meanings)}</small><b>{html.escape(value)}</b></div>"
        for label, value in items
    )
    return f'<div class="cw-keys">{cells}</div>'


def findings_html(items: list[Finding], labels: list[str]) -> str:
    """A card for each finding: a line for each portfolio with its figure on the right."""
    cards = []
    for f in items:
        rows = []
        for line in f.lines:
            whose = ""
            if line.portfolio is not None:
                whose = f"<strong>{html.escape(labels[line.portfolio])}:</strong> "
            sign = mark(line.portfolio) if line.portfolio is not None else ""
            rows.append(
                f"<li>{sign}<span>{whose}{html.escape(line.text)}</span><b>{html.escape(line.figure)}</b></li>"
            )
        cards.append(
            f'<div class="cw-finding"><strong class="cw-finding-head">{html.escape(f.title)}</strong>'
            f"<ul>{''.join(rows)}</ul><small>{html.escape(f.note)}</small></div>"
        )
    return f'<div class="cw-findings">{"".join(cards)}</div>'


def outcomes_html(title: str, rows: list[tuple[str, list[tuple[str, str]]]]) -> str:
    """The clean view's figures on an evergreen panel, with a row for each portfolio. rows: (its name
    as HTML, or nothing for a single one, and its figures)."""
    body = "".join(
        (f"<h3>{name}</h3>" if name else "")
        + "<div>"
        + "".join(f"<p><span>{html.escape(k)}</span><b>{html.escape(v)}</b></p>" for k, v in items)
        + "</div>"
        for name, items in rows
    )
    return f'<div class="cw-outcomes"><h2>{html.escape(title)}</h2>{body}</div>'


def scores_html(scores: list[tuple[str, str, list[float]]], labels: list[str]) -> str:
    """Scores out of 100 as bars: (name, what it means, a value for each portfolio)."""
    cells = []
    for name, meaning, values in scores:
        bars = "".join(
            '<div class="row">'
            + (f"<span>{html.escape(label)}</span>" if len(values) > 1 else "")
            + f'<i aria-hidden="true"><i class="{"b" if n else "a"}" style="width:{v:.0f}%"></i></i>'
            + f"<b>{v:.0f}</b></div>"
            for n, (label, v) in enumerate(zip(labels, values, strict=True))
        )
        cells.append(
            f"<div><strong>{html.escape(name)}</strong>{bars}<small>{html.escape(meaning)}</small></div>"
        )
    return f'<div class="cw-scores">{"".join(cells)}</div>'


def glossary_html(items: list[tuple[str, str]], key: str) -> str:
    lis = "".join(
        f'<li id="{key}-g-{anchor(term)}"><strong>{html.escape(term)}</strong>: {html.escape(text)}</li>'
        for term, text in items
    )
    return f'<ul class="cw-gloss">{lis}</ul>'
