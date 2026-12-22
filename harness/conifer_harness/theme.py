"""Conifer brand look for the Streamlit app: palette, a small CSS layer and green-dot chips.

Colours come from coniferwealth.in (Tailwind neutral dark with emerald accents); the base theme
is in .streamlit/config.toml at the repository root.
"""

from __future__ import annotations

import html

GREEN = "#10B981"  # emerald-500: accents, dots, the current / single portfolio
GREEN_DARK = "#059669"  # emerald-600: primary buttons
BLUE = "#1D4ED8"  # blue-700: card edges and the active-tab underline
BLUE_CHART = "#2563EB"  # blue-600: the model portfolio in charts (brighter, so lines show on dark)
RED = "#F87171"  # red-400: "never stored" (7.0:1 contrast on the card background)
BG = "#0A0A0A"
CARD = "#12171D"
BORDER = "#262626"
MUTED = "#A3A3A3"
TEXT = "#FAFAFA"

CSS = f"""
<style>
/* system font for text only: icon elements keep their own icon font */
html, body, .stApp, p, li, label, input, textarea, h1, h2, h3, h4, h5, h6,
[data-testid="stMarkdownContainer"], button p, [data-baseweb="tab"] p {{
  font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
[data-testid="stIconMaterial"], span[role="img"][aria-label$=" icon"] {{
  font-family: "Material Symbols Rounded" !important;
}}
h1, h2, h3 {{ letter-spacing: -0.02em; }}
/* cards: bordered containers made with a card_ or cardg_ key (cardg_ adds the green top edge) */
[class*="st-key-card"] {{
  background: linear-gradient(180deg, {CARD} 0%, #0E1216 100%);
  border-color: {BORDER} !important;
  border-radius: 10px !important;
}}
[class*="st-key-cardg_"] {{ border-top: 2px solid {GREEN} !important; }}
[class*="st-key-cardb_"] {{ border-top: 2px solid {BLUE} !important; }}
/* text: titles white, body in cards muted grey, icons grey */
[class*="st-key-card"] p, [class*="st-key-card"] li {{ color: {MUTED}; }}
[class*="st-key-card"] strong, [class*="st-key-card"] h1, [class*="st-key-card"] h2,
[class*="st-key-card"] h3, [class*="st-key-card"] h4, [class*="st-key-card"] h5 {{ color: {TEXT}; }}
span[role="img"][aria-label$=" icon"], [data-testid="stExpander"] summary [data-testid="stIconMaterial"] {{
  color: {MUTED};
}}
a, [data-testid="stMarkdownContainer"] a {{ color: {TEXT} !important; text-decoration: underline; }}
/* primary buttons: green with dark text, like the site's "Get Started" */
button[kind="primary"], button[data-testid="stBaseButton-primary"] {{
  background-color: {GREEN_DARK} !important; border-color: {GREEN_DARK} !important;
  color: #0A0A0A !important; font-weight: 600;
}}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {{
  background-color: {GREEN} !important; border-color: {GREEN} !important;
}}
button[data-testid="stBaseButton-primary"] p, button[kind="primary"] p {{ color: #0A0A0A !important; }}
[class*="st-key-plug_"] button p::after {{ content: "  \\2192"; }}
/* secondary buttons: outlined */
button[data-testid="stBaseButton-secondary"] {{
  background: transparent !important; border: 1px solid {BORDER} !important;
}}
button[data-testid="stBaseButton-secondary"]:hover {{ border-color: {MUTED} !important; }}
/* tabs: larger, spaced out, blue for the open one */
[role="tablist"] {{
  gap: 24px !important; border-bottom: 1px solid {BORDER}; overflow-x: auto; scrollbar-width: none;
}}
[data-testid="stTab"] {{ padding: 12px 2px 14px !important; flex: none; }}
[data-testid="stTab"] p {{ font-size: 1.1rem !important; font-weight: 500; color: #D4D4D4 !important; }}
[data-testid="stTab"] p {{ color: {MUTED} !important; }}
[data-testid="stTab"]:hover p, [data-testid="stTab"][aria-selected="true"] p {{ color: {TEXT} !important; }}
[data-testid="stTab"][aria-selected="true"] p {{ font-weight: 600; }}
[data-testid="stTab"] .react-aria-SelectionIndicator {{
  background-color: {BLUE} !important; height: 2px !important;
}}
@media (max-width: 640px) {{
  [role="tablist"] {{ gap: 20px !important; }}
  [data-testid="stTab"] p {{ font-size: 1.02rem !important; }}
}}
/* expander headers: readable, a little larger */
[data-testid="stExpander"] summary p {{ font-size: 1.05rem; font-weight: 600; }}
/* metric tiles */
[data-testid="stMetric"] {{
  background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 12px 16px;
}}
/* hide the heading anchor links on cards */
[class*="st-key-card"] [data-testid="stHeaderActionElements"], h5 [data-testid="stHeaderActionElements"] {{
  display: none;
}}
/* sidebar: the page list as full-width cards, the open page marked with a blue edge */
[data-testid="stSidebar"] [data-testid="stRadio"], [data-testid="stSidebar"] [role="radiogroup"] {{
  width: 100% !important; gap: 8px;
}}
[data-testid="stSidebar"] [role="radiogroup"] > div {{ width: 100%; display: flex; }}
[data-testid="stSidebar"] [data-testid="stRadioOption"] {{
  flex: 1; box-sizing: border-box; margin: 0; padding: 12px 14px; border: 1px solid {BORDER};
  border-radius: 10px;
  background: {CARD}; cursor: pointer; transition: border-color .15s, background .15s;
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:not([data-testid]) {{
  display: none;
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"] p {{
  font-size: 1.1rem !important; font-weight: 500; color: #D4D4D4;
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"] span[role="img"] {{
  color: {MUTED}; margin-right: 8px; font-size: 1.3rem;
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover {{
  border-color: {MUTED}; background: #18202A;
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] {{
  border-color: {BLUE}; border-left: 4px solid {BLUE}; background: rgba(29,78,216,0.16);
}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p,
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] span[role="img"] {{
  color: {TEXT}; font-weight: 600;
}}
.st-key-side_foot {{ margin-top: 1.5rem; padding-top: 1rem; border-top: 1px solid {BORDER}; }}
/* chips with a green dot */
.cw-chips {{ display: flex; flex-wrap: wrap; gap: 8px 22px; margin: 4px 0 8px; }}
.cw-chip {{ display: inline-flex; align-items: center; gap: 8px; color: #E5E5E5; font-size: 0.95rem; }}
.cw-chip::before {{
  content: ""; width: 14px; height: 14px; border-radius: 9999px; background: {GREEN}; flex: none;
}}
.cw-hero {{ font-size: 2.6rem !important; line-height: 1.15 !important; margin: 0.4rem 0 0.6rem !important; }}
@media (max-width: 640px) {{
  .cw-hero {{ font-size: 1.9rem !important; }}
  .st-key-cardg_hero h4 {{ font-size: 1.05rem; }}
}}
.cw-or {{ text-align: center; color: {MUTED}; font-weight: 600; font-size: 1.1rem; padding: 8px 0; }}
/* privacy cards: colour only on the edge and the tick / cross marks */
.st-key-card_never {{ border-top: 2px solid {RED} !important; }}
.st-key-card_never p > span[role="img"], .st-key-card_never h4 span[role="img"] {{ color: {RED} !important; }}
.st-key-card_kept {{ border-top: 2px solid {GREEN} !important; }}
.st-key-card_kept p > span[role="img"], .st-key-card_kept h4 span[role="img"] {{ color: {GREEN} !important; }}
/* report tables: metric names link to their meaning; A and B columns have their own tint */
.cw-table-wrap {{ overflow-x: auto; margin: 0 0 1rem; }}
.cw-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; }}
.cw-table th, .cw-table td {{
  padding: 7px 12px; border-bottom: 1px solid {BORDER}; text-align: left; white-space: nowrap;
}}
.cw-table th {{ color: {MUTED}; font-weight: 600; }}
.cw-table td {{ color: {TEXT}; }}
.cw-col-a {{ background: rgba(16,185,129,0.06); }}
.cw-col-b {{ background: rgba(37,99,235,0.09); }}
th.cw-col-a {{ box-shadow: inset 0 2px 0 {GREEN}; }}
th.cw-col-b {{ box-shadow: inset 0 2px 0 {BLUE_CHART}; }}
td.cw-better {{ font-weight: 700; background: rgba(37,99,235,0.24); }}
.cw-mark {{ display: inline-block; width: 9px; height: 9px; margin-right: 7px; vertical-align: 1px; }}
.cw-mark-a {{ background: {GREEN}; border-radius: 9999px; }}
.cw-mark-b {{ background: {BLUE_CHART}; border-radius: 2px; }}
a.cw-metric {{
  color: {TEXT} !important; text-decoration: underline dotted {MUTED} !important; text-underline-offset: 3px;
}}
a.cw-metric:hover {{ text-decoration-color: {TEXT} !important; }}
.cw-gloss li {{ scroll-margin-top: 80px; margin-bottom: 4px; }}
.cw-gloss li:target, .cw-gloss li.cw-hit {{
  background: rgba(37,99,235,0.18); border-radius: 6px; box-shadow: -6px 0 0 rgba(37,99,235,0.18);
}}
.cw-gloss-box {{ border: 1px solid {BORDER}; border-radius: 10px; padding: 10px 16px; background: {CARD}; }}
.cw-gloss-box > summary {{ cursor: pointer; font-weight: 600; color: {TEXT}; }}
.cw-gloss-box[open] > summary {{ margin-bottom: 10px; }}
.cw-glance-row {{ line-height: 1.9; }}
.cw-accent {{ color: {GREEN}; }}
.cw-brand {{ font-weight: 700; font-size: 1.35rem; letter-spacing: -0.02em; }}
.cw-brand::before {{
  content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 9999px;
  background: {GREEN}; margin-right: 8px; vertical-align: middle;
}}
</style>
"""


def chips(labels: list[str]) -> str:
    """HTML for a row of benefit labels, each with a green dot."""
    items = "".join(f'<span class="cw-chip">{html.escape(label)}</span>' for label in labels)
    return f'<div class="cw-chips">{items}</div>'


def accent(text: str) -> str:
    return f'<span class="cw-accent">{html.escape(text)}</span>'


BRAND = '<div class="cw-brand">Conifer</div>'
