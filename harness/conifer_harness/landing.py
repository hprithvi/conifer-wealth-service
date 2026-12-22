"""Words and the dummy portfolio for the logged-out landing page.

Every privacy statement here must stay literally true: it is checked against the schema by
tests/test_landing.py.
"""

from __future__ import annotations

SAMPLE_SEED = 20261222  # fixes both the random portfolios and their simulated futures
SAMPLE_CLIENT = "Sample client"
SAMPLE_LABELS = ("Portfolio A", "Portfolio B")  # series names in the sample's tables and charts
SAMPLE_TITLES = ("Client's (randomly generated)", "Model portfolio (randomly generated)")
SAMPLE_NOTE = "Both portfolios are randomly generated for illustration. They are not recommendations."

# Instruments with full price history from 2023 to today, by kind. The sample portfolios are drawn
# at random from these.
SAMPLE_POOL = {
    "fund": [
        "INF879O01027",  # Parag Parikh Flexi Cap - Direct Growth
        "INF109K016L0",  # ICICI Prudential Large Cap - Direct Growth
        "INF200K01T51",  # SBI Small Cap - Direct Growth
        "INF277K019Y3",  # Tata Multi Asset Allocation - Direct Growth
        "INF740KA1MG9",  # DSP Nifty Next 50 Index - Direct Growth
        "INF247L01AH0",  # Motilal Oswal S&P 500 Index - Regular Growth
        "INF846K01EW2",  # Axis ELSS Tax Saver - Direct Growth
        "INF194K01Y29",  # Bandhan ELSS Tax Saver - Direct Growth
    ],
    "etf": ["INF179KC1981", "INF204KB14I2"],  # HDFC Gold ETF, Nippon India Nifty BeES
    "stock": [
        "INE040A01034",
        "INE002A01018",
        "INE009A01021",
        "INE467B01029",
    ],  # HDFC Bank, Reliance, Infosys, TCS
}


def random_portfolio(rng, funds: int = 3, etfs: int = 1, stocks: int = 1) -> dict[str, float]:
    """Holdings drawn at random from SAMPLE_POOL, with random weights in whole percent (each at
    least 5%) adding up to 100%."""
    isins = [
        *rng.choice(SAMPLE_POOL["fund"], funds, replace=False),
        *rng.choice(SAMPLE_POOL["etf"], etfs, replace=False),
        *rng.choice(SAMPLE_POOL["stock"], stocks, replace=False),
    ]
    n = len(isins)
    raw = rng.dirichlet([1.5] * n) * (100 - 5 * n)
    pct = [5 + int(x) for x in raw]
    for k in sorted(range(n), key=lambda k: raw[k] - int(raw[k]), reverse=True)[: 100 - sum(pct)]:
        pct[k] += 1
    return {str(i): p / 100 for i, p in zip(isins, pct, strict=True)}


def sample_portfolios(seed: int = SAMPLE_SEED) -> tuple[dict[str, float], dict[str, float]]:
    import numpy as np

    rng = np.random.default_rng(seed)
    return random_portfolio(rng), random_portfolio(rng)


HEADLINE = "See your whole portfolio in one report: funds, ETFs and stocks together."
TAGLINE = (
    "See how a whole portfolio really behaves: how its holdings move together, and what could happen next."
)

# (icon, title, one line, page to open after login, button)
PLUGS = [
    (":material/fact_check:", "Get your portfolio's reality check",
     "Upload a Consolidated Account Statement (CAS): see how diversified it really is and what "
     "the next 6-12 months could bring.",
     "Read a CAS", "Check my portfolio"),
    (":material/science:", "Build a model portfolio",
     "No Consolidated Account Statement (CAS) needed: pick funds, ETFs and stocks, see the report, "
     "compare with a client's if you like.",
     "Model portfolio", "Open the playground"),
]  # fmt: skip

CHIPS = ["No names or PAN stored", "Funds, ETFs and stocks together", "10,000 simulated futures"]

HERO_TILES = [(":material/savings:", "Mutual funds"), (":material/candlestick_chart:", "ETFs"),
              (":material/show_chart:", "Stocks")]  # fmt: skip

WHY_SHORT = (
    "**A portfolio is not just the sum of its parts.** Two holdings that each swing a lot can swing "
    "far less together, when one tends to rise as the other falls. Conifer measures how your "
    "holdings move together, not just how each one does."
)

WHY = """
**A portfolio is not just the sum of its parts.**

Ten good funds can still make a fragile portfolio if they all rise and fall on the same days.
What drives long-term results is not only what each holding does on its own, but **how the
holdings move together**: whether some hold up, or even rise, on the days others fall.

Two portfolios with the same funds' average return can end up far apart: the one whose holdings
cushion each other falls less in bad years, recovers sooner and compounds from a higher base.
Conifer measures exactly that: how evenly money is spread, how independently the holdings move,
and how often they offset each other, then simulates thousands of possible futures from real
market history to show the range of outcomes, not a single guess.
"""

# (icon, title, one line) for the feature cards
FEATURES = [
    (":material/category:", "All in one place",
     "Mutual funds, ETFs and stocks analysed together, in one portfolio and one report."),
    (":material/description:", "Whole portfolio from statements",
     "CAMS+KFintech and NSDL/CDSL statements read together; holdings in both are counted once."),
    (":material/monitoring:", "The full risk picture",
     "Volatility, past return, largest past fall, Sharpe ratio and three diversification scores."),
    (":material/hub:", "How holdings move together",
     "A correlation matrix showing which holdings rise and fall together (up to 6 holdings)."),
    (":material/timeline:", "Possible futures",
     "10,000 simulations: bottom 10%, median and top 10% over 6 and 12 months, with a fan chart of paths."),
    (":material/compare_arrows:", "Model vs current",
     "Build a model portfolio and compare it with a client's, with the better figures highlighted."),
]  # fmt: skip

# Two independent ways in: "How it works" shows them side by side.
PATHS = [
    (":material/fact_check:", "Check a portfolio", [
        (":material/upload_file:", "Upload CAS"),
        (":material/checklist:", "Confirm holdings"),
        (":material/insights:", "See the report"),
        (":material/download:", "Download PDF"),
    ]),
    (":material/science:", "Build a model portfolio", [
        (":material/search:", "Pick funds, ETFs or stocks"),
        (":material/tune:", "Set weights and horizon"),
        (":material/insights:", "See the report"),
        (":material/compare_arrows:", "Compare with a saved portfolio (optional)"),
    ]),
]  # fmt: skip

CAS_FLOW = [
    (":material/savings:", "CAMS+KFintech CAS", "Mutual fund folios"),
    (":material/account_balance:", "NSDL or CDSL CAS", "Stocks, ETFs, funds in demat"),
    (":material/join:", "Upload both together", "One portfolio, nothing counted twice"),
]

SCORES = [
    (":material/pie_chart:", "Spread", "Is money spread evenly, or piled into a few holdings?"),
    (":material/call_split:", "Independence", "Do the holdings move differently from each other day to day?"),
    (":material/swap_vert:", "Offset", "On days some holdings fall, do others rise and cushion the fall?"),
]

PRIVACY_KEPT_SHORT = ["Your login email", "Client nickname", "Portfolio name",
                      "Each holding's ISIN and % weight", "Report settings (horizon, dates)"]  # fmt: skip
PRIVACY_NEVER_SHORT = ["The CAS PDF and its password", "Names, PAN, address, email, phone",
                       "Folio and demat account numbers", "Units held and rupee values"]  # fmt: skip

PRIVACY_SUMMARY = (
    "Conifer never stores a client's name, PAN or any other personal detail. For each holding it keeps "
    "only which fund or stock it is and its percentage weight - the same information as a model "
    "portfolio on a fund factsheet. On its own that says nothing about who the client is or how much "
    "money they have. Statements are read in memory while you wait, and nothing from the CAS file "
    "itself is ever saved."
)

PRIVACY_STORED = [
    "Your login email address (to send your login code).",
    "The nickname you give each client. Never a real name, PAN, email address or phone number: "
    "the app and the database both refuse a nickname that looks like one.",
    "Each saved portfolio's name (which also refuses a PAN, email address or phone number) and the "
    "date it was saved.",
    "For each holding: only its ISIN (the fund or stock identifier) and its percentage weight.",
    "For each report you run: the settings used (horizon, number of simulations, dates of price "
    "history), so the numbers can be reproduced.",
]

PRIVACY_NOT_STORED = [
    "The CAS PDF file and its password: read in memory while the statement is parsed, then gone. "
    "Neither is written to disk, the database or any log.",
    "Investor names, PAN, addresses, email addresses, phone numbers, folio numbers, demat account "
    "numbers, units held or rupee values from the statement.",
    "Anything about holdings you choose to leave out.",
]

PRIVACY_OTHER = [
    "Each adviser can only see, change or delete their own clients and portfolios; the database "
    "enforces this for every request.",
    "Reports and PDFs are built on request and not kept; downloading one saves it only on your device.",
    "Supabase, which hosts the database, keeps its own sign-in records (such as login times and IP "
    "addresses) for security.",
]

CAS_COVERAGE = (
    "**Which statements to use.** The CAMS+KFintech CAS covers **mutual funds only** (held as "
    "folios). The **NSDL or CDSL CAS** covers the demat account: **stocks and ETFs**, plus mutual "
    "fund units held in demat. For the full picture, **upload your CAMS+KFintech statement and your "
    "NSDL or CDSL statement together**: Conifer combines them into one portfolio, counting a fund "
    "that appears in both only once. Bonds and NPS are listed but left out of the analysis."
)

CAS_STEPS = {
    "Mutual funds: CAMS": (
        "https://www.camsonline.com/Investors/Statements",
        [
            "Go to camsonline.com, then **MF Investors** and **Statements** (link below).",
            "Select **CAS - CAMS+KFintech**. One statement covers funds serviced by both CAMS and "
            "KFintech, so there's no need to visit KFintech separately.",
            "Statement type: **Summary**. That's all Conifer needs: current holdings and values.",
            "As on: **today's date**.",
            "Folio listing: **Without zero balance folios**.",
            "Enter the investor's **registered email address**. PAN is optional.",
            "**Set a password** of your choice. You'll type it here to open the statement.",
            "Click **Submit**. The PDF arrives by email, usually within minutes.",
        ],
    ),
    "Shares, ETFs and funds in demat: NSDL CAS": (
        "https://nsdlcas.nsdl.com/",
        [
            "NSDL and CDSL email a CAS every month to investors with a demat account that had "
            "activity; the latest one is usually in the investor's inbox.",
            "To request one, open NSDL's CAS site (link below) and follow the steps for the investor's PAN.",
            "The PDF password is the investor's PAN in capitals (for some statements, PAN plus "
            "date of birth; the email says which).",
        ],
    ),
    "Shares, ETFs and funds in demat: CDSL CAS": (
        "https://www.cdslindia.com/CAS/LoginCAS.aspx",
        [
            "Open CDSL's CAS page (link below) and log in or register with the investor's PAN.",
            "Download the latest consolidated statement.",
            "The PDF password is the investor's PAN in capitals.",
        ],
    ),
}

# Screenshots shown under a section's steps, from harness/static/cas/.
CAS_IMAGES = {
    "Mutual funds: CAMS": [
        ("cams-1-statements.jpg", "On camsonline.com > Statements, select CAS - CAMS+KFintech.", 2),
        (
            "cams-2-form.jpg",
            "Choose Summary, today's date, without zero balance folios; enter the email and set a password.",
            8,
        ),
    ],
}


def footer_rows(repo_rate_text: str, first: str | None, last: str | None) -> list[tuple[str, str]]:
    rows = [
        (":material/casino:", "Monte Carlo by block bootstrap of real daily returns: 10,000 runs, a fixed "
         "seed per login."),
        (":material/percent:", f"Sharpe ratios use the {repo_rate_text} as the risk-free rate."),
    ]  # fmt: skip
    if first and last:
        rows.append((":material/database:", f"End-of-day prices from {first} to {last}: fund NAVs from "
                     "AMFI (via mfapi.in), stock and ETF closes from NSE."))  # fmt: skip
    return rows


CONTACT_EMAIL = "contact@coniferwealth.in"


def methodology(repo_rate_text: str) -> str:
    return (
        "**Methodology.** Possible futures come from a Monte Carlo simulation by block bootstrap: "
        "each of 10,000 simulated years is stitched together from blocks of 20 real consecutive "
        "trading days of the portfolio's past daily returns, so real crashes and the way holdings "
        "move together are kept. Each login uses one fixed seed, so the same prices always give the "
        f"same numbers. Sharpe ratios use the {repo_rate_text} as the risk-free rate."
    )


def data_sources(first: str, last: str) -> str:
    return (
        f"**Data sources.** End-of-day prices from {first} to {last}: mutual fund NAVs from AMFI "
        "(via mfapi.in), stock and ETF closing prices from NSE bhavcopies. Fund and stock details "
        "from the AMFI scheme list and the casparser ISIN master."
    )
