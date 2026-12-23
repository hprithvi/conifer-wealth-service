"""How each cold-email version is doing, and who has asked for access.

    python harness/scripts/interest_report.py             # everything
    python harness/scripts/interest_report.py ria-jan     # one campaign

Reads DATABASE_URL. Also clears access requests older than 12 months, as the landing page promises.
Then invite people with:  python harness/scripts/invite_testers.py someone@example.org
"""

from __future__ import annotations

import sys

import _common  # noqa: F401
import psycopg

from conifer_harness.interest import CLICKED, SAMPLE, SENT, VIEWED
from conifer_harness.settings import get_settings

EVENTS = (VIEWED, SAMPLE, CLICKED, SENT)
Row = tuple[str, str, str, str, int]  # audience, campaign, variant, event, count


def table(rows: list[Row]) -> list[str]:
    """One line per page version and link, with requests as a share of visits."""
    groups: dict[tuple[str, str, str], dict[str, int]] = {}
    for audience, campaign, variant, event, n in rows:
        groups.setdefault((campaign, variant, audience), {})[event] = n
    out = [
        f"{'campaign':<20}{'version':<10}{'page':<13}{'visits':>8}{'sample':>8}{'clicked':>9}{'requests':>10}{'rate':>8}"
    ]
    for (campaign, variant, audience), n in sorted(groups.items()):
        visits, sample, clicked, sent = (n.get(e, 0) for e in EVENTS)
        rate = f"{sent / visits:.1%}" if visits else "-"
        out.append(
            f"{campaign or '(no tag)':<20}{variant or '-':<10}{audience:<13}"
            f"{visits:>8}{sample:>8}{clicked:>9}{sent:>10}{rate:>8}"
        )
    return out


def main() -> None:
    campaign = sys.argv[1].strip().lower() if len(sys.argv) > 1 else None
    s = get_settings()
    if s.database_url is None:
        raise SystemExit("DATABASE_URL (the new Conifer database) is not set in .env")
    with psycopg.connect(s.database_url.get_secret_value()) as conn:
        cleared = conn.execute(
            "delete from public.access_requests where created_at < now() - interval '12 months'"
        ).rowcount
        events = conn.execute(
            "select audience, campaign, variant, event, count(*) from public.landing_events "
            "where %(c)s::text is null or campaign = %(c)s group by 1, 2, 3, 4",
            {"c": campaign},
        ).fetchall()
        requests = conn.execute(
            "select created_at, email, role, campaign, variant, note from public.access_requests "
            "where %(c)s::text is null or campaign = %(c)s order by created_at desc",
            {"c": campaign},
        ).fetchall()
    print("\n".join(table(events)))
    print("\nA visit is one page load, so reloads and some email scanners count too.")
    print(f"\nAccess requests: {len(requests)}")
    for at, email, role, tag, variant, note in requests:
        source = "/".join(x for x in (tag, variant) if x) or "no tag"
        print(f"  {at:%Y-%m-%d %H:%M}  {email}  ({role}, {source})" + (f"  {note!r}" if note else ""))
    if cleared:
        print(f"\nCleared {cleared} access request(s) older than 12 months.")


if __name__ == "__main__":
    main()
