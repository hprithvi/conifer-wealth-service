"""Logins that survive a browser refresh and are shared by every tab of the same browser.

Streamlit forgets its session state on a refresh. So each login is also kept here, in the server's
memory, under a random id, and only that id goes in a browser cookie; the Supabase tokens never
leave the server. Tabs share one record, so they share one idle clock and one refresh token, and
logging out in one tab logs out the others. Restarting the server ends every login.
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field

from conifer_harness.supa import AuthClient, Session

COOKIE = "conifer_login"


@dataclass
class Login:
    session: Session
    last_active: float
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def fresh_session(self, auth: AuthClient) -> Session:
        """The session, renewed if it's about to expire. The lock stops two tabs from both
        spending the same refresh token."""
        with self.lock:
            if self.session.expiring():
                self.session = auth.refresh(self.session)
            return self.session


class Logins:
    def __init__(self) -> None:
        self._logins: dict[str, Login] = {}
        self._lock = threading.Lock()

    def start(self, session: Session, now: float, idle_timeout: int) -> str:
        """Keep a new login and return its id. Also drops logins left idle with no tab open."""
        login_id = secrets.token_urlsafe(32)
        with self._lock:
            self._logins = {k: v for k, v in self._logins.items() if now - v.last_active < idle_timeout}
            self._logins[login_id] = Login(session, now)
        return login_id

    def get(self, login_id: str | None) -> Login | None:
        with self._lock:
            return self._logins.get(login_id) if login_id else None

    def end(self, login_id: str | None) -> Login | None:
        """Forget a login. Returns it, or None if it had already ended."""
        with self._lock:
            return self._logins.pop(login_id, None) if login_id else None


def cookie_script(login_id: str) -> str:
    """Sets the cookie from the page, since Streamlit can't send one. It has no expiry date, so it
    goes when the browser closes; the idle timeout applies on the server whatever the browser does."""
    return (
        f"<script>document.cookie = '{COOKIE}={login_id}; path=/; SameSite=Strict'"
        " + (location.protocol === 'https:' ? '; Secure' : '');</script>"
    )
