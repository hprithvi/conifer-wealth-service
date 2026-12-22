from conifer_harness.landing import SAMPLE_POOL
from conifer_harness.sample_cas import SAMPLE_ETF, read_sample


def test_sample_statement_reads_like_a_real_one():
    r = read_sample()
    assert r["sample"] is True
    assert r["source"] == "CAMS/KFintech + NSDL"
    assert not r["unmatched"] and not r["skipped"]
    assert len(r["holdings"]) == 6
    assert {h["kind"] for h in r["holdings"]} == {"mutual_fund", "stock", "etf"}
    allowed = {*SAMPLE_POOL["fund"], *SAMPLE_POOL["stock"], SAMPLE_ETF}
    assert {h["isin"] for h in r["holdings"]} <= allowed
    assert all(h["value"] > 0 and h["included"] for h in r["holdings"])


def test_sample_statement_is_the_same_every_time_and_has_no_personal_details():
    a, b = read_sample(), read_sample()
    assert a == b
    text = repr(a)
    assert "Sample Investor" not in text and "AAAPA0000A" not in text and "SAMPLE/1" not in text
