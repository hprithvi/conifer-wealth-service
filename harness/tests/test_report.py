import zlib

from conifer_harness.analysis import compare_portfolios
from conifer_harness.report import DISCLAIMER, build_pdf, latin1
from tests.conftest import AS_OF, ISINS

CURRENT = {"INF879O01027": 0.6, "INE040A01034": 0.3, "INE999X99999": 0.1}
MODEL = {"INF879O01027": 0.3, "INF200K01T51": 0.2, "INF179K01CN1": 0.2, "INE009A01021": 0.3}


def make(prices, compress=False):
    r = compare_portfolios(CURRENT, MODEL, prices, 12, 2_000, seed=4242, as_of=AS_OF)
    names = {i: n for i, (_, n) in ISINS.items()}
    pdf = build_pdf(
        r,
        client="Client A",
        current_label="CAS Nov 2026",
        model_label="Balanced",
        current_saved=CURRENT,
        model_saved=MODEL,
        names=names,
        prepared_by="test-adviser-1@example.com",
        compress=compress,
    )
    return r, pdf


def text_of(pdf: bytes) -> str:
    return pdf.decode("latin-1")


def test_pdf_has_everything_the_report_promises(prices):
    r, pdf = make(prices)
    assert pdf.startswith(b"%PDF")
    t = text_of(pdf)
    for needle in (
        "Client: Client A",
        "Seed: 4242",
        f"Prices as of: {AS_OF}",
        "Verdict",
        r.verdict,
        "Spread",
        "Independence",
        "Offset",
        "10th percentile",
        "50th percentile",
        "90th percentile",
        "Annual volatility",
        "Largest past fall",
        "Sharpe",
        DISCLAIMER,
        "Current portfolio holdings",
        "Model portfolio holdings",
        "INF879O01027",
        "INF200K01T51",
        "INE999X99999",
        "left out",
    ):
        assert needle in t, needle
    assert f"{r.current.simulation['p10']:+.1%}" in t
    assert f"{r.model.annual_volatility:.1%}" in t


def test_disclaimer_on_every_page(prices):
    _, pdf = make(prices)
    pages = text_of(pdf).count("/Type /Page\n") or text_of(pdf).count("/Type /Page ")
    assert text_of(pdf).count(DISCLAIMER) >= max(pages, 1)


def test_compressed_pdf_is_valid(prices):
    _, pdf = make(prices, compress=True)
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    start = pdf.index(b"stream\n") + 7
    zlib.decompressobj().decompress(pdf[start : start + 200])  # content streams are deflated


def test_latin1_replaces_symbols():
    assert latin1("₹1 – “ok” · ≥") == 'Rs 1 - "ok" - >='
