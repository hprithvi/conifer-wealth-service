"""Create the test advisers (confirmed, no email sent). Re-running is safe.

python harness/scripts/create_test_users.py [count]
"""

from __future__ import annotations

import sys

import _common  # noqa: F401

from conifer_harness.settings import get_settings
from conifer_harness.supa import AdminClient
from conifer_harness.testusers import test_emails


def main() -> None:
    s = get_settings()
    if s.supabase_service_role_key is None:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY is not set in .env")
    admin = AdminClient(s.supabase_url, s.supabase_service_role_key.get_secret_value())
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    for email in test_emails(count, s.test_user_domain):
        user = admin.ensure_user(email)
        print(f"ready: {email} ({user['id'][:8]}…)")


if __name__ == "__main__":
    main()
