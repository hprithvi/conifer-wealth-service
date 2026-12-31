"""A small Supabase client over httpx: email-code login, the REST API, and admin calls for tests.

Everything a user does goes through their own access token, so Postgres row-level security
decides what they can see. The admin client (service-role key) is used only by the scripts and
the live tests, to create test users and fetch their login codes; the app never uses it.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

TIMEOUT = httpx.Timeout(20.0)
# No dots inside a domain part, so there is only one way to match and a long bad address fails fast.
EMAIL = re.compile(r"^[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+$")


class AuthError(Exception):
    """A login step failed. The message is safe to show to the user."""


class RestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"{status}: {message}")
        self.status = status


@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str
    expires_at: float  # unix seconds
    user_id: str
    email: str

    def expiring(self, within_seconds: float = 60.0) -> bool:
        return time.time() >= self.expires_at - within_seconds


def _key_headers(key: str) -> dict[str, str]:
    """Headers for an API key. Legacy keys are JWTs and also go in Authorization; the newer
    sb_publishable_/sb_secret_ keys go in apikey only and the gateway does the rest."""
    headers = {"apikey": key}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _error_text(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return r.text[:200]
    if isinstance(body, dict):
        for k in ("msg", "message", "error_description", "error", "hint"):
            if body.get(k):
                return str(body[k])
    return str(body)[:200]


def _session(body: dict) -> Session:
    user = body.get("user") or {}
    expires_at = body.get("expires_at") or (time.time() + float(body.get("expires_in") or 3600))
    return Session(
        body["access_token"],
        body["refresh_token"],
        float(expires_at),
        str(user.get("id", "")),
        str(user.get("email", "")),
    )


class AuthClient:
    """Login with an emailed 6-digit code (Supabase "email OTP")."""

    def __init__(
        self, url: str, anon_key: str, client: httpx.Client | None = None, allow_signup: bool = False
    ):
        self.base = url.rstrip("/") + "/auth/v1"
        self.headers = _key_headers(anon_key)
        self.http = client or httpx.Client(timeout=TIMEOUT)
        # Invite-only by default: a code is sent only to addresses that already have an account
        # (created with scripts/invite_testers.py), so a stranger with the link can't sign up.
        self.allow_signup = allow_signup

    def send_code(self, email: str) -> None:
        email = email.strip().lower()
        if not EMAIL.match(email):
            raise AuthError("Enter a valid email address.")
        r = self.http.post(
            f"{self.base}/otp", headers=self.headers, json={"email": email, "create_user": self.allow_signup}
        )
        if r.status_code == 422 and not self.allow_signup and "signup" in _error_text(r).lower():
            raise AuthError("This email hasn't been invited to the test. Ask Conifer for an invite.")
        if r.status_code == 429:
            raise AuthError("Too many codes requested. Wait a minute and try again.")
        if r.status_code >= 400:
            raise AuthError(f"Couldn't send the code: {_error_text(r)}")

    def verify_code(self, email: str, code: str) -> Session:
        code = code.strip()
        if not re.fullmatch(r"\d{6}", code):
            raise AuthError("The code is 6 digits.")
        r = self.http.post(
            f"{self.base}/verify",
            headers=self.headers,
            json={"type": "email", "email": email.strip().lower(), "token": code},
        )
        if r.status_code >= 400:
            raise AuthError("That code is wrong or has expired. Request a new one.")
        return _session(r.json())

    def refresh(self, session: Session) -> Session:
        r = self.http.post(
            f"{self.base}/token",
            params={"grant_type": "refresh_token"},
            headers=self.headers,
            json={"refresh_token": session.refresh_token},
        )
        if r.status_code >= 400:
            raise AuthError("Your session has ended. Log in again.")
        return _session(r.json())

    def sign_out(self, session: Session) -> None:
        """Revokes the refresh token on the server. Errors are ignored: the app forgets the
        session either way."""
        try:
            self.http.post(
                f"{self.base}/logout",
                headers={**self.headers, "Authorization": f"Bearer {session.access_token}"},
            )
        except httpx.HTTPError:
            pass


class Rest:
    """PostgREST calls made as the logged-in user."""

    def __init__(self, url: str, anon_key: str, session: Session, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/rest/v1"
        self.headers = {**_key_headers(anon_key), "Authorization": f"Bearer {session.access_token}"}
        self.http = client or httpx.Client(timeout=TIMEOUT)

    def _check(self, r: httpx.Response) -> Any:
        if r.status_code >= 400:
            raise RestError(r.status_code, _error_text(r))
        return r.json() if r.content else []

    def select(self, table: str, params: dict[str, str] | None = None) -> list[dict]:
        return self._check(
            self.http.get(
                f"{self.base}/{table}", headers=self.headers, params={"select": "*", **(params or {})}
            )
        )

    def insert(self, table: str, rows: dict | list[dict]) -> list[dict]:
        return self._check(
            self.http.post(
                f"{self.base}/{table}", json=rows, headers={**self.headers, "Prefer": "return=representation"}
            )
        )

    def update(self, table: str, filters: dict[str, str], values: dict) -> list[dict]:
        return self._check(
            self.http.patch(
                f"{self.base}/{table}",
                params=filters,
                json=values,
                headers={**self.headers, "Prefer": "return=representation"},
            )
        )

    def rpc(self, function: str, args: dict | None = None) -> Any:
        return self._check(
            self.http.post(f"{self.base}/rpc/{function}", json=args or {}, headers=self.headers)
        )

    def delete(self, table: str, filters: dict[str, str]) -> list[dict]:
        if not filters:
            raise ValueError("refusing to delete without a filter")
        return self._check(
            self.http.delete(
                f"{self.base}/{table}",
                params=filters,
                headers={**self.headers, "Prefer": "return=representation"},
            )
        )


class AdminClient:
    """Service-role calls, for creating test users and getting their login codes. Never used by
    the app."""

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/auth/v1/admin"
        self.headers = _key_headers(service_key)
        self.http = client or httpx.Client(timeout=TIMEOUT)

    def find_user(self, email: str) -> dict | None:
        email = email.lower()
        page = 1
        while True:
            r = self.http.get(
                f"{self.base}/users", headers=self.headers, params={"page": page, "per_page": 200}
            )
            if r.status_code >= 400:
                raise AuthError(f"Couldn't list users: {_error_text(r)}")
            users = r.json().get("users") or []
            for u in users:
                if (u.get("email") or "").lower() == email:
                    return u
            if len(users) < 200:
                return None
            page += 1

    def ensure_user(self, email: str) -> dict:
        """Create a confirmed user (no email is sent), or return the existing one."""
        existing = self.find_user(email)
        if existing:
            return existing
        r = self.http.post(
            f"{self.base}/users", headers=self.headers, json={"email": email.lower(), "email_confirm": True}
        )
        if r.status_code >= 400:
            raise AuthError(f"Couldn't create {email}: {_error_text(r)}")
        return r.json()

    def login_code(self, email: str) -> str:
        """A fresh 6-digit login code for this user, the same one the email would carry.
        No email is sent. The code is then used with AuthClient.verify_code, the normal path."""
        r = self.http.post(
            f"{self.base}/generate_link",
            headers=self.headers,
            json={"type": "magiclink", "email": email.lower()},
        )
        if r.status_code >= 400:
            raise AuthError(f"Couldn't create a code for {email}: {_error_text(r)}")
        body = r.json()
        code = body.get("email_otp") or (body.get("properties") or {}).get("email_otp")
        if not code:
            raise AuthError("Supabase returned no code")
        return str(code)

    def delete_user(self, user_id: str) -> None:
        r = self.http.delete(f"{self.base}/users/{user_id}", headers=self.headers)
        if r.status_code >= 400 and r.status_code != 404:
            raise AuthError(f"Couldn't delete user: {_error_text(r)}")
