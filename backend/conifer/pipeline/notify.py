"""Tell Prithvi what happened: a one-line summary every run, and an alert when a day is stuck.

Email goes through any SMTP server (Amazon SES in production). With no SMTP settings, messages
are only logged, which is what local runs and tests use. WhatsApp can be added as another
Notifier once a WhatsApp Business provider is chosen.
"""

from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from typing import Protocol

log = logging.getLogger("conifer.pipeline")


class Notifier(Protocol):
    def send(self, subject: str, body: str) -> None: ...


class LogNotifier:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, subject: str, body: str) -> None:
        self.sent.append((subject, body))
        log.warning("%s\n%s", subject, body)


class EmailNotifier:  # pragma: no cover - needs a live SMTP server
    def __init__(self, host: str, port: int, user: str, password: str, sender: str, to: str):
        self.host, self.port, self.user, self.password = host, port, user, password
        self.sender, self.to = sender, to

    def send(self, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, self.sender, self.to
        msg.set_content(body)
        with smtplib.SMTP(self.host, self.port, timeout=30) as s:
            s.starttls()
            s.login(self.user, self.password)
            s.send_message(msg)


def notifier_from_env() -> Notifier:
    need = ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO")
    if not all(os.environ.get(k) for k in need):
        return LogNotifier()
    return EmailNotifier(
        os.environ["SMTP_HOST"],
        int(os.environ.get("SMTP_PORT", "587")),  # pragma: no cover
        os.environ["SMTP_USER"],
        os.environ["SMTP_PASSWORD"],
        os.environ["ALERT_EMAIL_FROM"],
        os.environ["ALERT_EMAIL_TO"],
    )


def summarise(reports: list, final: bool) -> tuple[str, str] | None:
    """Subject and body for this run, or None when an evening run has nothing worth saying."""
    alerts = [a for r in reports for a in r.alerts]
    lines = [r.line() for r in reports]
    if alerts:
        return (
            f"Conifer data load: {len(alerts)} problem{'s' if len(alerts) != 1 else ''}",
            "\n".join(alerts + ["", "Summary:"] + lines),
        )
    if final:
        return "Conifer data load: all good", "\n".join(lines)
    return None
