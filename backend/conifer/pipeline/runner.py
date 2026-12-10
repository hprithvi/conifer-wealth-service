"""Run the daily load for one or more sources.

Schedule (Asia/Kolkata): an evening run at 23:30, after NSE (about 18:00) and AMFI (by 23:00)
publish, and a final run at 07:30 the next morning. Each run:

1. Works out which trading days in the last `lookback_days` are not yet loaded, so a failed day
   is picked up automatically by the next run (catch-up).
2. Downloads each one, retrying network and server errors a few times within the run.
3. Reads and validates the file. A file that fails validation is quarantined, not loaded.
4. Loads good files with an upsert, so re-running a day is always safe.
5. On the final run, raises an alert for every past trading day still not loaded. After
   `max_runs` scheduled runs a day is marked gave_up and needs a person to look at it.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from conifer.pipeline.calendar import known_year, trading_days
from conifer.pipeline.fetch import FetchResult
from conifer.pipeline.sources import Source
from conifer.pipeline.store import Store


@dataclass(frozen=True)
class RunConfig:
    lookback_days: int = 30
    retries: int = 3
    backoff_seconds: tuple[float, ...] = (120, 240)
    max_runs: int = 6


@dataclass
class SourceReport:
    source: str
    loaded: list[tuple[date, int]] = field(default_factory=list)
    pending: list[date] = field(default_factory=list)
    failed: list[tuple[date, str]] = field(default_factory=list)
    quarantined: list[tuple[date, str]] = field(default_factory=list)
    gave_up: list[tuple[date, str]] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)

    def line(self) -> str:
        parts = [f"{self.source}:"]
        if self.loaded:
            parts.append("loaded " + ", ".join(f"{d:%d %b} ({n})" for d, n in self.loaded))
        if self.pending:
            parts.append("waiting for " + ", ".join(f"{d:%d %b}" for d in self.pending))
        for label, items in (
            ("failed", self.failed),
            ("quarantined", self.quarantined),
            ("gave up", self.gave_up),
        ):
            if items:
                parts.append(f"{label} " + ", ".join(f"{d:%d %b}" for d, _ in items))
        return " ".join(parts) if len(parts) > 1 else f"{self.source}: up to date"


def _fetch_with_retries(
    fetch: Callable[[str], FetchResult], url: str, cfg: RunConfig, sleep: Callable[[float], None]
) -> FetchResult:
    result = FetchResult("error", detail="not attempted")
    for attempt in range(cfg.retries):
        result = fetch(url)
        if result.kind != "error":
            return result
        if attempt < cfg.retries - 1:
            sleep(cfg.backoff_seconds[min(attempt, len(cfg.backoff_seconds) - 1)])
    return result


def run_source(
    source: Source,
    store: Store,
    fetch: Callable[[str], FetchResult],
    today: date,
    *,
    final: bool,
    cfg: RunConfig = RunConfig(),  # noqa: B008
    sleep: Callable[[float], None] = time.sleep,
) -> SourceReport:
    report = SourceReport(source.name)
    for d in trading_days(today - timedelta(days=cfg.lookback_days), today):
        entry = store.log_entry(source.name, d)
        if entry and entry[0] in ("ok", "gave_up"):
            continue
        runs = (entry[1] if entry else 0) + 1

        result = _fetch_with_retries(fetch, source.url(d), cfg, sleep)
        problem: str | None = None
        if result.kind == "ok":
            try:
                parsed = source.parse(result.text, d)
            except ValueError as exc:
                parsed, problem = None, f"could not read file: {exc}"
            if parsed is not None and not parsed.rows:
                result = FetchResult("not_published", detail="file has no rows")
            elif parsed is not None:
                reasons = source.validate(
                    parsed, d, store.last_ok_count(source.name, d), store.previous_closes(source.name, d)
                )
                if not reasons:
                    n = store.load_day(source.name, d, parsed.rows, runs, "; ".join(parsed.notes))
                    report.loaded.append((d, n))
                    continue
                problem = "; ".join(reasons)
            if problem:
                body = result.text.encode()
                store.quarantine(source.name, d, hashlib.sha256(body).hexdigest(), len(body), [problem], runs)
                report.quarantined.append((d, problem))

        if result.kind == "not_published" and d == today:
            store.record(source.name, d, "pending", runs - 1, "not published yet")  # not a failed run
            report.pending.append(d)
            continue
        if result.kind != "ok":
            why = ("not published" if result.kind == "not_published" else "download failed") + (
                f" ({result.detail})" if result.detail else ""
            )
            if not known_year(d):
                why += f"; no NSE holiday list for {d.year}, this may be a holiday"
            store.record(source.name, d, "failed", runs, why)
            report.failed.append((d, why))
            problem = why

        if runs >= cfg.max_runs:
            store.record(source.name, d, "gave_up", runs, problem or "")
            report.gave_up.append((d, problem or ""))
            report.alerts.append(
                f"{source.name} {d:%d %b %Y}: gave up after {runs} runs. Needs a look: {problem}"
            )
        elif final:
            report.alerts.append(
                f"{source.name} {d:%d %b %Y} not loaded yet: {problem}. Will retry next run."
            )
    return report


def run_all(
    sources: list[Source],
    store: Store,
    fetch: Callable[[str], FetchResult],
    today: date,
    *,
    final: bool,
    cfg: RunConfig = RunConfig(),  # noqa: B008
    sleep: Callable[[float], None] = time.sleep,
) -> list[SourceReport]:
    """Each source runs on its own: one crashing never stops the others."""
    reports = []
    for s in sources:
        try:
            reports.append(run_source(s, store, fetch, today, final=final, cfg=cfg, sleep=sleep))
        except Exception as exc:  # noqa: BLE001 - one source's bug must not block the rest
            r = SourceReport(s.name)
            r.alerts.append(f"{s.name}: the loader crashed ({type(exc).__name__}: {exc}). Other sources ran.")
            reports.append(r)
    return reports
