from conifer.engine.compare import RiskProfile, Verdict, compare

CURRENT = RiskProfile(annual_volatility=0.18, p10_return=-0.10, max_drawdown=0.30, diversification=60)


def test_clearly_riskier_model():
    model = RiskProfile(0.25, -0.20, 0.40, 40)
    r = compare(model, CURRENT)
    assert r.verdict is Verdict.MORE
    assert len(r.worse_on) == 4


def test_clearly_safer_model():
    model = RiskProfile(0.12, -0.05, 0.20, 80)
    assert compare(model, CURRENT).verdict is Verdict.LESS


def test_small_differences_are_similar():
    model = RiskProfile(0.182, -0.101, 0.305, 61)
    r = compare(model, CURRENT)
    assert r.verdict is Verdict.SIMILAR
    assert r.worse_on == [] and r.better_on == []


def test_mixed_signals_are_similar():
    model = RiskProfile(0.25, -0.05, 0.40, 80)  # 2 worse, 2 better
    r = compare(model, CURRENT)
    assert r.verdict is Verdict.SIMILAR
    assert "different directions" in r.sentence
    assert "is about as risky as the current one." in r.sentence


def test_worst_case_only_uses_p10():
    model = RiskProfile(0.10, -0.20, 0.10, 90)  # safer on everything except the bad case
    assert compare(model, CURRENT).verdict is Verdict.LESS
    assert compare(model, CURRENT, worst_case_only=True).verdict is Verdict.MORE


def test_sentence_wording_is_fixed():
    model = RiskProfile(0.25, -0.20, 0.40, 40)
    assert compare(model, CURRENT).sentence == (
        "Based on past data, the model portfolio is more risky than the current one. "
        "It scores worse on volatility, bad-case (10th percentile) return, largest past fall "
        "and diversification. This is analysis, not investment advice."
    )


def test_sentence_never_gives_advice():
    for model in [RiskProfile(0.25, -0.2, 0.4, 40), RiskProfile(0.1, -0.05, 0.2, 80),
                  RiskProfile(0.18, -0.1, 0.3, 60)]:
        s = compare(model, CURRENT).sentence.lower()
        for word in ("should", "recommend", "buy", "sell", "switch"):
            assert word not in s
