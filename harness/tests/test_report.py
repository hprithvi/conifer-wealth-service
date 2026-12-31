import re
import zlib
from dataclasses import replace

import pypdfium2
import pytest

from conifer_harness.analysis import analyse_portfolio, compare_portfolios
from conifer_harness.prices import FramePrices, Listing
from conifer_harness.report import (
    BETTER_FILL,
    DISCLAIMER,
    TITLE,
    ReportContext,
    build_pdf,
    holdings_table,
    latin1,
    single_headline,
    verdict,
)
from tests.conftest import AS_OF, ISINS, synthetic_closes

CURRENT = {"INF879O01027": 0.6, "INE040A01034": 0.3, "INE999X99999": 0.1}
MODEL = {"INF879O01027": 0.3, "INF200K01T51": 0.2, "INF179K01CN1": 0.2, "INE009A01021": 0.3}
RF = "RBI policy repo rate, 6.00% (configured, 2026-12-21)"
SECTIONS = [
    "1. Summary",
    "2. What drives the risk",
    "3. Possible outcomes",
    "4. Holdings",
    "5. Appendix",
]


def ctx(prices, titles):
    listings = prices.names(set(ISINS))
    return ReportContext(
        titles,
        {i: x.name for i, x in listings.items()},
        listings,
        "test-investor-1@example.com",
        RF,
    )


def pages_of(pdf: bytes) -> list[str]:
    """Each page's words, as a PDF reader sees them, with line breaks as spaces."""
    return [" ".join(p.get_textpage().get_text_range().split()) for p in pypdfium2.PdfDocument(pdf)]


def text_of(pdf: bytes) -> str:
    return " ".join(pages_of(pdf))


def source_of(pdf: bytes) -> str:
    """The uncompressed PDF's own instructions: fills, links, images, fonts."""
    return pdf.decode("latin-1")


@pytest.fixture
def comparison(prices):
    r = compare_portfolios(CURRENT, MODEL, prices, 12, 2_000, seed=4242, as_of=AS_OF)
    return r, build_pdf(r, ctx(prices, ["Statement of November", "Balanced"]), compress=False)


@pytest.fixture
def single(prices):
    r = analyse_portfolio(CURRENT, prices, label="Portfolio", simulations=2_000, seed=4242, as_of=AS_OF)
    return r, build_pdf(r, ctx(prices, ["Statement of November"]), compress=False)


def in_order(text: str, needles: list[str]) -> bool:
    at = [text.find(latin1(n)) for n in needles]
    return all(a >= 0 for a in at) and at == sorted(at)


def test_comparison_has_every_section_in_order(comparison):
    r, pdf = comparison
    t = text_of(pdf)
    assert latin1(TITLE) in t
    assert in_order(t, SECTIONS + ["Data notes", "What these measures mean", "About this report"])
    for needle in (
        "Current: ",
        "Model: ",
        "Bad case over 12 months",
        "Share of risk",
        "Highlighted figures are where the model portfolio does better.",
        "Prepared for test-investor-1@example.com",
        f"Prices as of {AS_OF}",
        "Daily volatility",
        "Annual volatility",
        "Sharpe ratio (past)",
        "Largest past fall",
        "Spread (0-100)",
        "Bottom 10%",
        "Top 10%",
        "Current 6 m",
        "Model 12 m",
        "INE999X99999",
        "left out",
        verdict(r)[0],
        "Smaller is better.",
        "Larger is better.",
        RF,
        DISCLAIMER,
    ):
        assert latin1(needle) in t, needle
    assert f"{r.current.horizons[12]['Bottom 10%']:+.1%}" in t


def test_seed_is_not_printed(comparison):
    _, pdf = comparison
    assert "4242" not in text_of(pdf)


def test_model_wins_are_highlighted(comparison):
    _, pdf = comparison
    fill = " ".join(f"{c / 255:.4f}".rstrip("0").rstrip(".") for c in BETTER_FILL)  # as fpdf writes it
    assert source_of(pdf).count(f"{fill} rg") >= 1


def test_single_portfolio_report_has_no_comparison(single):
    r, pdf = single
    t = text_of(pdf)
    assert in_order(t, SECTIONS + ["What these measures mean"])
    assert "model portfolio" not in t and "Model" not in t
    assert "6 months" in t and "12 months" in t and "3 months" not in t
    assert (
        source_of(pdf).count("/Subtype /Image") >= 6
    )  # fan, share of risk, gauge, histogram, asset types, correlation


def test_correlation_left_out_above_six_holdings():
    isins = [f"INF{n:03d}K01ZZ{n % 10}" for n in range(8)]
    listings = [Listing(i, "mutual_fund", None, f"Fund {n}") for n, i in enumerate(isins)]
    prices = FramePrices(synthetic_closes(isins), listings)
    r = analyse_portfolio({i: 1 / 8 for i in isins}, prices, simulations=500, seed=1, as_of=AS_OF)
    assert r.current.correlation is None
    t = text_of(build_pdf(r, ctx(prices, ["Eight funds"]), compress=False))
    assert "Not shown for portfolios with more than 6 analysed holdings" in t


def test_disclaimer_on_every_page(comparison):
    _, pdf = comparison
    pages = pages_of(pdf)
    assert len(pages) >= 4 and all(DISCLAIMER in p for p in pages)


def test_report_uses_only_the_apps_font(comparison):
    _, pdf = comparison
    fonts = set(re.findall(r"/BaseFont /(\S+)", source_of(pdf)))
    assert fonts and all("BricolageGrotesque" in f for f in fonts), fonts


def test_compressed_pdf_is_valid(prices):
    r = analyse_portfolio(CURRENT, prices, simulations=500, seed=1, as_of=AS_OF)
    pdf = build_pdf(r, ctx(prices, ["x"]), compress=True)
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    start = pdf.index(b"stream\n") + 7
    zlib.decompressobj().decompress(pdf[start : start + 200])


def test_latin1_replaces_symbols():
    assert latin1("₹1 – “ok” · ≥ …") == 'Rs 1 - "ok" - >= ...'


def test_metric_names_link_to_the_glossary(comparison):
    _, pdf = comparison
    assert source_of(pdf).count("/Subtype /Link") >= 10  # every measure row, return row and glance row


def test_page_one_holds_the_whole_summary(comparison, single):
    for r, pdf in (comparison, single):
        first, second = pages_of(pdf)[:2]
        assert "1. Summary" in first and "Largest past fall" in first and "2. What drives" not in first
        assert second.startswith("2. What drives the risk" if r.is_comparison else "What to look at first")
        if r.is_comparison:
            assert verdict(r)[0] in first


def test_page_one_still_fits_with_many_holdings_and_long_names():
    isins = [f"INF{n:03d}K01ZZ{n % 10}" for n in range(25)]
    long = "An Extraordinarily Long Named Banking and Financial Services Opportunities Fund Series"
    listings = [
        Listing(i, "mutual_fund", None, f"{long} {n} - Direct Plan - Growth") for n, i in enumerate(isins)
    ]
    prices = FramePrices(synthetic_closes(isins), listings)
    equal = {i: 1 / 25 for i in isins}
    tilted = {**{i: 0.4 / 24 for i in isins[1:]}, isins[0]: 0.5, "INE999X99999": 0.1}
    r = compare_portfolios(tilted, equal, prices, simulations=500, seed=1, as_of=AS_OF)
    c = ReportContext(
        ["long title " * 20, "Equal"], {x.isin: x.name for x in listings},
        {x.isin: x for x in listings}, "investor@example.com", RF,
    )  # fmt: skip
    pages = pages_of(build_pdf(r, c, compress=False))
    assert "Largest past fall" in pages[0] and pages[1].startswith("2. What drives the risk")
    assert "The 10 largest shares of risk, out of 25 holdings." in pages[1]


@pytest.mark.parametrize(
    ("volatility", "headline", "covers"),
    [
        (0.1494, "Volatility is low: 14.9% a year", "Low means under 15% a year."),
        (0.1496, "Volatility is moderate: 15.0% a year", "Moderate means 15% to 25% a year."),
        (0.2504, "Volatility is moderate: 25.0% a year", "Moderate means 15% to 25% a year."),
        (0.2506, "Volatility is high: 25.1% a year", "High means above 25% a year."),
    ],
)
def test_single_headline_agrees_with_the_figure_shown(single, volatility, headline, covers):
    r = single[0]
    r = replace(r, portfolios=[replace(r.current, annual_volatility=volatility)])
    head, text, note = single_headline(r)
    assert head == headline and note.startswith(covers) and note.endswith(DISCLAIMER)
    assert f"{r.current.horizons[r.horizon_months]['Median']:+.1%}" in text


def test_single_headline_opens_page_one(single):
    r, pdf = single
    first = pages_of(pdf)[0]
    assert in_order(first, ["1. Summary", *single_headline(r), "Median return"])


def test_page_one_of_a_single_report_fits_with_long_names():
    isins = [f"INF{n:03d}K01ZZ{n % 10}" for n in range(25)]
    long = "An Extraordinarily Long Named Banking and Financial Services Opportunities Fund Series"
    listings = [Listing(i, "mutual_fund", None, f"{long} {n}") for n, i in enumerate(isins)]
    prices = FramePrices(synthetic_closes(isins), listings)
    tilted = {**{i: 0.4 / 24 for i in isins[1:]}, isins[0]: 0.5, "INE999X99999": 0.1}
    r = analyse_portfolio(tilted, prices, simulations=500, seed=1, as_of=AS_OF)
    names = {x.isin: x for x in listings}
    c = ReportContext(["x"], {i: x.name for i, x in names.items()}, names, "a@example.com", RF)
    pages = pages_of(build_pdf(r, c, compress=False))
    assert "Largest past fall" in pages[0] and pages[1].startswith("What to look at first")
    assert "What drives the risk" not in pages[1]
    [outcomes] = [p for p in pages if "3. Possible outcomes" in p]
    assert "Bottom 10%" in outcomes and "Top 10%" in outcomes  # the heading stays with its table


def test_holdings_table_reads_across_a_comparison(comparison, prices):
    r, _ = comparison
    header, rows, portfolio = holdings_table(r, ctx(prices, ["a", "b"]))
    assert header[2:] == [
        "Current\nweight",
        "Model\nweight",
        "Current\nshare of risk",
        "Model\nshare of risk",
    ]
    assert portfolio == [None, None, 0, 1, 0, 1]
    by_name = {row[0]: row[2:] for row in rows}
    assert by_name["INE999X99999"] == ["10.0%", "-", "left out", "-"]
    assert "INE999X99999 Other 10.0%" in text_of(comparison[1])  # as in the asset type bar, not a guess
    assert by_name["Infosys Limited"][0] == "-" and by_name["Infosys Limited"][1] == "30.0%"
    assert len(rows) == len(set(CURRENT) | set(MODEL))


@pytest.mark.parametrize(
    ("level", "headline"),
    [
        ("more risky", "The model portfolio is more risky than the current one"),
        ("about equally risky", "The model portfolio is about as risky as the current one"),
    ],
)
def test_verdict_headline_and_who_does_better(comparison, level, headline):
    r = replace(
        comparison[0], verdict=level, better_on=["bad-case (10th percentile) return"], worse_on=["volatility"]
    )
    head, lines, note = verdict(r)
    assert head == headline and lines == [(0, "volatility"), (1, "bad-case return")]
    assert note.endswith(DISCLAIMER)
    assert "No measure differs by much." in verdict(replace(r, better_on=[], worse_on=[]))[2]
