from decimal import Decimal

import pytest

from conifer_harness.store import PortfolioStore, StoreError, check_nickname, round_weights
from tests.fakes import FakeDb, FakeRest


@pytest.fixture
def db():
    return FakeDb()


def store_for(db, user="u1"):
    return PortfolioStore(FakeRest(db, user))


def test_weights_round_to_eight_places_and_sum_to_one():
    w = round_weights({"INF879O01027": 1, "INF200K01T51": 1, "INE040A01034": 1})
    assert sum(w.values()) == Decimal(1)
    assert all(v.as_tuple().exponent >= -8 for v in w.values())
    assert round_weights({"A": 128000.0, "B": 45000.0})["A"] == Decimal("0.73988439")


@pytest.mark.parametrize("bad", [{}, {"A": 0.0}, {"A": -1.0, "B": 2.0}])
def test_weights_rejected(bad):
    with pytest.raises(StoreError):
        round_weights(bad)


@pytest.mark.parametrize("name", ["", "x" * 41, "Mr ABCDE1234F", "abcde1234f", "a@b.com", "9876543210"])
def test_nickname_rejects_personal_details(name):
    with pytest.raises(StoreError):
        check_nickname(name)


def test_nickname_tidied():
    assert check_nickname("  Uncle   R  ") == "Uncle R"


def test_save_and_reload_round_trip(db):
    s = store_for(db)
    c = s.add_client("Client A")
    pid = s.save("From CAS", "current", {"INF879O01027": 128000.0, "INE040A01034": 17500.0}, c.id)
    got = s.holdings(pid)
    assert got.keys() == {"INF879O01027", "INE040A01034"}
    assert sum(got.values()) == pytest.approx(1.0, abs=1e-8)
    assert got["INF879O01027"] == pytest.approx(128000 / 145500, abs=1e-8)
    assert [p.id for p in s.portfolios(kind="current", client_id=c.id)] == [pid]


def test_current_portfolio_needs_a_client_and_valid_isins(db):
    s = store_for(db)
    with pytest.raises(StoreError, match="client"):
        s.save("x", "current", {"INF879O01027": 1.0})
    with pytest.raises(StoreError, match="ISIN"):
        s.save("x", "model", {"NOT-AN-ISIN": 1.0})


def test_failed_holdings_leave_no_empty_portfolio(db):
    s = store_for(db)
    db.fail_next = "holdings"
    with pytest.raises(StoreError, match="nothing was saved"):
        s.save("Model", "model", {"INF879O01027": 1.0})
    assert s.portfolios() == []


def test_duplicate_client_nickname(db):
    s = store_for(db)
    s.add_client("A")
    with pytest.raises(StoreError, match="already have"):
        s.add_client("A")


def test_advisers_only_see_their_own_rows(db):
    a, b = store_for(db, "adviser-a"), store_for(db, "adviser-b")
    ca = a.add_client("Shared nickname")
    pa = a.save("A's", "current", {"INF879O01027": 1.0}, ca.id)
    b.add_client("Shared nickname")  # same nickname is fine for a different adviser
    assert [c.nickname for c in b.clients()] == ["Shared nickname"] and b.clients()[0].id != ca.id
    assert b.portfolios() == [] and b.holdings(pa) == {}
    assert b.delete_portfolio(pa) == 0 and a.holdings(pa)
    with pytest.raises(StoreError):  # can't file a portfolio under someone else's client
        b.save("sneaky", "current", {"INF879O01027": 1.0}, ca.id)


def test_deleting_a_client_removes_its_portfolios(db):
    s = store_for(db)
    c = s.add_client("Gone")
    pid = s.save("p", "current", {"INF879O01027": 1.0}, c.id)
    assert s.delete_client(c.id) == 1
    assert s.portfolios() == [] and s.holdings(pid) == {}


def test_record_run(db):
    s = store_for(db)
    pid = s.save("m", "model", {"INF879O01027": 1.0})
    sim = {
        "horizon_months": 12,
        "simulations": 2000,
        "block_days": 20,
        "seed": 7,
        "history_start": "2024-01-01",
        "history_end": "2026-12-18",
    }
    rid = s.record_run(pid, None, sim, "2026-12-18", "0.2.0")
    run = db.rows["runs"][0]
    assert run["id"] == rid and run["seed"] == 7 and run["prices_as_of"] == "2026-12-18"


@pytest.mark.parametrize("label", ["CAS ABCDE1234F", "for ravi@example.com", "Call 9876543210"])
def test_portfolio_name_cannot_hold_personal_details(label):
    from conifer_harness.store import check_label

    with pytest.raises(StoreError, match="PAN, email address or phone number"):
        check_label(label)


def test_rename_client_carries_to_its_portfolio_names(db):
    s = PortfolioStore(FakeRest(db, "a"))
    c, other = s.add_client("Ash"), s.add_client("Birch")
    s.save("Ash \u2013 2026-12-01 \u2013 CAS", "current", {"INF879O01027": 1.0}, c.id)
    s.save("My own name", "model", {"INF879O01027": 1.0}, c.id)
    s.save("Ash \u2013 lookalike", "current", {"INF879O01027": 1.0}, other.id)
    s.rename_client(c, "A much longer nickname for this one here")
    labels = {p.label for p in s.portfolios()}
    assert "A much longer nickname for this one here \u2013 2026-12-01 \u2013 CAS" in labels
    assert {"My own name", "Ash \u2013 lookalike"} <= labels
    with pytest.raises(StoreError, match="already have"):
        s.rename_client(other, "A much longer nickname for this one here")


def test_renamed_portfolio_is_checked_and_trimmed(db):
    from conifer_harness.store import short_label, with_nickname

    s = PortfolioStore(FakeRest(db, "a"))
    pid = s.save("Mine", "model", {"INF879O01027": 1.0})
    with pytest.raises(StoreError):
        s.rename_portfolio(pid, "ABCDE1234F")
    assert len(with_nickname("x" * 90, "Ash")) == 80
    assert short_label(with_nickname("CAS", "Ash"), "Ash") == "CAS"
    with pytest.raises(StoreError):
        with_nickname("  ", "Ash")


def test_sizes_come_with_the_portfolios(db):
    s = PortfolioStore(FakeRest(db, "a"))
    s.save("Mine", "model", {"INF879O01027": 0.5, "INE040A01034": 0.5})
    assert [p.size for p in s.portfolios_with_sizes()] == [2]
    assert [p.size for p in s.portfolios()] == [None]
