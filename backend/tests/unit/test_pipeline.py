"""The daily load, failure by failure. A small CSV source stands in for the real ones so each
scenario controls exactly what the "server" returns; the real parsers are tested on fixtures."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from conifer.data.amfi import clean_isin, parse_nav_text
from conifer.data.nse_index import parse_index_csv
from conifer.pipeline import __main__ as cli
from conifer.pipeline.calendar import is_trading_day, trading_days, trading_days_between
from conifer.pipeline.fetch import FetchResult, HttpFetcher
from conifer.pipeline.freshness import freshness
from conifer.pipeline.notify import LogNotifier, summarise
from conifer.pipeline.runner import RunConfig, run_all, run_source
from conifer.pipeline.sources import SOURCES, AmfiNav, NseIndices, Parsed, PriceRow, Source
from conifer.pipeline.store import Store

FIXTURES = __import__("pathlib").Path(__file__).parents[1] / "fixtures"
MON, TUE, WED, THU = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)
CFG = RunConfig(lookback_days=3, retries=3, backoff_seconds=(1, 2), max_runs=3)


class Csv(Source):
    """instrument,date,close lines; at least 3 rows."""

    name = "test"
    min_rows = 3

    def url(self, d):
        return f"test://{d.isoformat()}"

    def parse(self, text, d):
        rows = []
        for ln in text.strip().splitlines():
            i, ds, c = ln.split(",")
            rows.append(PriceRow(i, date.fromisoformat(ds), float(c)))
        return Parsed(rows)


def day(d, n=4, price=100.0):
    return FetchResult("ok", "\n".join(f"X{i},{d.isoformat()},{price + i}" for i in range(n)))


class Server:
    """Answers per date; a list of answers is used one call at a time."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, url):
        d = date.fromisoformat(url.removeprefix("test://"))
        self.calls.append(d)
        a = self.answers.get(d, FetchResult("not_published", detail="404"))
        return a.pop(0) if isinstance(a, list) else a


@pytest.fixture
def store():
    return Store.sqlite()


def run(store, server, today, final=False, sleeps=None):
    return run_source(
        Csv(),
        store,
        server,
        today,
        final=final,
        cfg=CFG,
        sleep=(sleeps.append if sleeps is not None else lambda s: None),
    )


# -- happy path and idempotency -----------------------------------------------------------


def test_loads_every_due_day_and_rerun_changes_nothing(store):
    server = Server({MON: day(MON), TUE: day(TUE), WED: day(WED)})
    r = run(store, server, WED)
    assert r.loaded == [(MON, 4), (TUE, 4), (WED, 4)] and r.alerts == []
    again = run(store, server, WED)
    assert again.loaded == [] and server.calls.count(WED) == 1  # ok days are not fetched again
    assert store.count_prices("test", WED) == 4


def test_reloading_a_day_replaces_rather_than_duplicates(store):
    store.load_day("test", MON, [PriceRow("X0", MON, 1.0), PriceRow("X1", MON, 2.0)], runs=1)
    store.load_day("test", MON, [PriceRow("X0", MON, 1.5)], runs=2)
    assert store.count_prices("test", MON) == 1


# -- retries and catch-up -----------------------------------------------------------------


def test_network_errors_are_retried_within_the_run(store):
    err = FetchResult("error", detail="ConnectTimeout")
    sleeps = []
    r = run(store, Server({WED: [err, err, day(WED)]}), WED, sleeps=sleeps)
    assert (WED, 4) in r.loaded and sleeps[-2:] == [1, 2]


def test_a_failed_day_is_caught_up_by_the_next_run(store):
    err = FetchResult("error", detail="HTTP 503")
    first = run(store, Server({MON: day(MON), TUE: err}), TUE)
    assert [d for d, _ in first.failed] == [TUE]
    second = run(store, Server({TUE: day(TUE), WED: day(WED)}), WED)
    assert [d for d, _ in second.loaded] == [TUE, WED]


def test_todays_file_not_published_yet_is_pending_and_not_an_alert(store):
    r = run(store, Server({MON: day(MON), TUE: day(TUE)}), WED, final=True)
    assert r.pending == [WED] and r.alerts == []
    assert store.log_entry("test", WED) == ("pending", 0)  # waiting does not use up a run


def test_morning_run_alerts_for_yesterday_still_missing(store):
    run(store, Server({MON: day(MON), TUE: day(TUE)}), WED)  # evening: WED pending
    r = run(store, Server({}), THU, final=True)  # morning: WED never came
    assert [d for d, _ in r.failed] == [WED]
    assert any("09 Dec 2026 not loaded yet" in a for a in r.alerts)


def test_evening_run_records_failures_without_alerting(store):
    r = run(store, Server({TUE: FetchResult("error", detail="HTTP 500")}), WED)
    assert r.failed and r.alerts == []


def test_gives_up_after_max_runs_and_stops_trying(store):
    server = Server({MON: day(MON), TUE: FetchResult("error", detail="HTTP 500"), WED: day(WED)})
    for _ in range(CFG.max_runs):
        r = run(store, server, WED)
    assert [d for d, _ in r.gave_up] == [TUE] and "gave up after 3 runs" in r.alerts[0]
    calls = server.calls.count(TUE)
    run(store, server, WED)
    assert server.calls.count(TUE) == calls


def test_holidays_and_weekends_are_never_fetched(store):
    server = Server({})
    run_source(
        Csv(),
        store,
        server,
        date(2026, 12, 28),
        final=False,
        cfg=RunConfig(lookback_days=5, retries=1),
        sleep=lambda s: None,
    )
    assert date(2026, 12, 25) not in server.calls  # Christmas
    assert date(2026, 12, 26) not in server.calls and date(2026, 12, 27) not in server.calls


# -- bad files are quarantined, never loaded ----------------------------------------------


def test_file_with_too_few_rows_is_quarantined(store):
    r = run(store, Server({WED: day(WED, n=2)}), WED, final=True)
    assert r.quarantined and store.count_prices("test", WED) == 0
    assert store.log_entry("test", WED)[0] == "quarantined"


def test_sudden_drop_in_rows_is_quarantined_and_old_data_kept(store):
    run(store, Server({MON: day(MON, n=10)}), MON)
    r = run(store, Server({TUE: day(TUE, n=5)}), TUE)
    assert "under 80%" in r.quarantined[0][1]
    assert store.count_prices("test", MON) == 10


def test_many_impossible_price_moves_quarantine_the_file(store):
    run(store, Server({MON: day(MON, price=100)}), MON)
    r = run(store, Server({TUE: day(TUE, price=1000)}), TUE)
    assert "moved more than 50%" in r.quarantined[0][1]


def test_file_for_the_wrong_date_is_quarantined(store):
    r = run(store, Server({WED: day(TUE)}), WED)
    assert "other dates" in r.quarantined[0][1]


def test_unreadable_file_is_quarantined(store):
    r = run(store, Server({WED: FetchResult("ok", "this is not,a csv")}), WED)
    assert "could not read" in r.quarantined[0][1]


def test_a_quarantined_day_is_retried_and_loads_once_fixed(store):
    run(store, Server({WED: day(WED, n=2)}), WED)
    r = run(store, Server({WED: day(WED)}), WED)
    assert r.loaded == [(WED, 4)]


def test_partial_write_rolls_back(store):
    with pytest.raises(Exception):  # noqa: B017,PT011 - the database's check constraint
        store.load_day("test", MON, [PriceRow("A", MON, 1.0), PriceRow("B", MON, -1.0)], runs=1)
    assert store.count_prices("test", MON) == 0 and store.log_entry("test", MON) is None


def test_one_source_crashing_does_not_stop_the_others(store):
    class Broken(Csv):
        name = "broken"

        def url(self, d):
            raise RuntimeError("bug")

    reports = run_all(
        [Broken(), Csv()], store, Server({WED: day(WED)}), WED, final=False, cfg=CFG, sleep=lambda s: None
    )
    assert "crashed" in reports[0].alerts[0] and (WED, 4) in reports[1].loaded


# -- what people see ----------------------------------------------------------------------


def test_summary_is_quiet_on_a_clean_evening_and_reports_in_the_morning(store):
    ok = run(store, Server({MON: day(MON), TUE: day(TUE), WED: day(WED)}), WED)
    assert summarise([ok], final=False) is None
    assert summarise([ok], final=True)[0] == "Conifer data load: all good"
    bad = run(store, Server({}), date(2026, 12, 11), final=True)  # Thursday's file never came
    subject, body = summarise([bad], final=True)
    assert subject.startswith("Conifer data load: 1 problem") and "Summary:" in body
    LogNotifier().send(subject, body)


def test_freshness_counts_trading_days_behind(store):
    store.load_day("amfi_nav", date(2026, 12, 1), [PriceRow("INF1", date(2026, 12, 1), 10.0)], runs=1)
    f = {x["source"]: x for x in freshness(store, date(2026, 12, 3))}
    assert f["amfi_nav"] == {
        "source": "amfi_nav",
        "prices_up_to": "2026-12-01",
        "trading_days_behind": 1,
        "stale": False,
    }
    assert f["nse_bhav"]["stale"] is True
    late = {x["source"]: x for x in freshness(store, date(2026, 12, 8))}["amfi_nav"]
    assert late["trading_days_behind"] == 4 and late["stale"] is True


# -- calendar -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("d", "trading"),
    [
        (date(2026, 1, 15), False),  # added by NSE circular in January
        (date(2026, 12, 25), False),
        (date(2026, 12, 26), False),  # Saturday
        (date(2026, 11, 8), True),  # Sunday, Muhurat trading
        (date(2026, 12, 9), True),
    ],
)
def test_calendar(d, trading):
    assert is_trading_day(d) is trading


def test_trading_day_counts():
    assert len([d for d in trading_days(date(2026, 1, 1), date(2026, 12, 31)) if d.weekday() < 5]) == 261 - 16
    assert trading_days_between(date(2026, 12, 24), date(2026, 12, 28)) == 1


# -- downloads ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (200, "a,b,c\n" * 10, "ok"),
        (404, "", "not_published"),
        (200, "", "not_published"),
        (503, "", "error"),
        (403, "denied", "error"),
    ],
)
def test_http_fetcher_tells_not_published_from_broken(status, body, kind):
    client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(status, text=body)))
    assert HttpFetcher(client)("https://x").kind == kind


def test_http_fetcher_network_failure_is_an_error():
    def boom(req):
        raise httpx.ConnectTimeout("slow")

    assert HttpFetcher(httpx.Client(transport=httpx.MockTransport(boom)))("https://x").kind == "error"


# -- real parsers on fixtures -------------------------------------------------------------


def test_amfi_parser_cleans_isins_and_counts_bad_navs():
    f = parse_nav_text((FIXTURES / "amfi_nav_sample.txt").read_text())
    assert len(f.rows) == 4 and f.bad_values == 1
    by_code = {r.scheme_code: r for r in f.rows}
    assert by_code["125494"].isins == ("INF200K01T28",)  # lower case fixed, NOTAPP dropped
    assert by_code["125497"].isins == ("INF200K01T51",)  # IINF prefix fixed
    assert by_code["122640"].isins == ("INF879O01290", "INF879O01308")
    assert by_code["122639"].nav_date == date(2026, 12, 1)


def test_amfi_source_gives_each_isin_the_schemes_nav():
    p = AmfiNav().parse((FIXTURES / "amfi_nav_sample.txt").read_text(), date(2026, 12, 1))
    navs = {r.instrument: r.close for r in p.rows}
    assert navs["INF879O01290"] == navs["INF879O01308"] == 34.5678
    assert p.dropped == 1 and "unreadable" in p.notes[0]


def test_amfi_parser_rejects_a_file_without_header():
    with pytest.raises(ValueError, match="Scheme Code"):
        parse_nav_text("<html>Service unavailable</html>")


@pytest.mark.parametrize(
    ("raw", "clean"),
    [("NOTAPP", None), ("NA", None), ("iinf1", None), (" inf879o01027 ", "INF879O01027"), (None, None)],
)
def test_clean_isin(raw, clean):
    assert clean_isin(raw) == clean


def test_index_source_keeps_benchmarks_with_dividend_yield():
    text = (FIXTURES / "ind_close_all_sample.csv").read_text()
    assert len(parse_index_csv(text)) == 3
    src = NseIndices()
    p = src.parse(text, date(2026, 12, 1))
    by = {r.instrument: r for r in p.rows}
    assert by["NIFTY 50"].close == 26088.75 and by["NIFTY 50"].div_yield == 1.21
    assert by["NIFTY 500"].div_yield is None
    assert src.validate(p, date(2026, 12, 1), None, {}) == []
    nifty_only = Parsed([by["NIFTY 50"]])
    assert any("NIFTY 500" in x for x in src.validate(nifty_only, date(2026, 12, 1), None, {}))


def test_bhav_source_on_fixture():
    p = SOURCES["nse_bhav"].parse((FIXTURES / "sec_bhavdata_sample.csv").read_text(), date(2026, 1, 8))
    assert all(r.trade_date == date(2026, 1, 8) for r in p.rows)
    assert "20MICRONS" in {r.instrument for r in p.rows}
    assert len({r.instrument for r in p.rows}) == len(p.rows)


def test_source_urls():
    d = date(2026, 12, 1)
    assert SOURCES["nse_bhav"].url(d).endswith("sec_bhavdata_full_01122026.csv")
    assert SOURCES["nse_index"].url(d).endswith("ind_close_all_01122026.csv")
    assert "frmdt=01-Dec-2026&todt=01-Dec-2026" in SOURCES["amfi_nav"].url(d)


# -- command line -------------------------------------------------------------------------


def test_cli_run_and_status(tmp_path, monkeypatch, capsys):
    db = tmp_path / "m.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    monkeypatch.setattr(cli, "today_ist", lambda: date(2026, 12, 1))
    text = (FIXTURES / "ind_close_all_sample.csv").read_text()

    def fake_server(
        url,
    ):  # every day's file, with that day's date inside (a fresh database catches up 30 days)
        ddmmyyyy = url.rsplit("_", 1)[1].removesuffix(".csv")
        return FetchResult("ok", text.replace("01-12-2026", f"{ddmmyyyy[:2]}-{ddmmyyyy[2:4]}-{ddmmyyyy[4:]}"))

    monkeypatch.setattr(cli, "HttpFetcher", lambda: fake_server)
    sent = []
    monkeypatch.setattr(
        cli, "notifier_from_env", lambda: type("N", (), {"send": lambda s, a, b: sent.append(a)})()
    )
    assert cli.main(["run", "--source", "nse_index"]) == 0
    assert cli.main(["status"]) == 0
    assert '"prices_up_to": "2026-12-01"' in capsys.readouterr().out
    assert cli.main(["run", "--source", "nse_index", "--final"]) == 0 and sent == [
        "Conifer data load: all good"
    ]


def test_cli_needs_a_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cli.main(["status"]) == 2


def test_store_rejects_unknown_urls():
    with pytest.raises(ValueError):
        Store.from_url("mysql://x")
