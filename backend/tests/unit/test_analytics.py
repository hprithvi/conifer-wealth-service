import pytest

from conifer.analytics import (
    ALLOWED_PROPERTIES,
    FORBIDDEN_HINTS,
    AnalyticsViolation,
    build_event,
    track,
)


def test_allowed_event_passes():
    e = build_event("report_downloaded", "a1b2c3", {"page": "report", "device_type": "mobile"})
    assert e["event"] == "report_downloaded"


def test_unknown_event_rejected():
    with pytest.raises(AnalyticsViolation):
        build_event("portfolio_value_changed", "a1b2c3")


@pytest.mark.parametrize("prop", ["isin", "fund_name", "amount", "weights", "score", "pan", "email"])
def test_portfolio_and_personal_properties_rejected(prop):
    with pytest.raises(AnalyticsViolation):
        build_event("cas_uploaded", "a1b2c3", {prop: "x"})


def test_allow_list_contains_no_portfolio_fields():
    # Fails if anyone adds a portfolio- or identity-related property to the allow-list.
    for prop in ALLOWED_PROPERTIES:
        assert not any(hint in prop for hint in FORBIDDEN_HINTS), prop


def test_email_as_user_id_rejected():
    with pytest.raises(AnalyticsViolation):
        build_event("login", "someone@example.com")


def test_nested_values_rejected():
    with pytest.raises(AnalyticsViolation):
        build_event("page_view", "a1b2c3", {"page": {"holdings": [1, 2]}})


def test_long_strings_rejected():
    with pytest.raises(AnalyticsViolation):
        build_event("page_view", "a1b2c3", {"page": "x" * 65})


def test_track_sends_validated_payload():
    sent = []
    track("model_portfolio_run", "a1b2c3", {"horizon_months": 12}, sender=sent.append)
    assert sent == [{"event": "model_portfolio_run", "distinct_id": "a1b2c3",
                     "properties": {"horizon_months": 12}}]
