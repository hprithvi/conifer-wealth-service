import numpy as np
import pandas as pd

from conifer.engine.quality import QualityRules, Severity, check_series, longest_flat_run
from tests.conftest import make_prices


def checks(report):
    return {(i.check, i.severity) for i in report.issues}


def test_clean_series_has_no_issues():
    report = check_series("X", make_prices(10))
    assert report.usable
    assert report.issues == []


def test_short_history_blocks():
    report = check_series("X", make_prices(10, days=100))
    assert ("short_history", Severity.BLOCK) in checks(report)
    assert not report.usable


def test_non_positive_price_blocks():
    s = make_prices(10)
    s.iloc[50] = 0.0
    assert ("non_positive_price", Severity.BLOCK) in checks(check_series("X", s))


def test_duplicate_dates_block():
    s = make_prices(10)
    s = pd.concat([s, s.iloc[[5]]]).sort_index()
    assert ("duplicate_dates", Severity.BLOCK) in checks(check_series("X", s))


def test_unsorted_dates_block():
    s = make_prices(10).iloc[::-1]
    assert ("unsorted_dates", Severity.BLOCK) in checks(check_series("X", s))


def test_too_many_missing_values_block():
    s = make_prices(10)
    s.iloc[:60] = np.nan
    assert ("missing_values", Severity.BLOCK) in checks(check_series("X", s))


def test_few_missing_values_warn_only():
    s = make_prices(10)
    s.iloc[100] = np.nan
    report = check_series("X", s)
    assert ("missing_values", Severity.WARN) in checks(report)
    assert report.usable


def test_extreme_move_warns():
    s = make_prices(10)
    s.iloc[200:] = s.iloc[200:] * 1.5  # a 50% jump, like an unadjusted bonus issue
    assert ("extreme_move", Severity.WARN) in checks(check_series("X", s))


def test_date_gap_warns():
    s = make_prices(10)
    before, after = s.index[299], s.index[315]
    s = s.drop(s.index[300:315])
    issues = check_series("X", s)
    assert ("date_gap", Severity.WARN) in checks(issues)
    note = next(i.detail for i in issues.issues if i.check == "date_gap")
    assert f"{before:%Y-%m-%d} to {after:%Y-%m-%d}" in note


def test_stale_prices_warn():
    s = make_prices(10)
    s.iloc[400:410] = s.iloc[400]
    assert ("stale_prices", Severity.WARN) in checks(check_series("X", s))


def test_non_date_index_blocks():
    s = pd.Series([1.0, 2.0, 3.0])
    assert ("date_index", Severity.BLOCK) in checks(check_series("X", s))


def test_rules_are_configurable():
    s = make_prices(10, days=300)
    assert check_series("X", s, QualityRules(min_history_days=500)).usable is False
    assert check_series("X", s, QualityRules(min_history_days=200)).usable is True


def test_longest_flat_run():
    assert longest_flat_run(pd.Series([1, 1, 2, 2, 2, 3])) == 3
    assert longest_flat_run(pd.Series([], dtype=float)) == 0
