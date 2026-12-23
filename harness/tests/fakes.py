"""In-memory stand-ins for Supabase that behave like row-level security: every row belongs to
the user who created it, and a user only ever sees, changes or deletes their own rows."""

from __future__ import annotations

import itertools
import time
import uuid
from datetime import UTC, datetime

from conifer_harness.interest import InterestError
from conifer_harness.supa import AuthError, RestError, Session

TABLES = ("clients", "portfolios", "holdings", "runs")


class FakeDb:
    def __init__(self):
        self.rows: dict[str, list[dict]] = {t: [] for t in TABLES}
        self.fail_next: str | None = None  # table whose next insert fails
        self.seeds: dict[str, int] = {}  # user -> fixed simulation seed

    def owner_of_portfolio(self, pid):
        return next((p["owner_id"] for p in self.rows["portfolios"] if p["id"] == pid), None)

    def owner(self, table, row):
        return self.owner_of_portfolio(row["portfolio_id"]) if table == "holdings" else row["owner_id"]


class FakeRest:
    def __init__(self, db: FakeDb, user_id: str):
        self.db, self.user = db, user_id
        self._clock = itertools.count()

    def _visible(self, table):
        return [r for r in self.db.rows[table] if self.db.owner(table, r) == self.user]

    @staticmethod
    def _match(row, filters):
        for k, v in (filters or {}).items():
            if k in ("select", "order"):
                continue
            op, _, val = v.partition(".")
            assert op == "eq", v
            if str(row.get(k)) != val:
                return False
        return True

    def select(self, table, params=None):
        rows = [dict(r) for r in self._visible(table) if self._match(r, params)]
        if "holdings(isin)" in (params or {}).get("select", ""):
            for r in rows:
                held = [h for h in self.db.rows["holdings"] if h["portfolio_id"] == r["id"]]
                r["holdings"] = [{"isin": h["isin"]} for h in held]
        order = (params or {}).get("order")
        if order:
            col, _, direction = order.partition(".")
            rows.sort(key=lambda r: str(r.get(col)), reverse=direction == "desc")
        return rows

    def insert(self, table, rows):
        if self.db.fail_next == table:
            self.db.fail_next = None
            raise RestError(400, "simulated failure")
        rows = rows if isinstance(rows, list) else [rows]
        out = []
        for r in rows:
            r = dict(r)
            if table == "clients" and any(c["nickname"] == r["nickname"] for c in self._visible("clients")):
                raise RestError(409, "duplicate")
            if table == "holdings":
                if self.db.owner_of_portfolio(r["portfolio_id"]) != self.user:
                    raise RestError(403, "row-level security")
            else:
                r.setdefault("id", str(uuid.uuid4()))
                r["owner_id"] = self.user
                r.setdefault("created_at", datetime.now(UTC).isoformat() + f"{next(self._clock):06d}")
                if (
                    table == "portfolios"
                    and r.get("client_id")
                    and not any(c["id"] == r["client_id"] for c in self._visible("clients"))
                ):
                    raise RestError(403, "row-level security")
            self.db.rows[table].append(r)
            out.append(dict(r))
        return out

    def rpc(self, function, args=None):
        assert function == "my_simulation_seed", function
        return self.db.seeds.setdefault(self.user, 1_000 + len(self.db.seeds))

    def update(self, table, filters, values):
        hit = [r for r in self._visible(table) if self._match(r, filters)]
        if table == "clients" and any(
            c["nickname"] == values.get("nickname") for c in self._visible(table) if c not in hit
        ):
            raise RestError(409, "duplicate")
        for r in hit:
            r.update(values)
        return hit

    def delete(self, table, filters):
        hit = [r for r in self._visible(table) if self._match(r, filters)]
        ids = {r["id"] for r in hit if "id" in r}
        self.db.rows[table] = [r for r in self.db.rows[table] if r not in hit]
        if table == "portfolios":  # cascade
            self.db.rows["holdings"] = [h for h in self.db.rows["holdings"] if h["portfolio_id"] not in ids]
        if table == "clients":
            gone = {p["id"] for p in self.db.rows["portfolios"] if p.get("client_id") in ids}
            self.db.rows["portfolios"] = [p for p in self.db.rows["portfolios"] if p["id"] not in gone]
            self.db.rows["holdings"] = [h for h in self.db.rows["holdings"] if h["portfolio_id"] not in gone]
        return hit


class FakeAuth:
    """Accepts the code 123456 for any address that asked for one."""

    CODE = "123456"

    def __init__(self):
        self.sent: list[str] = []
        self.signed_out: list[str] = []

    def send_code(self, email):
        if "@" not in email:
            raise AuthError("Enter a valid email address.")
        self.sent.append(email.strip().lower())

    def verify_code(self, email, code):
        if email not in self.sent or code != self.CODE:
            raise AuthError("That code is wrong or has expired. Request a new one.")
        return Session("access-" + email, "refresh-" + email, time.time() + 3600, "uid-" + email, email)

    def refresh(self, session):
        return Session(
            session.access_token, session.refresh_token, time.time() + 3600, session.user_id, session.email
        )

    def sign_out(self, session):
        self.signed_out.append(session.email)


class FakeInterest:
    """Collects landing events and access requests."""

    def __init__(self):
        self.events: list[tuple] = []
        self.requests: list[tuple] = []
        self.broken = False

    def record(self, event, tags):
        if self.broken:
            raise RuntimeError("tracking is down")
        self.events.append((event, tags.audience, tags.campaign, tags.variant))

    def request_access(self, email, role, note, tags):
        if self.broken:
            raise InterestError("Your request couldn't be saved. Please email contact@coniferwealth.in")
        self.requests.append((email, role, note, tags.campaign))
