"""Behaviour-only analytics.

Only events and properties on the allow-lists below can be sent. Anything about a portfolio
(fund names, ISINs, amounts, weights, scores, returns) is rejected before it leaves the server,
and tests fail if that ever changes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

ALLOWED_EVENTS = frozenset({
    "login",
    "logout",
    "session_timeout",
    "page_view",
    "element_click",
    "cas_uploaded",
    "cas_upload_failed",
    "holdings_confirmed",
    "manual_portfolio_created",
    "model_portfolio_run",
    "comparison_viewed",
    "report_downloaded",
    "portfolio_saved",
    "feedback_opened",
    "sample_report_viewed",
    "access_request_clicked",
    "access_request_sent",
})

ALLOWED_PROPERTIES = frozenset({
    "page",  # route name, e.g. "report"
    "element",  # fixed UI label, e.g. "download_pdf_button"
    "device_type",  # "mobile" | "tablet" | "desktop"
    "duration_seconds",
    "error_kind",  # e.g. "wrong_password"; never the message text
    "horizon_months",
    "audience",  # landing page version: "adviser" | "distributor" | "investor"
    "campaign",  # tag from an email link, e.g. "ria-jan"; never identifies a recipient
    "variant",  # email version, e.g. "a"
})

FORBIDDEN_HINTS = ("isin", "fund", "scheme", "amount", "value", "weight", "units", "pan",
                   "email", "phone", "return", "score", "holding", "name")


class AnalyticsViolation(ValueError):
    pass


def build_event(event: str, user_id: str, properties: dict[str, Any] | None = None) -> dict:
    """Validate and build an analytics event. Raises on anything not allow-listed."""
    if event not in ALLOWED_EVENTS:
        raise AnalyticsViolation(f"event not allowed: {event}")
    props = properties or {}
    bad = [k for k in props if k not in ALLOWED_PROPERTIES]
    if bad:
        raise AnalyticsViolation(f"properties not allowed: {sorted(bad)}")
    for key, val in props.items():
        if not isinstance(val, int | float | str | bool):
            raise AnalyticsViolation(f"property {key} must be a scalar")
        if isinstance(val, str) and len(val) > 64:
            raise AnalyticsViolation(f"property {key} is too long")
    if "@" in user_id:
        raise AnalyticsViolation("user_id must be the random analytics ID, not an email")
    return {"event": event, "distinct_id": user_id, "properties": dict(props)}


def track(event: str, user_id: str, properties: dict[str, Any] | None = None,
          sender: Callable[[dict], None] | None = None) -> dict:
    payload = build_event(event, user_id, properties)
    if sender is not None:
        sender(payload)
    return payload
