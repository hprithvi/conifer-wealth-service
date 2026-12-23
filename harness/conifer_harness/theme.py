"""Conifer's look for the Streamlit app: evergreen and lime on the landing page, clean white
elsewhere, set in Bricolage Grotesque.

The base theme and the font are in .streamlit/config.toml at the repository root; this adds the
palette names and a small CSS layer.
"""

from __future__ import annotations

import html

GREEN = "#0F7B57"  # marks: the current / single portfolio, ticks, accents
GREEN_DARK = "#0B5C41"  # primary buttons and links
FIELD = "#0C3B2C"  # the landing page's evergreen sections
LIME = "#CBF15B"  # the accent on evergreen: buttons and the median line
ON_FIELD = "#F3F8F1"
ON_FIELD_SOFT = "#D5E5DB"
BLUE = "#3B63D1"  # the model portfolio
PANEL = "#F1F5F2"
RULE = "#D9E2DC"
MUTED = "#4A5550"
TEXT = "#101513"

CSS = f"""
<style>
h1, h2, h3 {{ letter-spacing: -0.03em; text-wrap: balance; }}
a, [data-testid="stMarkdownContainer"] a {{ color: {GREEN_DARK}; text-underline-offset: 3px; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: {MUTED}; opacity: 1; }}
[class*="st-key-card"] {{ background: {PANEL}; border: 0 !important; padding: 1rem !important; }}
[data-testid="stTab"] {{ flex: none; }}
[role="tablist"] {{ gap: 24px !important; overflow-x: auto; scrollbar-width: none; }}
[data-testid="stTab"][aria-selected="true"] p, [data-testid="stExpander"] summary p {{ font-weight: 600; }}
.cw-brand {{ font-weight: 700; font-size: 1.45rem; letter-spacing: -0.03em; }}

/* landing page: a centred column, with evergreen sections that run to the window's edges */
[data-testid="stMain"]:has(.st-key-landing) {{ overflow-x: clip; }}
[data-testid="stMainBlockContainer"]:has(.st-key-landing) {{ padding-top: 0; padding-bottom: 0; }}
.stApp:has(.st-key-landing) [data-testid="stHeader"] {{ background: transparent; pointer-events: none; }}
.st-key-landing {{ max-width: 1160px; margin: -1rem auto 0; gap: 0; }}
.st-key-hero, .st-key-sec_request {{ position: relative; isolation: isolate; color: {ON_FIELD}; }}
.st-key-hero::before, .st-key-sec_request::before {{
  content: ""; position: absolute; z-index: -2; top: 0; bottom: 0; left: 50%; width: 100vw;
  transform: translateX(-50%); background: {FIELD};
}}
.st-key-hero {{ padding: 1.4rem 0 3rem; gap: 0; }}
.st-key-open_login button, .st-key-open_login button p {{ color: {ON_FIELD}; }}
.cw-hero {{
  font-size: clamp(3.2rem, 8vw, 6.5rem) !important; line-height: 0.95 !important; font-weight: 700 !important;
  letter-spacing: -0.05em !important; color: {ON_FIELD}; max-width: 7.6em;
  padding: 2rem 0 0 !important; margin: 0 !important;
}}
.st-key-hero_text {{ max-width: 34rem; }}
.st-key-masthead .cw-brand {{ margin-bottom: 1rem; }}
.cw-lede {{ font-size: 1.15rem; line-height: 1.5; color: {ON_FIELD_SOFT}; }}
.st-key-hero_buttons {{ margin: 0.4rem 0 1.4rem; }}
.st-key-request_hero button, .st-key-sample_hero button {{ padding: 0.75rem 1.7rem; }}
.st-key-request_hero button p, .st-key-sample_hero button p {{ font-size: 1.08rem; font-weight: 600; }}
.st-key-request_hero button, .st-key-sec_request button[kind$="ormSubmit"] {{
  background: {LIME}; border-color: {LIME}; color: {FIELD};
}}
.st-key-request_hero button:hover, .st-key-sec_request button[kind$="ormSubmit"]:hover {{
  background: #DDF98A; border-color: #DDF98A; color: {FIELD};
}}
.st-key-sample_hero button {{ background: transparent; border-color: {ON_FIELD_SOFT}; color: {ON_FIELD}; }}
.st-key-sample_hero button:hover {{ border-color: {LIME}; color: {LIME}; }}
.st-key-hero button:focus-visible, .st-key-sec_request button:focus-visible {{
  outline: 3px solid {LIME}; outline-offset: 3px;
}}

/* the outcomes drawing across the hero */
.cw-art {{
  position: relative; z-index: -1; height: 360px; width: 100vw; left: 50%; transform: translateX(-50%);
  margin-top: -90px; pointer-events: none;
}}
.cw-art img {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
.cw-end {{
  position: absolute; right: max(1rem, calc(50vw - 580px)); text-align: right; line-height: 1.05;
  text-shadow: 0 0 10px {FIELD}, 0 0 4px {FIELD};
}}
.cw-end b {{ display: block; font-size: 2.6rem; letter-spacing: -0.04em; color: {ON_FIELD}; }}
.cw-end span {{ font-size: 0.88rem; color: {ON_FIELD_SOFT}; }}
.cw-note {{ font-size: 0.88rem; color: {ON_FIELD_SOFT}; }}

/* white sections */
[class*="st-key-sec_"] {{ padding: 5rem 0; }}
[class*="st-key-sec_"] h2 {{ font-size: clamp(2rem, 4.4vw, 3.2rem); line-height: 1.02; padding: 0 0 0.6rem; }}
.cw-read {{ font-size: 1.15rem; line-height: 1.55; color: {MUTED}; max-width: 38em; }}
.st-key-panel {{ background: {PANEL}; border-radius: 24px; padding: 1.5rem; margin-top: 1rem; }}
.st-key-panel_controls, .st-key-panel_chart {{ background: #FFFFFF; border-radius: 16px; padding: 1.4rem; }}
.cw-hold {{ display: grid; grid-template-columns: 8.6rem 1fr 2.6rem; align-items: center; padding: 6px 0; }}
.cw-hold i {{ display: block; height: 8px; border-radius: 8px; background: {GREEN}; }}
.cw-hold b {{ text-align: right; }}
.cw-hold.off {{ color: #7A857F; }}
.cw-figs {{ margin: 0.5rem 0; display: flex; flex-wrap: wrap; gap: 0.6rem 2.2rem; }}
.cw-figs span {{ display: block; font-size: 0.88rem; color: {MUTED}; }}
.cw-figs b {{ font-size: 2rem; line-height: 1.1; letter-spacing: -0.04em; }}
.st-key-pdf_page img {{ border-radius: 6px; box-shadow: 0 12px 40px rgba(12, 59, 44, 0.18); }}
.st-key-pdf_page {{ background: {PANEL}; border-radius: 24px; padding: clamp(1rem, 4vw, 3rem); }}
.cw-names {{ font-size: 1.6rem !important; font-weight: 600; letter-spacing: -0.03em; color: {GREEN}; }}
.st-key-sec_team {{ padding-top: 0; }}
.st-key-sec_steps h3 {{ padding: 0.6rem 0 0.4rem; }}
.cw-step b.n {{ display: block; margin-top: 1rem; font-size: 3.4rem; line-height: 1;
  letter-spacing: -0.05em; color: {GREEN};
}}

/* request section: the form on evergreen */
.st-key-sec_request {{ padding-bottom: 2rem; }}
.st-key-sec_request h2, .st-key-sec_request label p,
.st-key-sec_request [data-testid="stMarkdownContainer"] p,
.st-key-sec_request a {{ color: {ON_FIELD} !important; }}
.st-key-sec_request [data-testid="stCaptionContainer"] p,
.st-key-sec_request [data-testid="stCaptionContainer"] span {{ color: {ON_FIELD_SOFT} !important; }}
.st-key-sec_request button[kind$="ormSubmit"] p {{ color: {FIELD} !important; font-weight: 600; }}
.st-key-sec_request [data-testid="stAlert"] {{ background: #FFFFFF; border-radius: 12px; }}
.st-key-sec_request [data-testid="stAlert"] p {{ color: {TEXT} !important; }}
.st-key-sec_request [data-testid="stForm"] :is(input, textarea, [data-testid="stSelectbox"] > div > div) {{
  background-color: #FFFFFF; color: {TEXT}; border-radius: 12px;
}}
.st-key-footer {{ border-top: 1px solid rgba(213, 229, 219, 0.3); padding-top: 1.4rem; margin-top: 3rem; }}

@media (max-width: 640px) {{
  /* phones: words and buttons first, then the drawing */
  .st-key-hero {{ padding-bottom: 1.5rem; }}
  .st-key-hero > :has(.st-key-hero_text), .st-key-hero > .st-key-hero_text {{ order: 1; }}
  .st-key-hero > :has(.cw-art) {{ order: 2; }}
  .st-key-hero > :has(.cw-note) {{ order: 3; }}
  .cw-hero {{ font-size: 3.2rem !important; padding: 1.2rem 0 1rem !important; }}
  .st-key-hero_text {{ padding-top: 1.3rem; }}
  .cw-lede {{ font-size: 1.05rem; }}
  .cw-art {{ margin-top: 0; height: 330px; }}
  .cw-end b {{ font-size: 1.8rem; }}
  .cw-end span {{ font-size: 0.8rem; }}
  [class*="st-key-sec_"] {{ padding: 3.2rem 0; }}
  .st-key-panel {{ padding: 0.7rem; }}
  .st-key-panel_controls, .st-key-panel_chart {{ padding: 1rem; }}
}}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; }} }}

/* report tables: metric names link to their meaning; A and B columns have their own tint */
.cw-table-wrap {{ overflow-x: auto; margin: 0 0 1rem; }}
.cw-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; }}
.cw-table th, .cw-table td {{
  padding: 7px 12px; border-bottom: 1px solid {RULE}; text-align: left; white-space: nowrap;
}}
.cw-table th {{ color: {MUTED}; font-weight: 600; }}
.cw-table td {{ color: {TEXT}; }}
.cw-col-a {{ background: rgba(15,123,87,0.07); }}
.cw-col-b {{ background: rgba(59,99,209,0.07); }}
th.cw-col-a {{ box-shadow: inset 0 2px 0 {GREEN}; }}
th.cw-col-b {{ box-shadow: inset 0 2px 0 {BLUE}; }}
td.cw-better {{ font-weight: 700; background: rgba(59,99,209,0.18); }}
.cw-mark {{ display: inline-block; width: 9px; height: 9px; margin-right: 7px; vertical-align: 1px; }}
.cw-mark-a {{ background: {GREEN}; border-radius: 9999px; }}
.cw-mark-b {{ background: {BLUE}; border-radius: 2px; }}
a.cw-metric {{
  color: {TEXT} !important; text-decoration: underline dotted {MUTED} !important; text-underline-offset: 3px;
}}
a.cw-metric:hover {{ text-decoration-color: {TEXT} !important; }}
.cw-gloss li {{ scroll-margin-top: 80px; margin-bottom: 4px; }}
.cw-gloss li:target {{ background: rgba(59,99,209,0.14); border-radius: 6px; }}
.cw-glance-row {{ line-height: 1.9; }}
</style>
"""


def paragraph(text: str, css_class: str, tag: str = "p") -> str:
    return f'<{tag} class="{css_class}">{html.escape(text)}</{tag}>'


BRAND = '<div class="cw-brand">Conifer</div>'

EMPTY_ART = '<div class="cw-art"></div>'  # holds the drawing's place until prices are read


def holdings(names: list[str], n: int) -> str:
    """The slider's holdings: the first n in equal parts, the rest greyed out."""
    rows = []
    for k, name in enumerate(names):
        share = 1 / n if k < n else 0
        rows.append(
            f'<div class="cw-hold{"" if share else " off"}"><span>{html.escape(name)}</span>'
            f'<span><i style="width:{share:.0%}"></i></span><b>{f"{share:.0%}" if share else "–"}</b></div>'
        )
    return "".join(rows)


def figures(items: list[tuple[str, str]]) -> str:
    cells = "".join(f"<div><span>{html.escape(k)}</span><b>{html.escape(v)}</b></div>" for k, v in items)
    return f'<div class="cw-figs">{cells}</div>'


def step(n: int, title: str, text: str) -> str:
    return (
        f'<div class="cw-step"><b class="n">{n}</b><h3>{html.escape(title)}</h3>'
        f'<p class="cw-read">{html.escape(text)}</p></div>'
    )
