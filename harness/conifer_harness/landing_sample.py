"""The landing page's sample report, on a randomly generated portfolio and real prices. It is built only
when a visitor opens it."""

from __future__ import annotations

from conifer_harness import landing, services
from conifer_harness.analysis import analyse_portfolio
from conifer_harness.investor.report_view import finish


def build_report() -> dict:
    """The full sample report, with its PDF. Reads prices and takes a few seconds."""
    report = analyse_portfolio(
        landing.sample_portfolio(),
        services.prices(),
        seed=landing.SAMPLE_SEED,
        risk_free=services.risk_free().rate,
    )
    return finish(report, [landing.SAMPLE_TITLE], prepared_for="visitors (sample)")
