"""What to look at first: which pairs and which holdings are named, checked by hand arithmetic."""

import numpy as np
import pandas as pd
import pytest

from conifer_harness import issues
from conifer_harness.analysis import analyse_portfolio, compare_portfolios
from conifer_harness.prices import FramePrices, Listing
from conifer_harness.report import ReportContext, build_pdf
from tests.conftest import AS_OF
from tests.test_report import RF, pages_of

UP, TWIN, DOWN, FLAT = "INF001K01AA1", "INF002K01AA2", "INF003K01AA3", "INF004K01AA4"
NAMES = {UP: "Rising Fund", TWIN: "Rising Twin", DOWN: "Falling Fund", FLAT: "Flat Fund"}
KW = {"simulations": 500, "seed": 7, "as_of": AS_OF}


def series(noise, total: float, days) -> np.ndarray:
    """A noisy price path that returns exactly `total` over the last 12 months, and nothing before."""
    walk = np.cumsum(noise)
    start = days.get_indexer([days[days <= days[-1] - pd.DateOffset(years=1)][-1]])[0]
    target = np.concatenate([np.zeros(start), np.linspace(0, np.log(1 + total), len(days) - start)])
    pinned = walk - np.interp(np.arange(len(days)), [0, start, len(days) - 1], walk[[0, start, -1]])
    return 100 * np.exp(pinned + target)


@pytest.fixture
def prices():
    rng = np.random.default_rng(3)
    days = pd.bdate_range(end=pd.Timestamp(AS_OF), periods=700)
    a, d, f = rng.normal(0, 0.01, (3, 700))
    close = {
        UP: series(a, 0.30, days),
        TWIN: series(a + rng.normal(0, 0.001, 700), 0.30, days),
        DOWN: series(d, -0.20, days),
        FLAT: series(f, 0.0, days),
    }
    return FramePrices(
        pd.DataFrame(close, index=days), [Listing(i, "mutual_fund", None, NAMES[i]) for i in NAMES]
    )


@pytest.fixture
def mixed(prices):
    return analyse_portfolio({UP: 0.4, TWIN: 0.2, DOWN: 0.3, FLAT: 0.1}, prices, **KW)


def test_effects_match_hand_arithmetic_and_add_up_to_zero(mixed):
    a = mixed.current
    year, whole = a.past
    assert year.label == "the last 12 months" and whole.start < year.start
    assert year.portfolio == pytest.approx(0.6 * 0.30 - 0.3 * 0.20)  # 12%
    effect = dict(issues.pulls(a, year))
    assert effect[DOWN] == pytest.approx(0.3 * (-0.20 - 0.12))  # -9.6 points
    assert effect[FLAT] == pytest.approx(0.1 * (0 - 0.12))
    assert sum(effect.values()) == pytest.approx(0)


def test_the_cards_name_the_pair_and_the_drags_biggest_first(mixed):
    pairs, year, _ = issues.issues(mixed.current, NAMES)
    assert pairs.title == "1 pair moves closely together"
    assert pairs.lines[0].text == "Rising Fund and Rising Twin, 60% of the portfolio together"
    assert float(pairs.lines[0].figure) >= 0.95
    assert [(x.text, x.figure) for x in year.lines] == [
        ("Falling Fund, 30% of the portfolio, lost 20.0%", "-9.6 pts"),
        ("Flat Fund, 10% of the portfolio, returned 0.0%", "-1.2 pts"),
    ]
    assert "returned +12.0%" in year.note


def test_nothing_is_named_when_nothing_stands_out(prices):
    pairs, year, _ = issues.issues(analyse_portfolio({FLAT: 1.0}, prices, **KW).current, NAMES)
    assert not pairs.lines and "only one holding" in pairs.note
    assert not year.lines and year.title.startswith("Nothing held returns back")
    pairs, *_ = issues.issues(analyse_portfolio({UP: 0.5, FLAT: 0.5}, prices, **KW).current, NAMES)
    assert not pairs.lines and "No two holdings reach 0.80" in pairs.note


def test_a_holding_without_prices_is_left_out_of_the_effects(prices):
    a = analyse_portfolio({UP: 0.4, DOWN: 0.4, "INE999X99999": 0.2}, prices, **KW).current
    assert a.past[0].portfolio == pytest.approx(0.5 * 0.30 - 0.5 * 0.20)
    assert set(a.past[0].returns) == {UP, DOWN}


def test_tables_hold_every_holding_and_every_close_pair(mixed):
    head, rows = issues.returns_table(mixed.current, NAMES)
    assert len(head) == 6 and [r[0] for r in rows][0] == "Falling Fund" and len(rows) == 4
    assert issues.pairs_table(mixed.current, NAMES)[1][0][:2] == ["Rising Fund", "Rising Twin"]


def test_a_short_history_has_one_period(prices):
    frame = prices.frame.tail(300)
    a = analyse_portfolio({UP: 0.5, DOWN: 0.5}, FramePrices(frame, []), **KW).current
    assert [p.label for p in a.past] == ["the last 12 months"]


def test_no_card_tells_the_investor_what_to_do(mixed):
    cards = issues.issues(mixed.current, NAMES)
    words = " ".join([x for f in cards for x in (f.title, f.note, *(n.text for n in f.lines))])
    for banned in ("should", "sell", "buy", "switch", "exit", "replace", "avoid", "reduce"):
        assert banned not in words.lower().split()
    assert "aren't recommendations" in issues.NOTE


def test_the_pdf_has_the_cards_for_one_portfolio_only(mixed, prices):
    names = prices.names(NAMES)
    page = pages_of(build_pdf(mixed, ReportContext(["Mine"], NAMES, names, "a@example.com", RF)))[1]
    assert page.startswith("What to look at first") and "Falling Fund" in page and "-9.6 pts" in page
    two = compare_portfolios({UP: 1.0}, {DOWN: 1.0}, prices, **KW)
    text = " ".join(pages_of(build_pdf(two, ReportContext(["a", "b"], NAMES, names, "a@example.com", RF))))
    assert "What to look at first" not in text
