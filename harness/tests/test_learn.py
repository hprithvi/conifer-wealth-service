"""The education page's sentences against its own figures, and the methods page against the code."""

import re
from datetime import date
from pathlib import Path

from conifer_harness import analysis, issues, learn
from conifer_harness import asset_history as h
from conifer_harness.findings import ALIKE

BY = {a.name: a for a in h.ASSETS}
LESSONS = dict(h.LESSONS)
METHOD = learn.METHOD_FILE.read_text(encoding="utf-8")


def test_the_leaders_are_the_ones_named():
    said = {
        "Government bonds": [2016],
        "Small caps": [2017, 2021, 2023, 2024],
        "Gold": [2018, 2019, 2020, 2022],
        "Silver": [2025],
    }
    for name, years in said.items():
        for y in years:
            assert h.ranked(y)[0][0] == name, y
            assert str(y) in LESSONS["The leader kept changing"]
    assert sorted(y for years in said.values() for y in years) == list(h.YEARS)


def test_every_figure_in_the_lessons_is_in_the_data():
    known = {abs(v) for a in h.ASSETS for v in [*a.returns.values(), a.fall]} | {120}
    for title, text in h.LESSONS:
        for number in re.findall(r"(\d+(?:\.\d+)?)%", text):
            assert float(number) in known, (title, number)
    small, bonds = BY["Small caps"], BY["Government bonds"]
    assert (BY["Large caps"].worst()[1], BY["Large caps"].best()[1]) == (4.4, 30.3)
    assert (small.worst()[1], small.best()[1]) == (-26.1, 63.3)
    assert round((1 / (1 + small.fall / 100) - 1) * 100) == 120
    assert bonds.worst()[1] > 0 and bonds.fall == max(a.fall for a in h.ASSETS)


def test_growth_compounds():
    large = BY["Large caps"]
    assert len(large.growth()) == 11 and abs(large.growth()[1] - 104.4) < 1e-9
    assert abs((1 + large.yearly() / 100) ** 10 * 100 - large.growth()[-1]) < 1e-6
    assert not BY["Silver"].complete and list(BY["Silver"].returns) == [2023, 2024, 2025]


def test_the_three_groups_are_covered_and_no_recent_price_is_shown():
    assert {a.group for a in h.ASSETS} == {"Equity", "Metals", "Debt"}
    assert (date(2026, 12, 31) - date(max(h.YEARS), 12, 31)).days >= 30
    assert "education only" in h.BANNER and "isn't advice" in h.BANNER
    assert all(a.url.startswith("https://") for a in h.ASSETS)


def test_the_chart_leaves_out_assets_without_all_the_years():
    assert [t.name for t in learn.growth_chart().data] == [a.name for a in h.ASSETS if a.complete]


def test_the_methods_page_matches_the_code():
    from conifer.engine import quality, returns, simulation

    assert f"blocks of {simulation.simulate.__defaults__[1]} days" in METHOD
    assert f"**Repeat {simulation.simulate.__defaults__[0]:,} times**" in METHOD
    assert f"counts as {simulation.TRADING_DAYS_PER_MONTH} trading days" in METHOD
    assert f"**{ALIKE:.2f} or higher**" in METHOD
    assert f"**{issues.MIN_PULL * 100:.1f} points or more**" in METHOD
    assert f"up to {analysis.MAX_FILL_DAYS} trading days" in METHOD
    assert f"stopped more than {analysis.STALE_DAYS} days before" in METHOD
    assert f"more than {returns.MAX_RETURN_GAP_DAYS} calendar days" in METHOD
    rules = quality.QualityRules()
    assert f"under {rules.min_history_days} days" in METHOD and f"above {rules.max_daily_move:.0%}" in METHOD
    assert analysis.HISTORY_YEARS == 3 and "up to three years of daily" in METHOD


def test_the_methods_page_says_what_is_and_isnt_stored():
    for words in ("ISIN and percentage weight", "CAS file and its password", "PAN", "rupee values", "seed",
                  "12 months", "isn't an investment adviser"):  # fmt: skip
        assert words in METHOD
    for link in re.findall(r"\]\(#([a-z-]+)\)", METHOD):
        titles = re.findall(r"^#+ (.+)$", METHOD, re.M)
        assert link in {re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-") for t in titles}, link


def test_the_methods_file_ships_with_the_app():
    root = Path(__file__).parents[2]
    assert learn.METHOD_FILE.is_relative_to(root / "harness")
