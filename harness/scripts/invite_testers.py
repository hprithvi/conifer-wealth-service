"""Invite testers: create confirmed accounts so they can log in with an emailed code.

    python harness/scripts/invite_testers.py alice@example.org bob@example.org

No email is sent by this script. Each tester then opens the app, enters their address and gets
their code by email. The app is invite-only (ALLOW_SIGNUP is off), so nobody else can sign up.
Re-running is safe.
"""

from __future__ import annotations

import sys

import _common  # noqa: F401

from conifer_harness.settings import get_settings
from conifer_harness.supa import EMAIL, AdminClient


def main() -> None:
    emails = [e.strip().lower() for e in sys.argv[1:]]
    if not emails:
        raise SystemExit(__doc__)
    bad = [e for e in emails if not EMAIL.match(e)]
    if bad:
        raise SystemExit(f"Not valid email addresses: {', '.join(bad)}")
    s = get_settings()
    if s.supabase_service_role_key is None:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY is not set in .env")
    admin = AdminClient(s.supabase_url, s.supabase_service_role_key.get_secret_value())
    for email in emails:
        admin.ensure_user(email)
        print(f"invited: {email}")


if __name__ == "__main__":
    main()
