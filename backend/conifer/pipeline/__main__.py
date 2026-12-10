"""Command line for the scheduler.

    python -m conifer.pipeline run [--source amfi_nav|nse_bhav|nse_index|all] [--final]
    python -m conifer.pipeline status

The database comes from DATABASE_URL (postgresql://... in production, sqlite:///file.db locally).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

from conifer.pipeline.fetch import HttpFetcher
from conifer.pipeline.freshness import freshness
from conifer.pipeline.notify import notifier_from_env, summarise
from conifer.pipeline.runner import run_all
from conifer.pipeline.sources import SOURCES
from conifer.pipeline.store import Store

IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> date:
    return datetime.now(IST).date()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m conifer.pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="load due days")
    run.add_argument("--source", default="all", choices=["all", *SOURCES])
    run.add_argument("--final", action="store_true", help="morning run: alert on anything still missing")
    sub.add_parser("status", help="print how current each source is")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    store = Store.from_url(url)

    if args.cmd == "status":
        print(json.dumps(freshness(store, today_ist()), indent=2))
        return 0

    sources = list(SOURCES.values()) if args.source == "all" else [SOURCES[args.source]]
    reports = run_all(sources, store, HttpFetcher(), today_ist(), final=args.final)
    msg = summarise(reports, args.final)
    for r in reports:
        logging.info(r.line())
    if msg:
        notifier_from_env().send(*msg)
    return 1 if any(r.alerts for r in reports) else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
