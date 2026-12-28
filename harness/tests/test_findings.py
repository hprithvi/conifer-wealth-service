"""The sentences at the top of the report: when each one appears, and what it says."""

import numpy as np
import pandas as pd
import pytest

from conifer_harness.analysis import analyse_portfolio, compare_portfolios
from conifer_harness.findings import MAX_FINDINGS, Line, cut_middle, findings, short_names
from conifer_harness.measures import pct
from conifer_harness.prices import FramePrices, Listing
from tests.conftest import AS_OF

A, B, C, D = "INF001K01AA1", "INF002K01AA2", "INF003K01AA3", "INF004K01AA4"
NAMES = {A: "Calm Fund", B: "Wild Fund", C: "Wild Fund Copy", D: "Steady Fund"}
KW = {"simulations": 500, "seed": 7, "as_of": AS_OF}


@pytest.fixture
def prices():
    """A and D are calm and independent, B is five times as volatile, and C follows B closely."""
    rng = np.random.default_rng(1)
    days = pd.bdate_range(end=pd.Timestamp(AS_OF), periods=700)
    a, d = rng.normal(0.0004, 0.004, (2, 700))
    b = rng.normal(0.0004, 0.02, 700)
    c = b + rng.normal(0, 0.003, 700)
    closes = {k: 100 * np.cumprod(1 + v) for k, v in {A: a, B: b, C: c, D: d}.items()}
    return FramePrices(
        pd.DataFrame(closes, index=days), [Listing(i, "mutual_fund", None, NAMES[i]) for i in NAMES]
    )


def titles(report):
    return [f.title for f in findings(report, NAMES)]


def test_risk_shares_are_kept_by_isin_and_add_up(prices):
    a = analyse_portfolio({A: 0.5, B: 0.3, "INE999X99999": 0.2}, prices, **KW).current
    assert sum(a.risk_share.values()) == pytest.approx(1) and sum(a.analysed.values()) == pytest.approx(1)
    assert a.analysed == pytest.approx({A: 0.625, B: 0.375})
    assert set(a.saved) - set(a.risk_share) == {"INE999X99999"}


def test_two_isins_of_one_fund_split_its_share_of_risk():
    from tests.conftest import ISINS, synthetic_closes

    listings = [Listing(i, k, None, n) for i, (k, n) in ISINS.items()]
    old, new, bank = "INF879O01290", "INF879O01027", "INE040A01034"
    prices = FramePrices(synthetic_closes(list(ISINS)), listings, aliases={old: new})
    a = analyse_portfolio({old: 0.2, new: 0.4, bank: 0.4}, prices, **KW).current
    assert a.risk_share[new] == pytest.approx(2 * a.risk_share[old])
    assert sum(a.risk_share.values()) == pytest.approx(1)


def test_a_holding_with_far_more_risk_than_weight_is_named(prices):
    r = analyse_portfolio({A: 0.4, B: 0.2, D: 0.4}, prices, **KW)
    [f] = [f for f in findings(r, NAMES) if f.title == "More risk than its weight"]
    risk = pct(r.current.risk_share[B], places=0)
    assert f.lines == [Line("Wild Fund, 20% of the money", f"{risk} of risk")]


def test_the_most_alike_pair_is_named_only_when_close(prices):
    r = analyse_portfolio({B: 0.5, C: 0.5}, prices, **KW)
    [f] = [f for f in findings(r, NAMES) if "closely together" in f.title]
    assert f.lines[0].text == "Wild Fund and Wild Fund Copy" and f.lines[0].figure.startswith("0.9")
    assert not any("closely" in t for t in titles(analyse_portfolio({A: 0.5, D: 0.5}, prices, **KW)))


def test_nothing_is_made_up_when_nothing_stands_out(prices):
    found = titles(analyse_portfolio({A: 0.5, D: 0.5}, prices, **KW))
    assert found == ["Bad case over 12 months", "Nothing stands out among the holdings"]


def test_a_single_holding_is_all_of_the_risk(prices):
    found = titles(analyse_portfolio({B: 1.0}, prices, **KW))
    assert "All of the risk is in one holding" in found
    assert not any("Nothing stands out" in t for t in found)


def test_a_comparison_has_one_finding_of_each_kind_and_keeps_what_was_left_out(prices):
    now = {A: 0.29, B: 0.22, C: 0.18, D: 0.3, "INE999X99999": 0.01}
    r = compare_portfolios(now, {A: 0.7, B: 0.2, C: 0.1}, prices, **KW)
    found = {f.title: f for f in findings(r, NAMES)}
    sizes = [f.size for f in found.values()]
    assert len(found) == MAX_FINDINGS and sizes == sorted(sizes, reverse=True)
    assert found["Left out of the analysis"].lines == [Line("1 holding without usable prices", "1.0%", 0)]
    for title in ("Holdings that move closely together", "Bad case over 12 months"):
        assert [x.portfolio for x in found[title].lines] == [0, 1]


def test_short_names_drop_the_plan_but_never_look_the_same():
    plan = {
        "1": "HDFC Mid Cap Fund - Direct Plan - Growth",
        "2": "HDFC Mid Cap Fund - Regular Plan - Growth",
        "3": "Tata Multi Asset Fund-Direct Plan-Growth",
        "4": "Birla Regular Savings Fund - Growth",
        "5": "Same", "6": "Same",
        "7": "Kotak Gold Fund Growth - Direct",
    }  # fmt: skip
    short = short_names(plan, plan)
    assert short["1"] != short["2"] and short["1"] == plan["1"]
    assert short["3"] == "Tata Multi Asset Fund" and short["4"] == "Birla Regular Savings Fund"
    assert short["7"] == "Kotak Gold Fund"
    assert (short["5"], short["6"]) == ("Same", "Same (2)")


def test_long_names_are_cut_in_the_middle():
    cut = cut_middle("An Extraordinarily Long Fund Name Series 12", 24)
    assert len(cut) <= 24 and cut.startswith("An Extra") and cut.endswith("12")


def test_no_minus_sign_on_zero():
    assert pct(-0.0001) == "0.0%" and pct(-0.01) == "-1.0%" and pct(0.0) == "0.0%"
