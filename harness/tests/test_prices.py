from datetime import date

import pandas as pd
import pytest

from conifer_harness.prices import PostgresPrices, configure_read_only, instrument_kind, to_frame


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))
        self.rows = self.conn.answer(sql, params)

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, answer=lambda sql, params: []):
        self.statements, self.answer = [], answer
        self.read_only, self.closed, self.rollbacks, self.commits = False, False, 0, 0

    def cursor(self):
        return FakeCursor(self)

    def rollback(self):
        self.rollbacks += 1

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


WRITE_WORDS = ("insert", "update ", "delete", "create", "drop", "alter", "truncate", "grant")


def test_connections_are_read_only():
    conn = FakeConn()
    configure_read_only(conn)
    assert conn.read_only is True
    assert conn.statements[0][0] == "set session characteristics as transaction read only"


def test_every_query_is_a_select_and_the_transaction_is_ended(master):
    def answer(sql, params):
        if sql.startswith("select isin from assets"):
            return [("INF879O01027",)]
        if "from mutual_funds" in sql:
            return [("122640", "INF879O01AA1")]  # same AMFI code, other ISIN
        if "price_history" in sql:
            return [("INF879O01027", date(2026, 12, 17), 80.0), ("INF879O01027", date(2026, 12, 18), 81.0)]
        return []

    conn = FakeConn(answer)
    connect_calls = []

    def connect(url):
        connect_calls.append(url)
        configure_read_only(conn)
        return conn

    p = PostgresPrices("postgresql://old", master_db=master.path, connect=connect)
    # an ISIN missing from the old database is found through its AMFI scheme code
    assert p.resolve(["INF879O01027", "INF879O01290", "INE999X99999"]) == {
        "INF879O01027": "INF879O01027",
        "INF879O01290": "INF879O01AA1",
    }
    frame = p.closes(["INF879O01027"], date(2026, 1, 1))
    assert list(frame.columns) == ["INF879O01027"] and len(frame) == 2
    p.search("parag")
    p.names(["INF879O01027"])
    assert len(connect_calls) == 1
    queries = [s.lower() for s, _ in conn.statements if not s.startswith("set ")]
    assert queries and all(q.startswith("select") for q in queries)
    assert not any(w in q for q in queries for w in WRITE_WORDS)
    assert conn.rollbacks == len(queries)


def test_search_escapes_wildcards_and_needs_two_characters():
    conn = FakeConn()
    p = PostgresPrices("x", connect=lambda u: conn)
    assert p.search("a") == []
    p.search("50%_off gold")
    sql, params = conn.statements[-1]
    assert params[:4] == ("%50\\_off%", "%50\\_off%", "%gold%", "%gold%")
    assert sql.count("%s") == len(params)


def test_to_frame_pivots_by_date():
    f = to_frame([("A", date(2026, 1, 2), 1.0), ("B", date(2026, 1, 2), 2.0), ("A", date(2026, 1, 1), 0.5)])
    assert list(f.index) == [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-02")]
    assert pd.isna(f.loc["2026-01-01", "B"])


def test_frame_prices_aliases(prices):
    assert prices.resolve(["INF879O01290", "INE999X99999"]) == {"INF879O01290": "INF879O01027"}
    assert prices.search("gold")[0].isin == "INF179K01CN1"


@pytest.mark.parametrize("sql_word", WRITE_WORDS)
def test_source_has_no_write_statements(sql_word):
    from pathlib import Path

    src = Path(__file__).parents[1].joinpath("conifer_harness", "prices.py").read_text().lower()
    queries = [line for line in src.splitlines() if '"select' in line or "'select" in line]
    assert queries and not any(sql_word in q for q in queries)


def test_date_range_reads_earliest_and_latest_price():
    conn = FakeConn(lambda sql, params: [(date(2023, 2, 16), date(2026, 12, 21))])
    p = PostgresPrices("postgresql://old", connect=lambda url: conn)
    assert p.date_range() == (date(2023, 2, 16), date(2026, 12, 21))
    assert conn.statements[-1][0].lower().startswith("select min(date), max(date) from price_history")


@pytest.mark.parametrize(
    ("asset_type", "category", "kind"),
    [
        ("mutual_fund", "Other Scheme - Gold ETF", "etf"),
        ("mutual_fund", "Other Scheme - Other  ETFs", "etf"),
        ("mutual_fund", "Other Scheme - FoF Domestic", "mutual_fund"),
        ("mutual_fund", "Equity Scheme - Flexi Cap Fund", "mutual_fund"),
        ("mutual_fund", None, "mutual_fund"),
        ("etf", None, "etf"),
        ("stock", None, "stock"),
    ],
)
def test_instrument_kind_reads_etfs_from_the_amfi_category(asset_type, category, kind):
    assert instrument_kind(asset_type, category) == kind


def test_search_and_names_label_listed_etfs_as_etfs():
    rows = [
        ("INF204KB14I2", "mutual_fund", "NIFTYBEES", "NIPINDETFNIFTYBEES", "Other Scheme - Other  ETFs"),
        ("INF879O01027", "mutual_fund", "122639", "Parag Parikh Flexi Cap", "Equity Scheme - Flexi Cap Fund"),
    ]
    conn = FakeConn(lambda sql, params: rows)
    p = PostgresPrices("x", connect=lambda u: conn)
    assert [x.kind for x in p.search("nifty")] == ["etf", "mutual_fund"]
    assert p.search("nifty")[0].category == "Other Scheme - Other  ETFs"
    assert {i: x.kind for i, x in p.names(["INF204KB14I2", "INF879O01027"]).items()} == {
        "INF204KB14I2": "etf",
        "INF879O01027": "mutual_fund",
    }
