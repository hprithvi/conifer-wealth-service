"""Words and the dummy portfolio for the logged-out landing page, written for investors who choose
their own investments.

Every privacy statement here must stay literally true: it is checked against the schema by
tests/test_landing.py.
"""

from __future__ import annotations

from typing import NamedTuple

from conifer_harness.findings import Finding, Line

SAMPLE_SEED = 20261222  # fixes both the random portfolio and its simulated futures
SAMPLE_TITLE = "Sample portfolio (randomly generated)"
SAMPLE_NOTE = "This portfolio is randomly generated for illustration. It is not a recommendation."

# Instruments with full price history from 2023 to today, by kind. The sample portfolio is drawn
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


def sample_portfolio(seed: int = SAMPLE_SEED) -> dict[str, float]:
    import numpy as np

    return random_portfolio(np.random.default_rng(seed))


HEADLINE = "Ten good investments can still fall together."

QUESTION = "You pick your own investments. See how they work together."  # under the headline

HERO_SUPPORT = (
    "For self-directed investors who already know their way around mutual funds, ETFs and stocks. Upload "
    "your statement to see which holdings move together and which held your returns back."
)
NOT_ADVICE = "Data and analysis only. No advice, no product recommendations."


MIX_TITLE = "What does each holding really add?"
MIX_TEXT = (
    "Take out the gold, swap a stock or add a pharma one. See how the range of possible outcomes and "
    "the diversification scores respond."
)
MIX_LOADING = "Loading prices…"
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

INSIGHTS_TITLE = "What you'll know about your portfolio"
INSIGHTS = [
    (
        "Which holdings are really the same bet",
        "Every pair that moves closely together, with how closely and how much of your money is in it.",
    ),
    (
        "What held your returns back",
        "Each holding's effect on the portfolio's return, over 12 months and up to three years.",
    ),
    (
        "How wide the range of outcomes is",
        "A bad case, a middle case and a good case from 10,000 simulations, not a single guess.",
    ),
]
INSIGHTS_CLOSE = "What you do about it is up to you."

# A made-up example of the report's first cards, with the made-up names from the list above.
EXAMPLE = [
    Finding(
        "2 pairs move closely together",
        [
            Line("Usual Suspects and Top Fifty Buzz, 45% of the portfolio together", "0.96"),
            Line("Usual Suspects and Patient Owl, 40% of the portfolio together", "0.88"),
        ],
        "Correlation: 1 means always together.",
        1.0,
    ),
    Finding(
        "What held returns back over the last 12 months",
        [
            Line("Small Fry, 20% of the portfolio, lost 8.0%", "-3.6 pts"),
            Line("Tea & Coffee Services, 10% of the portfolio, lost 5.0%", "-1.5 pts"),
        ],
        "The portfolio returned +10.0% over the last 12 months.",
        1.0,
    ),
]
EXAMPLE_CAPTION = "An example with made-up holdings and figures."

STEPS_TITLE = "From holdings to insight in three steps"
STEPS = [
    ("Upload your statement", "CAMS+KFintech for mutual funds, NSDL or CDSL for the demat account. A fund in "
     "both is counted once."),
    ("Confirm the holdings", "Check what was read, and leave out anything you don't want analysed."),
    ("See what stands out", "Start with what moves together and what held returns back, then go as deep "
     "as you like."),
]  # fmt: skip

ROLE_TITLE = "The decisions stay with you"
ROLE_LEAD = "You make the calls, we bring the data."
ROLE_TEXT = (
    "Conifer is a data and analysis tool for people who are comfortable reading a fund factsheet and making "
    "up their own minds. We don't give investment advice, recommend products, manage money or take "
    "orders. If you want someone to tell you what to buy, a SEBI-registered investment adviser is the "
    "right person to ask."
)
ROLE_LEARN = "Read before you try it:"

PRIVACY_TITLE = "Your statement stays private"
PRIVACY_TEXT = (
    "From the statement you upload, we keep only each holding's ISIN and its percentage allocation, and "
    "only if you save. Never the actual amount. The CAS itself is never stored."
)

TEAM_TITLE = "Who's behind Conifer"
TEAM_NAMES = "Prithvi and Suman"
TEAM_TEXT = (
    "We work across finance and tech, and we want people who manage their own money to have clear data to do "
    "it with. This is an early version. We'd like to hear what helps you understand your portfolio, and "
    "what doesn't."
)

REQUEST_TITLE = "Request access"
REQUEST_HEADING = "Try it on your own portfolio"
REQUEST_INTRO = (
    "Conifer is open by invitation while we test it. Tell us where to reach you and we'll be in touch."
)
REQUEST_STORED = (
    "We store your email, role, note and which link brought you here, to reply to you and to see "
    "who finds Conifer useful. Kept for 12 months."
)
REQUEST_DONE = "Thank you. Your request is in, and we'll reply by email."

PRIVACY_SUMMARY = (
    "Conifer never stores your name, PAN or any other personal detail beyond your login email. For each "
    "holding it keeps only which fund or stock it is and its percentage weight. That doesn't say how much "
    "money you have. Statements are read in memory while you wait, and nothing from the CAS file itself is "
    "ever saved."
)

PRIVACY_STORED = [
    "Your login email address (to send your login code).",
    "One portfolio, if you save it: its name, which is the statement's date, and the date you saved it. "
    "Saving a new statement replaces it.",
    "Models you build to compare with it. The app and the database both refuse a name that looks like a "
    "PAN, email address or phone number.",
    "For each holding: only its ISIN (the fund or stock identifier) and its percentage weight.",
    "For each report you run on a saved portfolio: the settings used (horizon, number of simulations, seed, "
    "dates of price history), so the numbers can be reproduced.",
]

PRIVACY_NOT_STORED = [
    "The CAS PDF file and its password: read in memory while the statement is parsed, then gone. "
    "Neither is written to disk, the database or any log.",
    "Your name, PAN, address, phone number, folio numbers, demat account numbers, units held or rupee "
    "values from the statement.",
    "Anything about holdings you choose to leave out.",
]

PRIVACY_REQUESTS = [
    "If you request access: your email address, what describes you, optional note, the page version you "
    "saw and the campaign tags in the link you used. They are cleared after 12 months, or sooner if you ask.",
    "Visits to this page are counted by campaign: the page version, campaign tags, what was opened and "
    "when. Conifer doesn't record your IP address or anything that identifies you in these counts.",
]

PRIVACY_OTHER = [
    "You can only see, change or delete your own portfolio and models; the database enforces this for "
    "every request. You can delete your portfolio at any time.",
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
            "Enter your **registered email address**. PAN is optional.",
            "**Set a password** of your choice. You'll type it here to open the statement.",
            "Click **Submit**. The PDF arrives by email, usually within minutes.",
        ],
    ),
    "Shares, ETFs and funds in demat: NSDL CAS": (
        "https://nsdlcas.nsdl.com/",
        [
            "NSDL and CDSL email a CAS every month to investors with a demat account that had "
            "activity; the latest one is usually in your inbox.",
            "To request one, open NSDL's CAS site (link below) and follow the steps for your PAN.",
            "The PDF password is your PAN in capitals (for some statements, PAN plus "
            "date of birth; the email says which).",
        ],
    ),
    "Shares, ETFs and funds in demat: CDSL CAS": (
        "https://www.cdslindia.com/CAS/LoginCAS.aspx",
        [
            "Open CDSL's CAS page (link below) and log in or register with your PAN.",
            "Download the latest consolidated statement.",
            "The PDF password is your PAN in capitals.",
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


FOOTER_SOURCES = "Based on end-of-day prices from AMFI and NSE."
FOOTER_RISK = "Outcomes are simulated from past prices and are not guaranteed."  # follows the disclaimer

CONTACT_EMAIL = "contact@coniferwealth.in"
