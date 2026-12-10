"""Downloads, with a clear difference between "not published yet" and "something broke"."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

# NSE's archive server rejects requests without a browser-like User-Agent.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ConiferDataLoader/1.0; +https://coniferwealth.in)",
    "Accept": "text/csv,text/plain,*/*",
}


@dataclass(frozen=True)
class FetchResult:
    kind: str  # "ok" | "not_published" | "error"
    text: str = ""
    detail: str = ""


class HttpFetcher:
    def __init__(self, client: httpx.Client | None = None, timeout: float = 60.0):
        self.client = client or httpx.Client(timeout=timeout, headers=HEADERS, follow_redirects=True)

    def __call__(self, url: str) -> FetchResult:
        try:
            r = self.client.get(url)
        except httpx.HTTPError as exc:
            return FetchResult("error", detail=f"{type(exc).__name__}")
        if r.status_code == 404:
            return FetchResult("not_published", detail="404")
        if r.status_code != 200:
            return FetchResult("error", detail=f"HTTP {r.status_code}")
        text = r.text
        if len(text.strip()) < 20:
            return FetchResult("not_published", detail="empty file")
        return FetchResult("ok", text)
