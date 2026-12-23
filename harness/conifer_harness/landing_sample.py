"""The landing page's sample, two randomly generated portfolios compared on real prices.

The page shows a saved picture of the report's first page, so loading it simulates nothing for the
sample. The full report is built only when a visitor opens it.
"""

from __future__ import annotations

from pathlib import Path

from conifer_harness import landing, services
from conifer_harness.adviser.report_view import finish
from conifer_harness.analysis import compare_portfolios

FOLDER = Path(__file__).resolve().parents[1] / "static" / "landing"
PAGE_FILE = FOLDER / "report-page.png"


def build_report() -> dict:
    """The full sample report, with its PDF. Reads prices and takes a few seconds."""
    current, model = landing.sample_portfolios()
    report = compare_portfolios(
        current,
        model,
        services.prices(),
        seed=landing.SAMPLE_SEED,
        risk_free=services.risk_free().rate,
        labels=landing.SAMPLE_LABELS,
    )
    return finish(
        report, list(landing.SAMPLE_TITLES), landing.SAMPLE_CLIENT, prepared_by="Conifer Wealth (sample)"
    )
