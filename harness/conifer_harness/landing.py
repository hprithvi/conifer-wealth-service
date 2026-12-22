"""Words and the dummy portfolio for the logged-out landing page.

Every privacy statement here must stay literally true: it is checked against the schema by
tests/test_landing.py.
"""

from __future__ import annotations

SAMPLE_SEED = 20261222  # the sample report always shows the same simulated futures
SAMPLE_LABEL = "Sample portfolio (dummy - not a real client)"
SAMPLE_CLIENT = "Sample client (dummy)"
SAMPLE_PORTFOLIO = {
    "INF879O01027": 0.30,  # Parag Parikh Flexi Cap Fund - Direct Growth
    "INF109K016L0": 0.25,  # ICICI Prudential Large Cap Fund - Direct Growth
    "INF200K01T51": 0.15,  # SBI Small Cap Fund - Direct Growth
    "INF179KC1981": 0.15,  # HDFC Gold ETF
    "INE040A01034": 0.15,  # HDFC Bank Limited
}

HEADLINE = "Mutual funds, ETFs and stocks analysed together, in one place."
TAGLINE = (
    "See how a whole portfolio really behaves: how its holdings move together, and what could happen next."
)

# (icon, title, one line, page to open after login, button)
PLUGS = [
    (":material/fact_check:", "Check your current portfolio",
     "Upload a CAS: see how diversified it really is and what the next 3-12 months could bring.",
     "Read a CAS", "Check a portfolio"),
    (":material/science:", "Playground",
     "Build model portfolios and compare them with a client's, side by side.",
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
     "10,000 simulations: bottom 5% to top 5% over 3, 6 and 12 months, with a fan chart of paths."),
    (":material/compare_arrows:", "Model vs current",
     "Build a model portfolio and compare it with a client's, with the better figures highlighted."),
    (":material/picture_as_pdf:", "On screen, then PDF",
     "Every report shows on screen first, then downloads as a PDF with a one-line meaning per measure."),
]  # fmt: skip

WORKFLOW = [
    (":material/upload_file:", "Upload CAS"),
    (":material/checklist:", "Confirm holdings"),
    (":material/insights:", "See the report"),
    (":material/compare_arrows:", "Compare with a model"),
    (":material/download:", "Download PDF"),
]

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
