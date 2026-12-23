"""Words and the dummy portfolio for the logged-out landing page, in a version for each audience.

Every privacy statement here must stay literally true: it is checked against the schema by
tests/test_landing.py.
"""

from __future__ import annotations

from typing import NamedTuple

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


HEADLINE = "Ten good investments can still fall together."

# The line under the headline, for each audience. Keep every claim to what the app does today:
# reports carry no adviser or distributor branding.
LEDES = {
    "adviser": "See which of a client's holdings move together, what the next 12 months could look like, "
    "and how your model compares. Then use what you learn your own way.",
    "distributor": "See a client's funds, ETFs and stocks as one portfolio: how diversified it really is, "
    "and what the next 12 months could look like. Then use what you learn your own way.",
}

MIX_TITLE = "What does each holding really add?"
MIX_TEXT = (
    "Take out the gold, swap a stock or add a pharma one. See how the range of possible outcomes and "
    "the diversification scores respond."
)
MIX_MAX = 8


class MixHolding(NamedTuple):
    isin: str  # never sent to the page: it would give the real name away
    name: str
    kind: str

    @property
    def label(self) -> str:
        return f"{self.name} \u00b7 {self.kind}"


# What visitors can put in the try-it-yourself portfolio. The names are made up, so the page never
# names, recommends or criticises a real product. Keep them good-humoured.
MIX_HOLDINGS = [
    MixHolding("INE040A01034", "Big Blue Bank", "Bank stock"),
    MixHolding("INF109K016L0", "Usual Suspects", "Large cap fund"),
    MixHolding("INF200K01T51", "Small Fry", "Small cap fund"),
    MixHolding("INF247L01AH0", "Uncle Sam 500", "US index fund"),
    MixHolding("INF179KC1981", "Grandma's Locker", "Gold ETF"),
    MixHolding("INE002A01018", "Dependable Industries", "Conglomerate"),
    MixHolding("INE009A01021", "Infinite Systems", "IT stock"),
    MixHolding("INE467B01029", "Tea & Coffee Services", "IT stock"),
    MixHolding("INE044A01036", "Sunny Side Up", "Pharma stock"),
    MixHolding("INE030A01027", "Soap Opera", "FMCG stock"),
    MixHolding("INE585B01010", "Small Car, Big Family", "Auto stock"),
    MixHolding("INE213A01029", "Drill Sergeant", "Energy stock"),
    MixHolding("INE397D01024", "Can You Hear Me", "Telecom stock"),
    MixHolding("INE280A01028", "Watches & Bangles", "Jewellery stock"),
    MixHolding("INF879O01027", "Patient Owl", "Flexi cap fund"),
    MixHolding("INF740KA1MG9", "Almost Famous 50", "Index fund"),
    MixHolding("INF277K019Y3", "Bit of Everything", "Multi asset fund"),
    MixHolding("INF204KB14I2", "Top Fifty Buzz", "Index ETF"),
]
MIX_START = (0, 1, 2, 3, 4)  # positions in MIX_HOLDINGS

INSIGHTS_TITLE = "What you'll know about the portfolio"
INSIGHTS = [
    (
        "Which holdings are really the same bet",
        "See what moves together, with three diversification scores from 0 to 100.",
    ),
    (
        "How wide the range of outcomes is",
        "Bottom 10%, median and top 10% over 6 and 12 months, not a single guess.",
    ),
    (
        "What your model would change",
        "Both portfolios on the same prices and dates, with the better figures marked.",
    ),
]
INSIGHTS_CLOSE = "The report is yours. Share it, talk it through, or keep it for your own prep."
REPORT_CAPTION = "Page 1 of a sample of your report. Both portfolios are randomly generated."

STEPS_TITLE = "From holdings to insight in three steps"
STEPS = [
    ("Upload the statements", "CAMS+KFintech for mutual funds, NSDL or CDSL for the demat account. A fund in "
     "both is counted once."),
    ("Confirm the holdings", "Check what was read, and leave out anything you don't want analysed."),
    ("See what stands out", "Look at the portfolio on its own, or next to a model you've built."),
]  # fmt: skip

PRIVACY_TITLE = "We never store the CAS"
PRIVACY_TEXT = (
    "No names, PAN, folio numbers or rupee values. If you save a portfolio, we keep each holding's ISIN "
    "and its percentage weight, under a nickname you choose for the client."
)

TEAM_TITLE = "Who's behind Conifer"
TEAM_NAMES = "Prithvi and Suman"
TEAM_TEXT = (
    "We're building Conifer and testing it with a small group. We'd like to hear from advisers and "
    "distributors about what helps in a client conversation, and what doesn't."
)

REQUEST_TITLE = "Request access"
REQUEST_HEADING = "Try it on one real client"
REQUEST_INTRO = (
    "Conifer is open by invitation while we test it. Tell us where to reach you and we'll be in touch."
)
REQUEST_STORED = (
    "We store your email, role, note and which email link brought you here, to reply to you and to see "
    "who finds Conifer useful. Kept for 12 months."
)
REQUEST_DONE = "Thank you. Your request is in, and we'll reply by email."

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

PRIVACY_REQUESTS = [
    "If you request access: your email address, role, optional note, the page version you saw and the "
    "campaign tags in the link you used. They are cleared after 12 months, or sooner if you ask.",
    "Visits to this page are counted by campaign: the page version, campaign tags, what was opened and "
    "when. Conifer doesn't record your IP address or anything that identifies you in these counts.",
]

PRIVACY_OTHER = [
    "Each adviser can only see, change or delete their own clients and portfolios; the database "
    "enforces this for every request.",
    "Reports and PDFs are built on request and not kept; downloading one saves it only on your device.",
    "Supabase, which hosts the database, keeps its own sign-in records (such as login times and IP "
    "addresses) for security. Streamlit, which hosts this page, keeps its own server logs.",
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
