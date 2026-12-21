"""Print a fresh login code for one of the test advisers, to type into the app's login screen.

    python harness/scripts/test_login_code.py test-adviser-1@example.com

The code comes from Supabase (admin generate_link) and is checked by the normal login step,
so nothing in the app is bypassed. Works only for the test-adviser addresses.
"""

from __future__ import annotations

import sys

import _common  # noqa: F401

from conifer_harness.settings import get_settings
from conifer_harness.supa import AdminClient
from conifer_harness.testusers import is_test_email


def main() -> None:
    s = get_settings()
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    email = sys.argv[1].strip().lower()
    if not is_test_email(email, s.test_user_domain):
        raise SystemExit("Only test-adviser addresses can get a code this way.")
    if s.supabase_service_role_key is None:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY is not set in .env")
    admin = AdminClient(s.supabase_url, s.supabase_service_role_key.get_secret_value())
    if admin.find_user(email) is None:
        raise SystemExit("No such test user. Run create_test_users.py first.")
    print(admin.login_code(email))


if __name__ == "__main__":
    main()
