"""Conifer's look for the Streamlit app: evergreen and lime on the landing page, the login
page and the sidebar, clean white where the work happens, set in Bricolage Grotesque.

The base theme and the font are in .streamlit/config.toml at the repository root; this adds the
palette names, a small CSS layer, and the same font as files for the PDF report and its charts.
"""

from __future__ import annotations

import html
from pathlib import Path

GREEN = "#0F7B57"  # marks: the current / single portfolio, ticks, accents
GREEN_DARK = "#0B5C41"  # primary buttons and links
FIELD = "#0C3B2C"  # evergreen: landing page sections, the login page and the sidebar
LIME = "#CBF15B"  # the accent on evergreen: buttons and the investment that holds
CORAL = "#F4A582"  # on evergreen: the investments that fall
ON_FIELD = "#F3F8F1"
ON_FIELD_SOFT = "#D5E5DB"
BLUE = "#3B63D1"  # the model portfolio
PANEL = "#F1F5F2"
RULE = "#D9E2DC"
MUTED = "#4A5550"
TEXT = "#101513"

# Streamlit Community Cloud puts its own buttons (Share, GitHub...) in a 3.75rem strip across the top
# of the window, and the strip takes the clicks: the landing and login pages start below it.
TOP_BAR = "4.75rem"

# Regular and bold cut from static/fonts/bricolage-grotesque.woff2: the PDF and matplotlib can't read
# a variable web font.
FONT = "Bricolage Grotesque"
_FONTS = Path(__file__).resolve().parents[1] / "static" / "fonts"
FONT_FILES = {
    "": _FONTS / "bricolage-grotesque-400.ttf",
    "B": _FONTS / "bricolage-grotesque-700.ttf",
}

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
button[kind^="primary"]:where(:not(:disabled)):hover {{
  background: {FIELD}; border-color: {FIELD};
}}

/* logged in: an evergreen sidebar (its colours are in config.toml) beside white pages */
[data-testid="stMainBlockContainer"] {{ padding-top: 3.5rem; }}
[data-testid="stSidebar"] .cw-brand {{ font-size: 1.7rem; }}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] :is(p, a) {{
  color: {ON_FIELD_SOFT}; overflow-wrap: anywhere;
}}
/* the sidebar holds the brand, so show it beside the arrow while the sidebar is collapsed */
[data-testid="stHeader"] :has(> [data-testid="stExpandSidebarButton"])::after {{
  content: "Conifer"; align-self: center; margin-left: 0.6rem; white-space: nowrap;
  font-weight: 700; font-size: 1.45rem; line-height: 1; letter-spacing: -0.03em; color: {GREEN_DARK};
}}
.stApp:has(.st-key-present) [data-testid="stHeader"] :has(> [data-testid="stExpandSidebarButton"])::after {{
  content: none;
}}
.st-key-login_cookie {{ display: none; }}  /* only a script: conifer_harness/logins.py */
/* the filled button marks the current section */
.st-key-nav button {{ padding: 0.5rem 0.8rem; border-radius: 10px; }}
.st-key-nav button, .st-key-nav button div {{ justify-content: flex-start; text-align: left; }}
.st-key-nav button[kind="tertiary"]:hover {{ background: rgba(243, 248, 241, 0.1); }}
.st-key-nav button[kind="primary"] :is(p, [data-testid="stIconMaterial"]) {{
  color: {FIELD}; font-weight: 600;
}}
.st-key-nav button[kind="primary"]:hover {{ background: {LIME}; border-color: {LIME}; }}
[data-testid="stSidebar"] button:focus-visible {{ outline: 3px solid {ON_FIELD}; outline-offset: 2px; }}
[class*="st-key-row_"] {{ padding: 0.8rem 1.1rem; }}
/* the account sits at the foot of the sidebar */
@media (min-width: 769px) {{
  [data-testid="stSidebar"][data-collapsed="false"] {{ width: 248px !important; }}
}}
[data-testid="stSidebarContent"] {{ display: flex; flex-direction: column; }}
[data-testid="stSidebarUserContent"] {{ padding-bottom: 1rem; }}
[data-testid="stSidebarUserContent"],
[data-testid="stSidebarUserContent"] > div,
[data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] {{
  flex: 1; display: flex; flex-direction: column;
}}
[data-testid="stSidebar"] [data-testid="stLayoutWrapper"]:has(> .st-key-account) {{ margin-top: auto; }}
.st-key-account {{ border-top: 1px solid rgba(213, 229, 219, 0.3); padding-top: 1rem; }}

/* clients: the list, with each nickname above its age, beside a preview of the chosen one */
.st-key-client_list {{ max-height: 65vh; overflow-y: auto; flex-wrap: nowrap; padding: 4px; }}
.st-key-client_list button {{ padding: 0.55rem 0.9rem; border-radius: 10px; }}
.st-key-client_list button, .st-key-client_list button div {{
  justify-content: flex-start; text-align: left;
}}
.st-key-client_list button p {{ font-size: 0.88rem; line-height: 1.35; color: {MUTED}; }}
.st-key-client_list button strong {{ display: block; font-size: 1.05rem; font-weight: 600; color: {TEXT}; }}
.st-key-client_list button[kind="tertiary"]:hover {{ background: {PANEL}; }}
.st-key-client_list button[kind="primary"], .st-key-client_list button[kind="primary"]:hover {{
  background: #DDEBE2; border-color: #DDEBE2;
}}
.st-key-preview {{ padding: 1.5rem; }}
.st-key-preview h2 {{ padding-top: 0; font-size: 1.9rem; }}
.st-key-preview h3 {{ font-size: 1.2rem; padding-bottom: 0; }}
.st-key-earlier button p {{ color: {GREEN_DARK}; text-decoration: underline; text-underline-offset: 3px; }}
/* narrower windows: the preview goes below a shorter list */
@media (max-width: 1000px) {{
  [data-testid="stColumn"]:has(.st-key-client_list, .st-key-preview) {{ min-width: 100%; }}
  .st-key-client_list {{ max-height: 40vh; }}
}}
.cw-bars {{ display: grid; gap: 0.7rem; }}
.cw-bars > div {{
  display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 4fr) 3.6rem;
  gap: 0.9rem; align-items: center;
}}
.cw-bars i {{ display: block; height: 10px; border-radius: 5px; background: {RULE}; }}
.cw-bars i > i {{ background: {GREEN}; }}
.cw-bars b {{ text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }}

/* the clean view for showing a client: larger type, no sidebar */
.stApp:has(.st-key-present) :is([data-testid="stSidebar"], [data-testid="stExpandSidebarButton"]) {{
  display: none;
}}
.st-key-present {{ max-width: 1280px; margin: 0 auto; }}
.st-key-present [data-testid="stMarkdownContainer"] {{ font-size: 1.15rem; }}
.stApp:has(.st-key-present) [data-testid="stMainBlockContainer"] {{ padding-top: 2rem; }}
.st-key-present h1 {{ font-size: clamp(1.8rem, 3.2vw, 2.6rem); }}
.st-key-present h3 {{ font-size: 1.25rem; padding-bottom: 0.7rem; }}
.cw-outcomes {{
  background: {FIELD}; color: {ON_FIELD}; border-radius: 20px; padding: clamp(1.2rem, 3vw, 2.2rem);
  margin-bottom: 1rem;
}}
.cw-outcomes :is(h2, h3) {{
  color: {ON_FIELD_SOFT}; font-weight: 400; letter-spacing: 0; padding: 0 !important;
}}
.cw-outcomes h2 {{ font-size: 1.15rem; }}
.st-key-present .cw-outcomes h3 {{
  color: {ON_FIELD}; font-weight: 600; margin-top: 1.2rem; padding-top: 1rem !important;
  border-top: 1px solid rgba(213, 229, 219, 0.3);
}}
.cw-outcomes .cw-mark-a {{ background: {LIME}; }}
.cw-outcomes .cw-mark-b {{ background: #9DB8F2; }}
.cw-outcomes > div {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(45%, 200px), 1fr));
  gap: 1rem 1.5rem; margin-top: 0.9rem;
}}
.cw-outcomes p {{ margin: 0; }}
.cw-outcomes span {{ font-size: 1rem; color: {ON_FIELD_SOFT}; }}
.cw-outcomes p b {{
  display: block; font-size: clamp(2rem, 4vw, 3.2rem); line-height: 1.1; letter-spacing: -0.04em;
}}
.cw-outcomes p:first-child b {{ color: {LIME}; }}
.st-key-present_holds_1 .cw-bars i > i {{ background: {BLUE}; }}
.cw-scores {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 1.2rem 2.5rem;
  margin-bottom: 1rem;
}}
.cw-scores small {{ display: block; color: {MUTED}; font-size: 0.95rem; line-height: 1.4; }}
.cw-scores .row {{ display: flex; align-items: center; gap: 0.9rem; margin: 0.3rem 0; }}
.cw-scores .row span {{ width: 4.5rem; font-size: 0.95rem; }}
.cw-scores .row b {{ width: 2rem; text-align: right; font-variant-numeric: tabular-nums; }}
.cw-scores i {{ display: block; flex: 1; height: 10px; border-radius: 5px; background: {RULE}; }}
.cw-scores i > i {{ background: {GREEN}; }}
.cw-scores i > i.b {{ background: {BLUE}; }}

/* login: the whole window in evergreen with conifers along its foot, and the form on a white card */
.stApp:has(.st-key-login) {{
  background: {FIELD} url("app/static/login-forest.svg") no-repeat center bottom / max(100%, 1300px) auto;
}}
.stApp:has(.st-key-login) [data-testid="stHeader"] {{ background: transparent; pointer-events: none; }}
[data-testid="stMainBlockContainer"]:has(.st-key-login) {{ padding-top: 0; }}
.st-key-login {{ max-width: 1160px; margin: -1rem auto 0; padding-top: {TOP_BAR}; }}
.st-key-login_masthead .cw-brand {{ color: {ON_FIELD}; margin-bottom: 1rem; }}
.st-key-back button, .st-key-back button p {{ color: {ON_FIELD}; }}
.st-key-back button:hover p {{ color: {LIME}; }}
.st-key-back button:focus-visible {{ outline: 3px solid {LIME}; outline-offset: 3px; }}
.st-key-login_card {{
  width: 100%; max-width: 420px; margin: clamp(1.5rem, 10vh, 6rem) auto 2rem; padding: 2rem;
  background: #FFFFFF; border-radius: 24px;
}}
.st-key-login_card h2 {{ font-size: 2.4rem; line-height: 1.05; padding: 0 0 1rem; }}
/* no "Press Enter to submit form" inside the boxes; Enter still works */
.st-key-login_card [data-testid="InputInstructions"] {{ display: none; }}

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
.st-key-hero {{ padding: {TOP_BAR} 0 1.6rem; gap: 0; }}
.st-key-hero [data-testid="stHeaderActionElements"] {{ display: none; }}  /* no link icon by headings */
.st-key-open_login button, .st-key-open_login button p {{ color: {ON_FIELD}; }}
/* sized by the window's height too, so the buttons are on the first screen of a laptop */
.cw-hero {{
  font-size: clamp(2.8rem, min(5vw, 10vh), 4.7rem) !important; line-height: 0.97 !important;
  font-weight: 700 !important; letter-spacing: -0.05em !important; color: {ON_FIELD};
  padding: 0 !important; margin: 0 !important;
}}
.cw-question {{
  letter-spacing: -0.035em !important; line-height: 1.08 !important;
  margin: 0 !important; padding: 0 !important;
}}
.cw-question {{
  font-size: clamp(1.6rem, 2.3vw, 2.05rem) !important; color: {LIME} !important;
  padding-top: clamp(0.8rem, 2.6vh, 1.5rem) !important;
}}
.st-key-masthead .cw-brand {{ margin-bottom: 1rem; }}
.cw-lede {{ font-size: 1.15rem !important; line-height: 1.45; color: {ON_FIELD_SOFT}; padding-top: 0.7rem;
  text-wrap: balance;
}}
.st-key-hero_cols {{ padding: clamp(1rem, 6vh, 4rem) 0 clamp(0.5rem, 3vh, 2rem); }}
.st-key-hero_buttons {{ padding-top: 1.3rem; }}
.st-key-request_hero button {{ padding: 0.75rem 1.7rem; }}
.st-key-sample_hero button {{ padding: 0.75rem 0; }}
.st-key-request_hero button p, .st-key-sample_hero button p {{ font-size: 1.08rem; font-weight: 600; }}
.st-key-request_hero button, .st-key-sec_request button[kind$="ormSubmit"] {{
  background: {LIME}; border-color: {LIME}; color: {FIELD};
}}
.st-key-request_hero button:hover, .st-key-sec_request button[kind$="ormSubmit"]:hover {{
  background: #DDF98A; border-color: #DDF98A; color: {FIELD};
}}
.st-key-sample_hero button, .st-key-sample_hero button p {{ color: {ON_FIELD}; }}
.st-key-sample_hero button:hover p {{ color: {LIME}; }}
.st-key-hero button:focus-visible, .st-key-sec_request button:focus-visible {{
  outline: 3px solid {LIME}; outline-offset: 3px;
}}

/* the falling together drawing, with a callout above the domino that stands and one below those that fall */
.cw-art {{ position: relative; width: min(100%, 84vh); aspect-ratio: 14 / 11; }}
.cw-art img {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
.cw-end {{
  position: absolute; white-space: nowrap; line-height: 1;
  font-size: 1.25rem; font-weight: 600; letter-spacing: -0.02em;
}}
.cw-holds {{ right: 1.5%; bottom: 83%; color: {LIME}; }}
.cw-falls {{ left: 0; top: 92%; color: {CORAL}; }}

/* white sections, with two on a pale tint that runs to the window's edges */
[class*="st-key-sec_"] {{ padding: 5rem 0; }}
.st-key-sec_steps, .st-key-sec_team {{ position: relative; isolation: isolate; }}
.st-key-sec_steps::before, .st-key-sec_team::before {{
  content: ""; position: absolute; z-index: -2; top: 0; bottom: 0; left: 50%; width: 100vw;
  transform: translateX(-50%); background: {PANEL};
}}
[class*="st-key-sec_"] h2 {{ font-size: clamp(2rem, 4.4vw, 3.2rem); line-height: 1.02; padding: 0 0 0.6rem; }}
.cw-read {{ font-size: 1.15rem; line-height: 1.55; color: {MUTED}; max-width: 38em; }}
.st-key-panel {{ background: {PANEL}; border-radius: 24px; padding: 1.5rem; margin-top: 1rem; }}
.st-key-panel_controls, .st-key-panel_chart {{ background: #FFFFFF; border-radius: 16px; padding: 1.4rem; }}
[class*="st-key-mixrow_"] {{ flex-wrap: nowrap; gap: 0.4rem; }}
[class*="st-key-mixrow_"] > :first-child {{ min-width: 0; }}
/* the remove button shows only its cross, but still says which holding to a screen reader */
[class*="st-key-mix_remove_"] button [data-testid="stMarkdownContainer"] {{
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
}}
.cw-skel {{
  display: grid; grid-template-columns: 4fr 7fr; align-items: start; gap: 1rem;
  margin-top: 1rem; padding: 1.5rem;
  background: {PANEL}; border-radius: 24px;
}}
.cw-skel > div {{
  display: flex; flex-direction: column; gap: 1rem; padding: 1.4rem; background: #FFFFFF; border-radius: 16px;
}}
.cw-skel p {{ margin: 0; color: {MUTED}; }}
.cw-skel i {{
  display: block; height: 2.5rem; background: {RULE}; border-radius: 8px;
  animation: cw-pulse 1.6s ease-in-out infinite;
}}
.cw-skel .figs {{ display: flex; gap: 2.2rem; margin: 0.5rem 0; }}
.cw-skel .figs i {{ width: 5.5rem; height: 3.5rem; }}
.cw-skel i.chart {{ height: 330px; }}
.cw-skel i.line {{ width: 60%; height: 1.2rem; }}
@keyframes cw-pulse {{ 50% {{ opacity: 0.45; }} }}
.cw-figs {{ margin: 0.5rem 0; display: flex; flex-wrap: wrap; gap: 0.6rem 2.2rem; }}
.cw-figs span {{ display: block; font-size: 0.88rem; color: {MUTED}; }}
.cw-figs b {{ font-size: 2rem; line-height: 1.1; letter-spacing: -0.04em; }}
.cw-figs em {{ display: block; font-size: 0.88rem; font-style: normal; color: {MUTED}; }}
.st-key-pdf_page img {{ border-radius: 6px; box-shadow: 0 12px 40px rgba(12, 59, 44, 0.18); }}
.st-key-pdf_page {{ background: {PANEL}; border-radius: 24px; padding: clamp(1rem, 4vw, 3rem); }}
.cw-names {{ font-size: 1.6rem !important; font-weight: 600; letter-spacing: -0.03em; color: {GREEN}; }}
.cw-lines {{ white-space: pre-line; line-height: 1.25 !important; }}  /* keeps the text's own line breaks */
.st-key-sec_steps h3 {{ padding: 0.6rem 0 0.4rem; }}
.cw-step b.n {{ display: block; margin-top: 1rem; font-size: 3.4rem; line-height: 1;
  letter-spacing: -0.05em; color: {GREEN};
}}

/* request section: the form on evergreen, with a low line of conifers below the footer */
.st-key-sec_request {{ padding-bottom: max(10rem, 11vw); }}
.st-key-sec_request::before {{
  background: {FIELD} url("app/static/treeline.svg") no-repeat right bottom / max(100%, 1300px) auto;
}}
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

/* narrower windows: the words and buttons, then the chart below them */
@media (max-width: 960px) {{ .st-key-hero_cols [data-testid="stColumn"] {{ min-width: 100%; }} }}
@media (max-width: 640px) {{
  .stApp:has(.st-key-login) {{ background-position: 88% bottom; }}  /* keeps the lime tree in view */
  .st-key-hero {{ padding-bottom: 1.5rem; }}
  .cw-end {{ font-size: 1.05rem; }}
  [class*="st-key-sec_"] {{ padding: 3.2rem 0; }}
  .st-key-sec_request {{ padding-bottom: 10rem; }}
  .st-key-panel {{ padding: 0.7rem; }}
  .cw-skel {{ grid-template-columns: 1fr; padding: 0.7rem; }}
  .cw-skel > div {{ padding: 1rem; }}
  .cw-skel .figs {{ gap: 1rem; }}
  .st-key-panel_controls, .st-key-panel_chart {{ padding: 1rem; }}
}}
@media (prefers-reduced-motion: reduce) {{
  * {{ transition: none !important; }}
  .cw-skel i {{ animation: none; }}
}}

/* report tables: metric names link to their meaning; A and B columns have their own tint */
.cw-table-wrap {{ overflow-x: auto; margin: 0 0 1rem; }}
.cw-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; }}
.cw-table th, .cw-table td {{
  padding: 7px 12px; border-bottom: 1px solid {RULE}; text-align: left; white-space: nowrap;
}}
.cw-table .cw-num {{ text-align: right; font-variant-numeric: tabular-nums; }}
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
.cw-glance-row {{ line-height: 1.9; padding-bottom: 0.9rem; }}

/* report summary: the verdict, then a card for each finding with its figures lined up on the right */
.cw-verdict {{ background: {PANEL}; border-radius: 12px; padding: 1.2rem 1.4rem; margin-bottom: 1rem; }}
.cw-verdict-head {{ display: block; font-size: 1.45rem; line-height: 1.2; letter-spacing: -0.025em; }}
.cw-findings {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 1rem;
  margin-bottom: 1rem;
}}
.cw-finding {{ border: 1px solid {RULE}; border-radius: 12px; padding: 1rem 1.2rem; }}
.cw-finding-head {{ display: block; font-size: 1.08rem; letter-spacing: -0.015em; }}
:is(.cw-verdict, .cw-finding) ul {{ list-style: none; margin: 0.6rem 0; padding: 0; }}
:is(.cw-verdict, .cw-finding) li {{ display: flex; align-items: baseline; margin: 0.35rem 0; padding: 0; }}
:is(.cw-verdict, .cw-finding) li .cw-mark {{ flex: none; }}
:is(.cw-verdict, .cw-finding) small {{ color: {MUTED}; font-size: 0.85rem; }}
.cw-finding li b {{
  margin-left: auto; padding-left: 1.2rem; white-space: nowrap; font-variant-numeric: tabular-nums;
}}
.cw-verdict p {{ margin: 0.6rem 0; }}
/* one portfolio's key figures, as tall as the chart beside them */
.cw-keys {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem; }}
.cw-keys > div {{
  background: {PANEL}; border-radius: 12px; padding: 1rem;
  display: flex; flex-direction: column; justify-content: center;
}}
.cw-keys b {{ font-size: 1.7rem; line-height: 1.25; font-weight: 700; letter-spacing: -0.03em; }}
@media (min-width: 769px) {{ .cw-keys {{ min-height: 420px; }} }}
</style>
"""


def paragraph(text: str, css_class: str, tag: str = "p") -> str:
    return f'<{tag} class="{css_class}">{html.escape(text)}</{tag}>'


BRAND = '<div class="cw-brand">Conifer</div>'


def figures(items: list[tuple[str, str]], before: list[str] | None = None) -> str:
    """Labelled figures, each with what it was before when that is given."""
    was = [f"<em>was {html.escape(b)}</em>" for b in before] if before else [""] * len(items)
    cells = "".join(
        f"<div><span>{html.escape(k)}</span><b>{html.escape(v)}</b>{w}</div>"
        for (k, v), w in zip(items, was, strict=True)
    )
    return f'<div class="cw-figs">{cells}</div>'


def bars(items: list[tuple[str, float, str]], full: float | None = None) -> str:
    """Named bars, longest first, each with its figure: (name, size, figure). full: the size that fills
    a bar, when that isn't the longest."""
    longest = full or max(size for _, size, _ in items)
    rows = "".join(
        f'<div><span>{html.escape(name)}</span><i aria-hidden="true">'
        f'<i style="width:{size / longest:.1%}"></i></i><b>{html.escape(figure)}</b></div>'
        for name, size, figure in items
    )
    return f'<div class="cw-bars">{rows}</div>'


def panel_skeleton(message: str, rows: int) -> str:
    """Grey blocks in the shape of the try-it-yourself panel, shown until its prices are read."""
    figs = f'<div class="figs" aria-hidden="true">{"<i></i>" * 3}</div>'
    line = '<i class="line" aria-hidden="true"></i>'
    controls = '<i aria-hidden="true"></i>' * (rows + 2)  # the holdings, "Add a holding", "Start again"
    return (
        f'<div class="cw-skel"><div><p role="status">{html.escape(message)}</p>{controls}</div>'
        f'<div>{figs}<i class="chart" aria-hidden="true"></i>{line}{figs}{line}</div></div>'
    )


def step(n: int, title: str, text: str) -> str:
    return (
        f'<div class="cw-step"><b class="n">{n}</b><h3>{html.escape(title)}</h3>'
        f'<p class="cw-read">{html.escape(text)}</p></div>'
    )
