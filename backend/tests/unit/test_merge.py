"""Reading several statements together: each reconciliation rule, on fake parsed statements."""

import pytest

from conifer.ingest.cas import DEMAT, FOLIO, fingerprint
from conifer.ingest.merge import MergeError, merge_statements

PAN_A, PAN_B = fingerprint("ABCDE1234F"), fingerprint("PQRSX9876Z")
ACCT_1, ACCT_2 = fingerprint("IN300000|10000001"), fingerprint("12081600|00002222")


def h(isin, value, held=FOLIO, account="", name=None):
    return {
        "id": "h", "isin": isin, "name": name or isin, "kind": "fund", "variant": "Direct Growth",
        "group": "Equity", "value": value, "included": True, "held": held, "account": account,
    }  # fmt: skip


def stmt(source, holdings, date="30-Nov-2026", owners=(PAN_A,), unmatched=(), skipped=(), warnings=()):
    return {
        "source": source, "statementDate": date, "holdings": list(holdings), "unmatched": list(unmatched),
        "skipped": list(skipped), "warnings": list(warnings), "owners": list(owners),
    }  # fmt: skip


def by_isin(merged):
    return {x["isin"]: x for x in merged["holdings"]}


def test_folio_in_cams_and_nsdl_counted_once_from_cams():
    cams = stmt("CAMS", [h("INF879O01027", 105_000)], date="20-Dec-2026")
    nsdl = stmt("NSDL", [h("INF879O01027", 100_000), h("INE040A01034", 50_000, DEMAT, ACCT_1)])
    m = by_isin(merge_statements([cams, nsdl]))
    assert m["INF879O01027"]["value"] == 105_000  # the CAMS figure, not 205,000
    assert m["INF879O01027"]["sources"] == "CAMS/KFintech"
    assert "counted once" in m["INF879O01027"]["note"]
    assert m["INE040A01034"]["value"] == 50_000 and m["INE040A01034"]["sources"] == "NSDL"


def test_demat_fund_units_are_added_to_folio_units():
    cams = stmt("CAMS", [h("INF879O01027", 100_000)])
    cdsl = stmt("CDSL", [h("INF879O01027", 100_000), h("INF879O01027", 30_000, DEMAT, ACCT_2)])
    m = by_isin(merge_statements([cams, cdsl]))
    assert m["INF879O01027"]["value"] == 130_000
    assert "folio units and demat units added" in m["INF879O01027"]["note"]


def test_stocks_in_different_demat_accounts_add_up():
    nsdl = stmt("NSDL", [h("INE040A01034", 50_000, DEMAT, ACCT_1)])
    cdsl = stmt("CDSL", [h("INE040A01034", 20_000, DEMAT, ACCT_2)])
    m = by_isin(merge_statements([nsdl, cdsl]))
    assert m["INE040A01034"]["value"] == 70_000 and m["INE040A01034"]["sources"] == "NSDL + CDSL"


def test_same_demat_account_in_nsdl_and_cdsl_statements_counted_once_from_the_later():
    nsdl = stmt("NSDL", [h("INE040A01034", 50_000, DEMAT, ACCT_1)], date="31-Oct-2026")
    cdsl = stmt("CDSL", [h("INE040A01034", 52_000, DEMAT, ACCT_1)], date="30-Nov-2026")
    m = by_isin(merge_statements([nsdl, cdsl]))
    assert m["INE040A01034"]["value"] == 52_000 and m["INE040A01034"]["sources"] == "CDSL"
    assert "same demat account" in m["INE040A01034"]["note"]


def test_folio_only_in_the_depository_statement_is_kept_and_flagged():
    cams = stmt("CAMS", [h("INF879O01027", 100_000)])
    nsdl = stmt("NSDL", [h("INF109K016L0", 40_000)])
    m = by_isin(merge_statements([cams, nsdl]))
    assert m["INF109K016L0"]["value"] == 40_000 and "only in the NSDL statement" in m["INF109K016L0"]["note"]


def test_without_cams_the_depository_folios_are_used():
    nsdl = stmt("NSDL", [h("INF879O01027", 100_000), h("INE040A01034", 50_000, DEMAT, ACCT_1)])
    m = merge_statements([nsdl])
    assert {x["isin"]: x["value"] for x in m["holdings"]} == {"INF879O01027": 100_000, "INE040A01034": 50_000}
    assert all(x["note"] == "" for x in m["holdings"])


@pytest.mark.parametrize(
    "sources", [("CAMS", "CAMS"), ("CAMS", "KFINTECH"), ("NSDL", "NSDL"), ("CAMS", "NSDL", "CDSL", "NSDL")]
)
def test_statements_that_would_double_count_are_refused(sources):
    with pytest.raises(MergeError):
        merge_statements([stmt(s, [h("INF879O01027", 1)]) for s in sources])


def test_dates_far_apart_and_different_investors_are_warned():
    cams = stmt("CAMS", [h("INF879O01027", 1)], date="20-Dec-2026", owners=(PAN_A,))
    nsdl = stmt("NSDL", [h("INE040A01034", 1, DEMAT, ACCT_1)], date="30-Sep-2026", owners=(PAN_B,))
    w = " ".join(merge_statements([cams, nsdl])["warnings"])
    assert "81 days apart" in w and "different investors" in w
    assert "ABCDE1234F" not in w and "PQRSX9876Z" not in w


def test_close_dates_and_same_investor_are_not_warned():
    cams = stmt("CAMS", [h("INF879O01027", 1)], date="20-Dec-2026")
    nsdl = stmt("NSDL", [h("INE040A01034", 1, DEMAT, ACCT_1)], date="30-Nov-2026")
    m = merge_statements([cams, nsdl])
    assert (
        m["warnings"] == [] and m["statementDate"] == "20-Dec-2026" and m["source"] == "CAMS/KFintech + NSDL"
    )


def test_statement_totals_unmatched_and_skipped_lines():
    cams = stmt(
        "CAMS", [h("INF879O01027", 100)], unmatched=[{"id": "u1", "raw": "X", "value": 5, "held": FOLIO}]
    )
    nsdl = stmt(
        "NSDL",
        [h("INF879O01027", 100), h("INE040A01034", 50, DEMAT, ACCT_1)],
        unmatched=[
            {"id": "u1", "raw": "X", "value": 5, "held": FOLIO},
            {"id": "u2", "raw": "Y", "value": 7, "held": DEMAT},
        ],
        skipped=[{"kind": "nps", "count": 1, "value": 9}],
    )
    m = merge_statements([cams, nsdl])
    assert [s["value"] for s in m["statements"]] == [100, 150]
    assert [u["id"] for u in m["unmatched"]] == ["s1-u1", "s2-u2"]  # NSDL's copy of the folio line dropped
    assert m["skipped"] == [{"kind": "nps", "count": 1, "value": 9}]
    assert len({x["id"] for x in m["holdings"]}) == len(m["holdings"])


def test_fingerprints_are_not_the_raw_values():
    assert fingerprint("ABCDE1234F") != "ABCDE1234F" and len(fingerprint("ABCDE1234F")) == 16
    assert fingerprint("abcde1234f ") == fingerprint("ABCDE1234F")
