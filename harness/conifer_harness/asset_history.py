"""How Indian asset classes moved over ten calendar years, for the education-only page.

Figures are typed in from the published pages in SOURCES, so the page needs no price lookup, names no
product and never shows recent prices. SEBI asks for market prices used in education to be at least 30
days old (circular of 8 May 2026): keep to that when adding a year. tests/test_learn.py checks every
sentence below against the figures.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import prod

YEARS = tuple(range(2016, 2026))


@dataclass(frozen=True)
class Asset:
    name: str
    group: str
    tracks: str  # the series behind the figures
    about: str
    color: str
    returns: dict[int, float]  # percent, by calendar year
    fall: float  # largest month-end fall, percent
    fell: str  # when
    url: str

    @property
    def complete(self) -> bool:
        return set(self.returns) == set(YEARS)

    def growth(self) -> list[float]:
        """What 100 became at the end of each year, starting from 100."""
        out = [100.0]
        for y in YEARS:
            out.append(out[-1] * (1 + self.returns[y] / 100))
        return out

    def yearly(self) -> float:
        """Compound growth a year over the years there are, in percent."""
        return (prod(1 + r / 100 for r in self.returns.values()) ** (1 / len(self.returns)) - 1) * 100

    def best(self) -> tuple[int, float]:
        return max(self.returns.items(), key=lambda t: t[1])

    def worst(self) -> tuple[int, float]:
        return min(self.returns.items(), key=lambda t: t[1])


def _years(*values: float, start: int = 2016) -> dict[int, float]:
    return {start + n: v for n, v in enumerate(values)}


_TIP = "https://tipsheet.markets"
# The colours pass the colour-blindness checks as a set; keep the order.
ASSETS = [
    Asset(
        "Large caps", "Equity", "Nifty 50, total return",
        "Shares of India's biggest companies.", "#0F7B57",
        _years(4.4, 30.3, 4.6, 13.5, 16.1, 25.6, 5.7, 21.3, 10.1, 11.9),
        -29.1, "Dec 2019 to Mar 2020", f"{_TIP}/indices/nifty-50/",
    ),
    Asset(
        "Mid caps", "Equity", "Nifty Midcap 150, total return",
        "The 101st to 250th largest companies.", "#4A7BE8",
        _years(6.5, 55.7, -12.6, 0.6, 25.6, 48.2, 3.9, 44.6, 24.5, 6.0),
        -37.3, "Dec 2017 to Mar 2020", f"{_TIP}/indices/nifty-midcap-150/",
    ),
    Asset(
        "Small caps", "Equity", "Nifty Smallcap 250, total return",
        "The 251st to 500th largest companies.", "#C2478F",
        _years(1.4, 58.5, -26.1, -7.3, 26.5, 63.3, -2.6, 49.1, 27.2, -5.5),
        -54.6, "Dec 2017 to Mar 2020", f"{_TIP}/indices/nifty-smallcap-250/",
    ),
    Asset(
        "Gold", "Metals", "World Gold Council price in rupees",
        "Pays no interest or dividend. Its rupee price also moves with the dollar.", "#D08A00",
        _years(11.3, 5.1, 7.9, 22.9, 28.3, -4.4, 14.3, 16.3, 19.9, 76.4),
        -24.2, "Jan to Nov 2026", f"{_TIP}/assets/gold/",
    ),
    Asset(
        "Silver", "Metals", "Median Indian silver ETF, from AMFI NAVs",
        "Part precious metal, part industrial material. Swings more than gold.", "#8A9690",
        _years(3.2, 16.4, 158.8, start=2023),
        -53.8, "Jan to Nov 2026", f"{_TIP}/assets/silver/",
    ),
    Asset(
        "Government bonds", "Debt", "Nifty 10 yr Benchmark G-Sec, total return",
        "Lending to the government for ten years. Prices fall when interest rates rise.", "#5B4BB5",
        _years(15.0, 0.3, 6.1, 9.4, 8.8, 1.3, 0.4, 8.1, 9.6, 6.8),
        -5.7, "Aug 2017 to Feb 2018", f"{_TIP}/assets/gsec-10y/",
    ),
]  # fmt: skip

TITLE = "How assets have moved"
BANNER = (
    "**For education only.** This page describes the past. It isn't advice, a forecast or a suggestion to "
    "hold any of these, and it names no product."
)
INTRO = (
    "Think of a portfolio as a cricket team. Openers, spinners and a wicketkeeper earn their places in "
    "different matches, and no one is best in all of them. Asset classes work the same way. Here is how six "
    "of them did over ten calendar years, 2016 to 2025."
)

# (heading, text)
LESSONS = [
    (
        "The leader kept changing",
        "Government bonds led in 2016, small caps in 2017, 2021, 2023 and 2024, gold in 2018, 2019, 2020 and "
        "2022, and silver in 2025.",
    ),
    (
        "Smaller companies swung harder",
        "Large caps' calendar years ran from +4.4% to +30.3%. Small caps' ran from -26.1% to +63.3%.",
    ),
    (
        "Big gains were often followed by big falls",
        "Small caps gained 58.5% in 2017 and lost 26.1% in 2018. Gold rose 76.4% and silver 158.8% in 2025. "
        "Between January and November 2026, gold then fell 24.2% and silver 53.8%.",
    ),
    (
        "Falls take more than the same gain to undo",
        "Small caps fell 54.6% between December 2017 and March 2020. Getting back to level from there takes "
        "a gain of about 120%.",
    ),
    (
        "Bonds moved least, but they did move",
        "The ten-year government bond index had no losing calendar year, yet it fell 5.7% between August "
        "2017 and February 2018. Company bonds also carry the risk of not being repaid, which isn't shown.",
    ),
    (
        "Different assets fell at different times",
        "In 2018, small caps lost 26.1% and mid caps 12.6%, while gold gained 7.9% and government bonds "
        "6.1%. This is the idea behind diversification. It softens falls, but it can't rule them out.",
    ),
]

NOTES = [
    "Returns are in rupees, before tax and costs. Equity and bond figures include dividends and interest.",
    "Silver starts in 2023, the first full year of Indian silver ETFs, so its average covers three years "
    "only and shouldn't be set beside the ten-year ones.",
    "NSE launched the mid and small cap indices on 1 April 2016. Earlier months are its back-calculation.",
    "Largest falls use month-end values. Falls measured day by day were deeper.",
    "An index can't be bought directly, and a fund that follows one returns a little less.",
]
SOURCES = [
    ("NSE Indices", "https://www.niftyindices.com/", "publishes the equity and government bond indices"),
    ("World Gold Council", "https://www.gold.org/goldhub/data/gold-prices", "publishes the gold price"),
    ("AMFI", "https://www.amfiindia.com/", "publishes the NAVs behind the silver figures"),
    (
        "MF Analyser",
        "https://mfanalyser.com/indices/nifty-smallcap-250-tri/",
        "a second calculation; its large, mid and small cap returns for 2021 to 2025 match",
    ),
]


def ranked(year: int) -> list[tuple[str, float]]:
    """The assets with a figure for the year, best first."""
    return sorted(((a.name, a.returns[year]) for a in ASSETS if year in a.returns), key=lambda t: -t[1])
