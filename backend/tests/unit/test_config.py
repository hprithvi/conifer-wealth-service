import pytest
from pydantic import ValidationError

from conifer.config import Settings

REQUIRED = {
    "DATABASE_URL": "postgresql://u:p@localhost:5432/db",
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_ANON_KEY": "anon",
    "SUPABASE_SERVICE_ROLE_KEY": "service",
}


def test_missing_secrets_refuse_to_start(monkeypatch):
    for key in REQUIRED:
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_load_from_environment(monkeypatch):
    for key, val in REQUIRED.items():
        monkeypatch.setenv(key, val)
    s = Settings(_env_file=None)
    assert s.otp_resend_cooldown_seconds == 60
    assert s.otp_expiry_seconds == 600
    assert s.session_idle_timeout_seconds == 3600
    assert s.session_idle_warning_seconds == 300
    assert s.feedback_email == "contact@coniferwealth.in"


def test_secrets_are_masked_when_printed(monkeypatch):
    for key, val in REQUIRED.items():
        monkeypatch.setenv(key, val)
    s = Settings(_env_file=None)
    assert "p@localhost" not in repr(s)
    assert "service" not in str(s.supabase_service_role_key)
