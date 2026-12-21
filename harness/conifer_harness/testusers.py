"""Addresses of the seeded test advisers."""

from __future__ import annotations

import re

PREFIX = "test-adviser-"


def test_emails(count: int, domain: str) -> list[str]:
    return [f"{PREFIX}{n}@{domain}" for n in range(1, count + 1)]


def is_test_email(email: str, domain: str) -> bool:
    return (
        re.fullmatch(rf"{re.escape(PREFIX)}\d{{1,3}}@{re.escape(domain)}", email.strip().lower()) is not None
    )
