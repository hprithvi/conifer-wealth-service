import pytest

from conifer.ingest.master import base_name, classify_fund, short_category


@pytest.mark.parametrize(
    ("raw", "short"),
    [
        ("Equity Scheme - Small Cap Fund", "Small cap"),
        ("Equity Scheme - Flexi Cap Fund", "Flexi cap"),
        ("Debt Scheme - Corporate Bond Fund", "Corporate bond"),
        ("Other Scheme - FoF Domestic", "FoF domestic"),
        ("Other Scheme - Other  ETFs", "Other ETFs"),
        (None, None),
    ],
)
def test_short_category(raw, short):
    assert short_category(raw) == short


def test_base_name_drops_plan_and_option_words():
    a = base_name("PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN GROWTH")
    b = base_name("PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN - IDCW PAYOUT")
    assert a == b == "parag parikh flexi cap fund"


def test_old_scheme_name_without_direct_is_regular():
    inst = classify_fund("X", "HDFC SMALL CAP FUND - GROWTH OPTION", "Equity Scheme - Small Cap Fund")
    assert (inst.plan, inst.option, inst.variant) == ("regular", "growth", "Regular · Growth")


def test_etf_vs_fund_of_funds():
    assert classify_fund("A", "HDFC GOLD ETF", None).kind == "etf"
    assert classify_fund("A", "HDFC GOLD ETF", None).group == "Gold"
    fof = classify_fund("B", "ICICI PRUDENTIAL GOLD ETF FOF - GROWTH", "Other Scheme - FoF Domestic")
    assert (fof.kind, fof.group) == ("mutual_fund", "FoF domestic")


def test_lookup_fund_with_category(master):
    inst = master.lookup("inf879o01027")  # case-insensitive
    assert (inst.kind, inst.variant, inst.group) == ("mutual_fund", "Direct · Growth", "Flexi cap")


def test_missing_category_is_borrowed_from_a_sibling_plan(master):
    inst = master.lookup("INF879O01290")
    assert (inst.variant, inst.group) == ("Direct · IDCW", "Flexi cap")


def test_missing_category_without_siblings_is_uncategorised(master):
    assert master.lookup("INF000X01001").group == "Uncategorised"


def test_lookup_stock_uses_issuer_and_symbol(master):
    inst = master.lookup("INE040A01034")
    assert (inst.kind, inst.name, inst.symbol, inst.group, inst.variant) == (
        "stock",
        "HDFC BANK LIMITED",
        "HDFCBANK",
        "Stocks",
        "",
    )


def test_bonds_and_unknown_isins_are_outside_the_analysis(master):
    assert master.lookup("INE001A07SC1") is None
    assert master.lookup("INE999Z01011") is None
    assert master.lookup(None) is None


def test_resolver_never_picks_a_variant_the_name_does_not_state(master):
    res = master.resolver().resolve("SBI Small Cap Fund - Regular")
    assert res.match is None
    assert {c.instrument.isin for c in res.candidates} >= {"INF200K01T28", "INF200K01T36"}
    assert "INF200K01T51" not in {c.instrument.isin for c in res.candidates}  # direct excluded


def test_resolver_auto_matches_only_near_exact_names(master):
    assert (
        master.resolver().resolve("Parag Parikh Flexi Cap Fund - Direct Plan Growth").match.isin
        == "INF879O01027"
    )
