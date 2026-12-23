import re
import zlib

import pypdfium2
import pytest

from conifer_harness.analysis import analyse_portfolio, compare_portfolios
from conifer_harness.prices import FramePrices, Listing
from conifer_harness.report import BETTER_FILL, DISCLAIMER, TITLE, ReportContext, build_pdf, latin1
from tests.conftest import AS_OF, ISINS, synthetic_closes

CURRENT = {"INF879O01027": 0.6, "INE040A01034": 0.3, "INE999X99999": 0.1}
MODEL = {"INF879O01027": 0.3, "INF200K01T51": 0.2, "INF179K01CN1": 0.2, "INE009A01021": 0.3}
RF = "RBI policy repo rate, 6.00% (configured, 2026-12-21)"
SECTIONS = [
    "1. Components",
    "2. Volatility",
    "3. Other risk and return measures",
    "4. Possible future returns",
]


def ctx(prices, titles):
    listings = prices.names(set(ISINS))
    return ReportContext(
        "Client A",
        titles,
        {i: x.name for i, x in listings.items()},
        listings,
        "test-adviser-1@example.com",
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
    return r, build_pdf(r, ctx(prices, ["Client A - CAS Nov", "Balanced"]), compress=False)


@pytest.fixture
def single(prices):
    r = analyse_portfolio(CURRENT, prices, label="Portfolio", simulations=2_000, seed=4242, as_of=AS_OF)
    return r, build_pdf(r, ctx(prices, ["Client A - CAS Nov"]), compress=False)


def in_order(text: str, needles: list[str]) -> bool:
    at = [text.find(latin1(n)) for n in needles]
    return all(a >= 0 for a in at) and at == sorted(at)


def test_comparison_has_every_section_in_order(comparison):
    r, pdf = comparison
    t = text_of(pdf)
    assert latin1(TITLE) in t
    assert in_order(t, SECTIONS + ["5. Comparison", "Data notes", "What these measures mean"])
    for needle in (
        "Client: Client A",
        "Current: ",
        "Model: ",
        "Possible returns over 12 months, side by side",
        "Prepared by test-adviser-1@example.com",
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
        r.sentence[:40],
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
    assert "5. Comparison" not in t and "Model" not in t
    assert "6 months" in t and "12 months" in t and "3 months" not in t
    assert source_of(pdf).count("/Subtype /Image") >= 6  # donut, gauge, correlation, fan, histogram, bars


def test_correlation_left_out_above_six_holdings():
    isins = [f"INF{n:03d}K01ZZ{n % 10}" for n in range(8)]
    listings = [Listing(i, "mutual_fund", None, f"Fund {n}") for n, i in enumerate(isins)]
    prices = FramePrices(synthetic_closes(isins), listings)
    r = analyse_portfolio({i: 1 / 8 for i in isins}, prices, simulations=500, seed=1, as_of=AS_OF)
    assert r.current.correlation is None
    t = text_of(build_pdf(r, ctx(prices, ["Eight funds"]), compress=False))
    assert "not shown for portfolios with more than 6 analysed holdings" in t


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
