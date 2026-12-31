from datetime import date

import httpx
import pytest

from conifer_harness.analysis import TABLE_HORIZONS, analyse_portfolio, compare_portfolios
from conifer_harness.classify import (
    DEBT,
    EQUITY,
    GOLD,
    HYBRID,
    INTERNATIONAL,
    STOCKS,
    asset_type,
    split_by_type,
)
from conifer_harness.measures import HIGHER, LOWER, OTHER, VOLATILITY, glossary, rows_for
from conifer_harness.prices import Listing
from conifer_harness.rates import current_rate, fetch_repo_rate, parse_repo_rate
from conifer_harness.store import prefixed_label
from tests.conftest import AS_OF


def test_every_measure_says_which_way_is_better():
    for m in VOLATILITY + OTHER:
        assert m.better in (HIGHER, LOWER) and m.meaning
    vol = VOLATILITY[1]
    assert vol.winner(0.20, 0.12) == 1 and vol.winner(0.12, 0.20) == -1 and vol.winner(0.1, 0.1) == 0
    sharpe = next(m for m in OTHER if m.key == "sharpe")
    assert sharpe.winner(0.5, 0.9) == 1


def test_rows_mark_model_wins_and_ignore_ties_that_look_equal(prices):
    r = compare_portfolios(
        {"INF879O01027": 0.6, "INE040A01034": 0.4},
        {"INF879O01027": 0.6, "INE040A01034": 0.4},
        prices,
        simulations=500,
        seed=3,
        as_of=AS_OF,
    )
    assert all(row.winner == 0 for row in rows_for(r, VOLATILITY + OTHER))


def test_glossary_explains_direction_and_risk_free(prices):
    r = analyse_portfolio({"INF879O01027": 1.0}, prices, simulations=500, seed=3, as_of=AS_OF)
    g = dict(glossary(r, "RBI policy repo rate, 6.00% (x, y)"))
    assert g["Annual volatility"].endswith("Smaller is better.")
    assert g["Sharpe ratio (past)"].endswith("Larger is better.")
    assert "RBI policy repo rate, 6.00%" in g["Risk-free rate"]


def test_single_analysis_has_every_horizon_and_a_fan(prices):
    r = analyse_portfolio(
        {"INF879O01027": 0.5, "INF179K01CN1": 0.5}, prices, simulations=500, seed=3, as_of=AS_OF
    )
    a = r.current
    assert set(a.horizons) == set(TABLE_HORIZONS)
    assert set(a.horizons[12]) == {"Bottom 10%", "Median", "Mean", "Top 10%"}
    assert a.horizons[12]["Bottom 10%"] < a.horizons[12]["Median"] < a.horizons[12]["Top 10%"]
    assert a.fan.bands[50].shape == (253,) and a.fan.sample_paths.shape == (20, 253)
    assert a.correlation is not None and a.correlation.shape == (2, 2)
    assert a.daily_volatility > 0 and not r.is_comparison


def test_same_seed_same_numbers(prices):
    w = {"INF879O01027": 0.5, "INF179K01CN1": 0.5}
    a = analyse_portfolio(w, prices, simulations=500, seed=11, as_of=AS_OF).current
    b = analyse_portfolio(w, prices, simulations=500, seed=11, as_of=AS_OF).current
    assert a.horizons == b.horizons


@pytest.mark.parametrize(
    ("listing", "expected"),
    [
        (Listing("INE040A01034", "stock", "HDFCBANK", "HDFC Bank"), STOCKS),
        (Listing("X", "mutual_fund", None, "SBI Liquid Fund", "Debt Scheme - Liquid Fund"), DEBT),
        (Listing("X", "etf", None, "HDFC Gold ETF", "Other Scheme - Gold ETF"), GOLD),
        (
            Listing(
                "X",
                "mutual_fund",
                None,
                "Edelweiss Aggressive Hybrid",
                "Hybrid Scheme - Aggressive Hybrid Fund",
            ),
            HYBRID,
        ),
        (
            Listing(
                "X", "mutual_fund", None, "Motilal Oswal S&P 500 Index Fund", "Other Scheme - Index Funds"
            ),
            INTERNATIONAL,
        ),
        (Listing("X", "mutual_fund", None, "PPFAS Flexi Cap", "Equity Scheme - Flexi Cap Fund"), EQUITY),
        (Listing("X", "etf", None, "Nippon India ETF Nifty BeES"), EQUITY),
    ],
)
def test_asset_type(listing, expected):
    assert asset_type(listing) == expected


def test_split_by_type_adds_up():
    listings = {
        "A": Listing("A", "stock", None, "A Ltd"),
        "B": Listing("B", "etf", None, "Gold ETF", "Other Scheme - Gold ETF"),
    }
    assert split_by_type({"A": 0.7, "B": 0.3}, listings) == {STOCKS: 0.7, GOLD: 0.3}


def test_repo_rate_is_read_from_rbis_page():
    page = "<td>Policy Repo Rate</td><td> : 6.00%</td><td>Standing Deposit Facility Rate : 5.75%</td>"
    assert parse_repo_rate(page) == pytest.approx(0.06)
    assert parse_repo_rate("no rates here") is None
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=page)))
    assert fetch_repo_rate(client) == pytest.approx(0.06)
    down = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    assert fetch_repo_rate(down) is None


def test_configured_rate_is_used_when_rbi_cant_be_read():
    live = current_rate(0.06, "2026-12-21", date(2026, 12, 22), fetch=lambda: 0.0625)
    assert live.rate == 0.0625 and live.as_of == "2026-12-22" and "rbi.org.in" in live.describe()
    fallback = current_rate(0.06, "2026-12-21", date(2026, 12, 22), fetch=lambda: None)
    assert fallback.rate == 0.06 and fallback.as_of == "2026-12-21" and "configured" in fallback.source


def test_saved_names_get_client_and_date_prefix():
    today = date(2026, 12, 22)
    assert prefixed_label("CAS Dec", "Ravi", today) == "Ravi \u2013 2026-12-22 \u2013 CAS Dec"
    assert prefixed_label("Balanced", None, today) == "2026-12-22 \u2013 Balanced"
    assert prefixed_label("  ", "Ravi", today) == "Ravi \u2013 2026-12-22"
    assert len(prefixed_label("x" * 200, "A" * 40, today)) <= 80


def test_data_notes_name_the_holding_not_the_isin():
    from conifer_harness.report import readable_note

    names = {"INE040A01034": "HDFC Bank Limited"}
    assert readable_note("INE040A01034: prices before 2025-08-26 scaled", names) == (
        "HDFC Bank Limited: prices before 2025-08-26 scaled"
    )
    assert readable_note("Only one holding: x", names) == "Only one holding: x"


def test_price_gap_notes_name_the_dates_and_the_glossary_explains_them():
    from types import SimpleNamespace

    from conifer_harness.report import _plain, data_notes

    one = "Reliance Industries: 1 gaps longer than 10 days: 2026-03-03 to 2026-03-20"
    assert _plain(one) == (
        "Reliance Industries: no prices from 3 Mar to 20 Mar 2026; the move across each gap was left out "
        "of the simulation and the measures"
    )
    many = "X: 4 gaps longer than 10 days: 2023-12-28 to 2024-01-12, 2024-06-01 to 2024-06-15, 2025-01-01 to 2025-01-20"
    assert _plain(many).startswith(
        "X: no prices from 28 Dec 2023 to 12 Jan 2024, from 1 Jun to 15 Jun 2024 and from 1 Jan to 20 Jan 2025"
    )
    assert ", and 1 more gap; the move across" in _plain(many)
    assert _plain("X: 2 gaps longer than 10 days") == "X: 2 gaps in prices longer than 10 days"

    gap = SimpleNamespace(label="A", excluded=[], warnings=["INE002A01018: " + one.split(": ", 1)[1]])
    report = SimpleNamespace(portfolios=[gap], is_comparison=False, gap_days_left_out=2)
    notes = data_notes(report, {"INE002A01018": "Reliance Industries"})
    assert any(n.startswith("Reliance Industries: no prices from 3 Mar to 20 Mar 2026") for n in notes)
    assert "2 days of history left out because a holding's prices had a gap (see Price gaps)" in notes
    terms = [t for t, _ in glossary(report, "6%")]
    assert "Price gaps" in terms
    gap.warnings, report.gap_days_left_out = [], 0
    assert "Price gaps" not in [t for t, _ in glossary(report, "6%")]


def test_at_a_glance_marks_the_better_side():
    from types import SimpleNamespace

    import numpy as np

    from conifer_harness.measures import at_a_glance

    def p(label, med, lo, hi, finals):
        h = {12: {"Median": med, "Bottom 10%": lo, "Top 10%": hi}}
        return SimpleNamespace(label=label, horizons=h, fan=SimpleNamespace(finals=np.array(finals)))

    r = SimpleNamespace(
        horizon_months=12,
        portfolios=[p("A", 0.10, -0.05, 0.30, [-1, 1, 1, 1]), p("B", 0.12, -0.08, 0.30, [-1, -1, 1, 1])],
    )
    got = {label: (shown, best) for label, shown, best in at_a_glance(r)}
    assert got["Median return"] == (["+10.0%", "+12.0%"], 1)
    assert got["Bad case (bottom 10%)"][1] == 0
    assert got["Good case (top 10%)"][1] is None  # a tie gets no tick
    assert got["Chance of a loss"] == (["25%", "50%"], 0)  # lower is better
