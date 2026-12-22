"""HTML tables and glossary for the on-screen report, so metric names can link to their meaning
and Portfolio A and B columns can carry their own marker and tint."""

from __future__ import annotations

import html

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
) -> str:
    """portfolio[c] is 0 for a Portfolio A column, 1 for B, None otherwise. The first column holds
    metric names, which become links."""
    head = "".join(
        f'<th class="{_cls(portfolio[c])}">{mark(portfolio[c]) if portfolio[c] is not None else ""}'
        f"{html.escape(h)}</th>"
        for c, h in enumerate(header)
    )
    body = []
    for r, row in enumerate(rows):
        cells = []
        for c, v in enumerate(row):
            hit = bool(better and better[r][c])
            text = metric_link(v, key, meanings) if c == 0 else ("\u2713 " if hit else "") + html.escape(v)
            cls = _cls(portfolio[c]) + (" cw-better" if hit else "")
            cells.append(f'<td class="{cls.strip()}">{text}</td>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    rows_html = "".join(body)
    return (
        f'<div class="cw-table-wrap"><table class="cw-table"><thead><tr>{head}</tr></thead>'
        f"<tbody>{rows_html}</tbody></table></div>"
    )


def _cls(p: int | None) -> str:
    return {0: "cw-col-a", 1: "cw-col-b"}.get(p, "") if p is not None else ""


def glossary_html(items: list[tuple[str, str]], key: str) -> str:
    lis = "".join(
        f'<li id="{key}-g-{anchor(term)}"><strong>{html.escape(term)}</strong>: {html.escape(text)}</li>'
        for term, text in items
    )
    # Collapsed by default. A metric-name link opens it: browsers open a closed <details> around
    # the link's target (GLOSSARY_JS does it where a browser doesn't), then scroll and highlight.
    return (
        f'<details class="cw-gloss-box" id="{key}-glossary"><summary>Show what each measure means'
        f'</summary><ul class="cw-gloss">{lis}</ul></details>'
    )


GLOSSARY_JS = """<script>
(() => {
  const doc = window.parent.document;
  if (doc.__cwGloss) return;
  doc.__cwGloss = true;
  doc.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a.cw-metric");
    if (!a) return;
    const el = doc.getElementById(decodeURIComponent(a.getAttribute("href").slice(1)));
    if (!el) return;
    e.preventDefault();
    const box = el.closest("details");
    if (box) box.open = true;
    doc.querySelectorAll(".cw-gloss li.cw-hit").forEach((li) => li.classList.remove("cw-hit"));
    el.classList.add("cw-hit");
    el.scrollIntoView({ behavior: "smooth", block: "center" });
  });
})();
</script>"""
