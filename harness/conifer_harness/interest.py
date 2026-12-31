"""Interest from the public landing page: which email link brought a visit, and access requests.

Visits are counted by campaign, never by person: events carry only the tags below and pass the
same allow-list as the rest of Conifer's analytics (backend/conifer/analytics.py). An email address
is stored only when someone types it into the request form, and never in an event.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx
from conifer.analytics import build_event

from conifer_harness.landing import CONTACT_EMAIL
from conifer_harness.supa import EMAIL, _key_headers

log = logging.getLogger(__name__)

AUDIENCES = ("investor",)
ROLES = {
    "investor": "I choose my own investments",
    "assisted": "I invest through an adviser or distributor",
    "other": "Something else",
}
VIEWED, SAMPLE, CLICKED, SENT = (
    "page_view",
    "sample_report_viewed",
    "access_request_clicked",
    "access_request_sent",
)
NOTE_MAX = 500
TAG = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}")


class InterestError(Exception):
    """A request couldn't be saved. The message is safe to show to the visitor."""


@dataclass(frozen=True)
class LinkTags:
    """Where a visit came from, read from a link like ?c=reddit-jan&v=a"""

    audience: str = AUDIENCES[0]
    campaign: str = ""
    variant: str = ""


def _tag(value: str | None) -> str:
    value = (value or "").strip().lower()
    return value if TAG.fullmatch(value) else ""


def read_tags(params: Mapping[str, str]) -> LinkTags:
    """Tags from the page address. Anything unexpected is dropped, not repaired."""
    audience = (params.get("for") or "").strip().lower()
    return LinkTags(
        audience if audience in AUDIENCES else AUDIENCES[0], _tag(params.get("c")), _tag(params.get("v"))
    )


class InterestClient:
    """Writes through the two database functions the public key may call (005_interest.sql)."""

    def __init__(self, url: str, anon_key: str, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/rest/v1/rpc"
        self.headers = _key_headers(anon_key)
        self.http = client or httpx.Client(timeout=httpx.Timeout(8.0))
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="interest")

    def record(self, event: str, tags: LinkTags) -> None:
        """Count one event in the background. The page never waits for it or fails because of it."""
        props = {"audience": tags.audience, "campaign": tags.campaign, "variant": tags.variant}
        payload = build_event(event, "anonymous", props)
        self.pool.submit(self._send, payload["event"], payload["properties"])

    def _send(self, event: str, props: dict) -> None:
        try:
            r = self.http.post(
                f"{self.base}/record_landing_event",
                headers=self.headers,
                json={"p_event": event, **{f"p_{k}": v for k, v in props.items()}},
            )
            if r.status_code >= 400:
                log.warning("landing event not recorded: HTTP %s", r.status_code)
        except httpx.HTTPError as exc:
            log.warning("landing event not recorded: %s", type(exc).__name__)

    def request_access(self, email: str, role: str, note: str, tags: LinkTags) -> None:
        email, note = email.strip().lower(), note.strip()
        if len(email) > 254 or not EMAIL.match(email):
            raise InterestError("Enter a valid email address.")
        if role not in ROLES:
            raise InterestError("Choose what describes you best.")
        if len(note) > NOTE_MAX:
            raise InterestError(f"Keep the note under {NOTE_MAX} characters.")
        body = {
            "p_email": email,
            "p_role": role,
            "p_note": note,
            "p_audience": tags.audience,
            "p_campaign": tags.campaign,
            "p_variant": tags.variant,
        }
        try:
            r = self.http.post(f"{self.base}/request_access", headers=self.headers, json=body)
            failed = r.status_code >= 400
        except httpx.HTTPError:
            failed = True
        if failed:
            raise InterestError(
                f"Your request couldn't be saved. Please email {CONTACT_EMAIL} and we'll add you by hand."
            )
