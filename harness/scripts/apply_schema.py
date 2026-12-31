"""Apply Conifer's tables and row-level security to the NEW Conifer database (DATABASE_URL).

    python harness/scripts/apply_schema.py

Refuses to run against the old prices database. Each file is applied once and recorded in
schema_migrations, so re-running is safe.
"""

from __future__ import annotations

import _common  # noqa: F401
import psycopg

from conifer_harness.settings import ROOT, get_settings

FILES = [
    "schema.sql",
    "market_data.sql",
    "002_clients.sql",
    "003_user_seed.sql",
    "004_label_privacy.sql",
    "005_interest.sql",
    "006_investors.sql",
]
DB_DIR = ROOT / "backend" / "conifer" / "db"


def host_of(url: str) -> str:
    return (
        psycopg.conninfo.conninfo_to_dict(url).get("host", "")
        + "/"
        + psycopg.conninfo.conninfo_to_dict(url).get("user", "")
    )


def main() -> None:
    s = get_settings()
    if s.database_url is None:
        raise SystemExit("DATABASE_URL (the new Conifer database) is not set in .env")
    url = s.database_url.get_secret_value()
    if host_of(url) == host_of(s.prices_database_url.get_secret_value()):
        raise SystemExit("DATABASE_URL points at the old prices database. Refusing to write to it.")
    with psycopg.connect(url) as conn:
        conn.execute(
            "create table if not exists schema_migrations "
            "(name text primary key, applied_at timestamptz not null default now())"
        )
        done = {r[0] for r in conn.execute("select name from schema_migrations")}
        for name in FILES:
            if name in done:
                print(f"already applied: {name}")
                continue
            with conn.transaction():
                conn.execute((DB_DIR / name).read_text())
                conn.execute("insert into schema_migrations(name) values (%s)", (name,))
            print(f"applied: {name}")
        conn.execute("revoke all on schema_migrations from anon, authenticated")
        conn.execute("alter table schema_migrations enable row level security")


if __name__ == "__main__":
    main()
