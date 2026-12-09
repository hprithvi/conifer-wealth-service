"""Checks against the real casparser-isin database, so an upgrade that changes it is noticed."""

import pytest

pytest.importorskip("casparser_isin")

from conifer.ingest.master import get_master  # noqa: E402


@pytest.mark.parametrize(("isin", "kind", "group", "variant"), [
    ("INF879O01027", "mutual_fund", "Flexi cap", "Direct · Growth"),
    ("INF879O01290", "mutual_fund", "Flexi cap", "Direct · IDCW"),  # category borrowed from sibling
    ("INF200K01T28", "mutual_fund", "Small cap", "Regular · Growth"),
    ("INE040A01034", "stock", "Stocks", ""),
    ("INF179K01CN1", "etf", "Gold", ""),
])
def test_known_isins(isin, kind, group, variant):
    inst = get_master().lookup(isin)
    assert (inst.kind, inst.group, inst.variant) == (kind, group, variant)


@pytest.mark.parametrize("renamed", [
    "ICICI Prudential Bluechip Fund - Direct Plan - Growth",
    "Kotak Emerging Equity Scheme - Direct Growth",
])
def test_renamed_funds_are_never_auto_matched_to_a_different_fund(renamed):
    assert get_master().resolver().resolve(renamed).match is None
