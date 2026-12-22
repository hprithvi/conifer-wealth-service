"""Conifer brand look for the Streamlit app: palette, a small CSS layer and green-dot chips.

Colours come from coniferwealth.in (Tailwind neutral dark with emerald accents); the base theme
is in .streamlit/config.toml at the repository root.
"""

from __future__ import annotations

import html

GREEN = "#10B981"  # emerald-500: accents, dots, the current / single portfolio
GREEN_DARK = "#059669"  # emerald-600: primary buttons
BLUE = "#3B82F6"  # blue-500: the model portfolio in comparisons
BLUE_LIGHT = "#60A5FA"  # blue-400: tabs, section labels, card icons
BG = "#0A0A0A"
CARD = "#12171D"
BORDER = "#262626"
MUTED = "#A3A3A3"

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
[class*="st-key-cardg_"] {{ border-top: 3px solid {GREEN} !important; }}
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
button[data-testid="stBaseButton-secondary"]:hover {{ border-color: {GREEN} !important; }}
/* tabs: larger, spaced out, blue for the open one */
[role="tablist"] {{
  gap: 24px !important; border-bottom: 1px solid {BORDER}; overflow-x: auto; scrollbar-width: none;
}}
[data-testid="stTab"] {{ padding: 12px 2px 14px !important; flex: none; }}
[data-testid="stTab"] p {{ font-size: 1.1rem !important; font-weight: 500; color: #D4D4D4 !important; }}
[data-testid="stTab"]:hover p {{ color: {BLUE_LIGHT} !important; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: {BLUE_LIGHT} !important; font-weight: 600; }}
[data-testid="stTab"] .react-aria-SelectionIndicator {{
  background-color: {BLUE_LIGHT} !important; height: 3px !important;
}}
@media (max-width: 640px) {{
  [role="tablist"] {{ gap: 20px !important; }}
  [data-testid="stTab"] p {{ font-size: 1.02rem !important; }}
}}
/* section labels inside tabs ("How it works", "What you get") in blue */
[data-testid="stMarkdownContainer"] h5 {{ color: {BLUE_LIGHT}; }}
/* expander headers: readable, a little larger */
[data-testid="stExpander"] summary p {{ font-size: 1.05rem; font-weight: 600; }}
[data-testid="stExpander"] summary span[data-testid="stIconMaterial"] {{ color: {BLUE_LIGHT}; }}
/* metric tiles */
[data-testid="stMetric"] {{
  background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 12px 16px;
}}
[data-testid="stMetricValue"] {{ color: {GREEN}; }}
/* icons: blue in feature and step cards, green in the hero and plug cards */
h1 span[role="img"][aria-label$=" icon"], h2 span[role="img"][aria-label$=" icon"],
h3 span[role="img"][aria-label$=" icon"], h4 span[role="img"][aria-label$=" icon"],
h5 span[role="img"][aria-label$=" icon"], [class*="st-key-card"] span[role="img"][aria-label$=" icon"] {{
  color: {BLUE_LIGHT};
}}
.st-key-cardg_hero span[role="img"], [class*="st-key-cardg_plug_"] span[role="img"] {{
  color: {GREEN} !important;
}}
[class*="st-key-cardb_"] {{ border-top: 3px solid {BLUE} !important; }}
[class*="st-key-card_step_"] {{ border-top: 3px solid {BLUE} !important; }}
/* hide the heading anchor links on cards */
[class*="st-key-card"] [data-testid="stHeaderActionElements"] {{ display: none; }}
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
