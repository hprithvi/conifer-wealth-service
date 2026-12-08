from conifer.resolver.fuzzy import Instrument, Resolver, detect_option, detect_plan, normalise

MASTER = [
    Instrument("INF209K01VA1", "Aditya Birla Sun Life Manufacturing Equity Fund - Direct Plan - Growth",
               "direct", "growth"),
    Instrument("INF209K01UZ8", "Aditya Birla Sun Life Manufacturing Equity Fund - Regular Plan - Growth",
               "regular", "growth"),
    Instrument("INF209K01VB9", "Aditya Birla Sun Life Manufacturing Equity Fund - Direct Plan - IDCW",
               "direct", "idcw"),
    Instrument("INF200K01RJ1", "SBI Small Cap Fund - Direct Plan - Growth", "direct", "growth"),
    Instrument("INE002A01018", "Reliance Industries Limited"),
]


def test_normalise_expands_abbreviations():
    assert "sun life" in normalise("Aditya Birla SL Mfg. Equity Fund(G)-Direct Plan")
    assert "manufacturing" in normalise("ABSL Mfg Equity")
    assert "growth" in normalise("XYZ Fund (G)")


def test_detect_plan_and_option():
    assert detect_plan("ABSL Mfg Equity Fund(G)-Direct Plan") == "direct"
    assert detect_plan("Some Fund Regular Growth") == "regular"
    assert detect_option("Some Fund - Dividend Payout") == "idcw"
    assert detect_option("Some Fund") is None


def test_exact_isin_wins():
    r = Resolver(MASTER).resolve("inf200k01rj1")
    assert r.match is not None and r.match.isin == "INF200K01RJ1"


def test_abbreviated_bank_style_name_resolves_to_right_variant():
    r = Resolver(MASTER).resolve("Aditya Birla SL Mfg. Equity Fund(G)-Direct Plan")
    assert r.match is not None
    assert r.match.isin == "INF209K01VA1"


def test_plan_filter_excludes_wrong_plan():
    r = Resolver(MASTER).resolve("Aditya Birla SL Mfg Equity Regular Growth")
    assert r.match is not None and r.match.plan == "regular"
    assert all(c.instrument.plan != "direct" for c in r.candidates)


def test_missing_option_never_auto_picks_a_fund_variant():
    r = Resolver(MASTER).resolve("Aditya Birla Sun Life Manufacturing Equity Direct")
    assert r.match is None
    assert len(r.candidates) >= 2


def test_stock_resolves_without_plan_or_option():
    r = Resolver(MASTER).resolve("Reliance Industries Ltd")
    assert r.match is not None and r.match.isin == "INE002A01018"


def test_nonsense_query_returns_no_match():
    r = Resolver(MASTER).resolve("Totally Unknown Thing")
    assert r.match is None


def test_low_scores_are_not_auto_selected():
    r = Resolver(MASTER, threshold=99.9).resolve("SBI Smal Cap Direct Growth")  # typo
    assert r.match is None
    assert r.candidates[0].instrument.isin == "INF200K01RJ1"
