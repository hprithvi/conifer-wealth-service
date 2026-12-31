"""Link tags, landing events and access requests, against a fake HTTP server."""

import importlib.util
import json
import sys
import time
from pathlib import Path

import httpx
import pytest

from conifer_harness.interest import (
    AUDIENCES,
    CLICKED,
    ROLES,
    SAMPLE,
    SENT,
    VIEWED,
    InterestClient,
    InterestError,
    LinkTags,
    read_tags,
)
from conifer_harness.supa import EMAIL

SQL = (Path(__file__).parents[2] / "backend" / "conifer" / "db" / "005_interest.sql").read_text()
SQL_006 = (Path(__file__).parents[2] / "backend" / "conifer" / "db" / "006_investors.sql").read_text()
TAGS = LinkTags("investor", "ria-jan", "a")


def client(status=204, error=None):
    calls = []

    def handler(request):
        if error:
            raise error
        calls.append((request.url.path, json.loads(request.content), dict(request.headers)))
        return httpx.Response(status)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    return InterestClient("https://x.supabase.co/", "sb_publishable_k", http), calls


def test_tags_from_a_link():
    assert read_tags({"for": "Investor", "c": "RIA-Jan", "v": "a"}) == TAGS
    assert read_tags({}) == LinkTags("investor", "", "")


@pytest.mark.parametrize("bad", ["someone@example.com", "<b>x</b>", "two words", "-x", "a" * 33, "é"])
def test_unexpected_tags_are_dropped(bad):
    assert read_tags({"for": bad, "c": bad, "v": bad}) == LinkTags("investor", "", "")


def test_an_event_carries_only_the_tags():
    c, calls = client()
    c.record(VIEWED, TAGS)
    c.pool.shutdown(wait=True)
    [(path, body, headers)] = calls
    assert path == "/rest/v1/rpc/record_landing_event" and headers["apikey"] == "sb_publishable_k"
    assert body == {
        "p_event": "page_view",
        "p_audience": "investor",
        "p_campaign": "ria-jan",
        "p_variant": "a",
    }


@pytest.mark.parametrize("kw", [{"status": 500}, {"error": httpx.ConnectError("down")}])
def test_a_failed_event_is_quiet_but_a_failed_request_is_not(kw):
    c, _ = client(**kw)
    c._send(VIEWED, {"audience": "adviser", "campaign": "", "variant": ""})
    with pytest.raises(InterestError, match="couldn't be saved.*contact@coniferwealth.in"):
        c.request_access("a@example.com", "investor", "", TAGS)


def test_request_access_sends_clean_values():
    c, calls = client()
    c.request_access("  New.Adviser@Example.com ", "investor", " hello ", TAGS)
    [(path, body, _)] = calls
    assert path == "/rest/v1/rpc/request_access"
    assert body["p_email"] == "new.adviser@example.com" and body["p_note"] == "hello"
    assert body["p_campaign"] == "ria-jan" and body["p_role"] == "investor"


@pytest.mark.parametrize(
    "email,role,note",
    [("nope", "investor", ""), ("a@example.com", "boss", ""), ("a@example.com", "investor", "x" * 501)],
)
def test_bad_requests_never_leave_the_app(email, role, note):
    c, calls = client()
    with pytest.raises(InterestError):
        c.request_access(email, role, note, TAGS)
    assert not calls


def test_the_database_accepts_the_same_events():
    for event in (VIEWED, SAMPLE, CLICKED, SENT):
        assert f"'{event}'" in SQL
    for word in (*AUDIENCES, *ROLES):
        assert f"'{word}'" in SQL_006


def test_report_table():
    scripts = Path(__file__).parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location("interest_report", scripts / "interest_report.py")
        report = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report)
    finally:
        sys.path.remove(str(scripts))
    _, untagged, tagged = report.table(
        [
            ("adviser", "ria-jan", "a", VIEWED, 40),
            ("adviser", "ria-jan", "a", SENT, 3),
            ("adviser", "", "", SENT, 1),
        ]
    )
    assert tagged.split() == ["ria-jan", "a", "adviser", "40", "0", "0", "3", "7.5%"]
    assert untagged.split()[-1] == "-"  # no visits, so no rate


def test_a_long_bad_address_is_refused_quickly():
    start = time.perf_counter()
    assert not EMAIL.match("!@" + "!." * 50_000)
    assert time.perf_counter() - start < 1
    assert EMAIL.match("first.last@mail.example.co.in") and not EMAIL.match("a@example")
