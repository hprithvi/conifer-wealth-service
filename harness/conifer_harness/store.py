"""An adviser's clients and saved portfolios, through Supabase as the logged-in adviser.

Row-level security in the database is what keeps advisers apart; this module never filters by
owner itself, so a test that sees another adviser's row is a real security failure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from conifer_harness.supa import Rest, RestError

PAN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")
WEIGHT_PLACES = Decimal("0.00000001")  # holdings.weight is numeric(9, 8)


class StoreError(Exception):
    """A save or load failed. The message is safe to show."""


@dataclass(frozen=True)
class Client:
    id: str
    nickname: str


@dataclass(frozen=True)
class Portfolio:
    id: str
    label: str
    kind: str  # "current" | "model"
    client_id: str | None
    created_at: str
    size: int | None = None  # number of holdings, when it was asked for


def check_nickname(nickname: str) -> str:
    nickname = " ".join(nickname.split())
    if not 1 <= len(nickname) <= 40:
        raise StoreError("Use a nickname of 1 to 40 characters.")
    if PAN.search(nickname.upper()):
        raise StoreError("That looks like a PAN. Use a nickname instead; no PAN is stored.")
    if "@" in nickname or re.search(r"\d{10}", nickname):
        raise StoreError("Use a nickname, not an email address or phone number.")
    return nickname


def check_label(label: str) -> str:
    label = " ".join(label.split())
    if not 1 <= len(label) <= 80:
        raise StoreError("Use a name of 1 to 80 characters.")
    if PAN.search(label.upper()) or "@" in label or re.search(r"\d{10}", label):
        raise StoreError("Portfolio names can't contain a PAN, email address or phone number.")
    return label


def round_weights(weights: dict[str, float]) -> dict[str, Decimal]:
    """Weights rounded to 8 places that still add up to exactly 1 (the largest absorbs the rest)."""
    if not weights:
        raise StoreError("The portfolio has no holdings.")
    if any(w <= 0 for w in weights.values()):
        raise StoreError("Every weight must be above zero.")
    total = sum(weights.values())
    out = {k: (Decimal(str(v / total))).quantize(WEIGHT_PLACES, ROUND_HALF_EVEN) for k, v in weights.items()}
    top = max(out, key=lambda k: out[k])
    out[top] += Decimal(1) - sum(out.values())
    if any(w <= 0 for w in out.values()):
        raise StoreError("A holding is too small to save (below 0.000001%).")
    return out


NAME_SEPARATOR = " \u2013 "  # en dash


def prefixed_label(name: str, nickname: str | None, today: date) -> str:
    """'Ravi \u2013 2026-12-22 \u2013 CAS Dec', trimmed so the whole label fits in 80 characters."""
    prefix = NAME_SEPARATOR.join(p for p in (nickname, today.isoformat()) if p)
    name = " ".join(name.split())
    if not name:
        return prefix
    room = 80 - len(prefix) - len(NAME_SEPARATOR)
    return prefix + NAME_SEPARATOR + name[: max(room, 1)].rstrip()


def short_label(label: str, nickname: str | None) -> str:
    """The name without the client's nickname in front, for pages that already say whose it is."""
    prefix = f"{nickname}{NAME_SEPARATOR}"
    return label[len(prefix) :] if nickname and label.startswith(prefix) else label


def with_nickname(name: str, nickname: str | None) -> str:
    """The reverse of short_label, trimmed to 80 characters."""
    name = " ".join(name.split())
    if not name:
        raise StoreError("Use a name of 1 to 80 characters.")
    prefix = f"{nickname}{NAME_SEPARATOR}" if nickname else ""
    return (prefix + name)[:80].rstrip()


class PortfolioStore:
    def __init__(self, rest: Rest):
        self.rest = rest

    # -- clients ------------------------------------------------------------------------------
    def clients(self) -> list[Client]:
        rows = self.rest.select("clients", {"order": "nickname.asc"})
        return [Client(r["id"], r["nickname"]) for r in rows]

    def add_client(self, nickname: str) -> Client:
        nickname = check_nickname(nickname)
        try:
            row = self.rest.insert("clients", {"nickname": nickname})[0]
        except RestError as exc:
            if exc.status == 409:
                raise StoreError(f"You already have a client called {nickname}.") from None
            raise StoreError(f"Couldn't add the client ({exc.status}).") from None
        return Client(row["id"], row["nickname"])

    def delete_client(self, client_id: str) -> int:
        return len(self.rest.delete("clients", {"id": f"eq.{client_id}"}))

    def rename_client(self, client: Client, nickname: str) -> Client:
        """Change the nickname, here and at the front of the names of the client's portfolios."""
        nickname = check_nickname(nickname)
        if nickname == client.nickname:
            return client
        try:
            self.rest.update("clients", {"id": f"eq.{client.id}"}, {"nickname": nickname})
        except RestError as exc:
            if exc.status == 409:
                raise StoreError(f"You already have a client called {nickname}.") from None
            raise StoreError(f"Couldn't rename the client ({exc.status}).") from None
        try:
            for p in self.portfolios(client_id=client.id):
                name = short_label(p.label, client.nickname)
                if name != p.label:
                    self.rename_portfolio(p.id, with_nickname(name, nickname))
        except (RestError, StoreError):
            raise StoreError(
                f"The client is now {nickname}, but some portfolio names still start with the old nickname. "
                "You can rename those from the Holdings tab or the Models page."
            ) from None
        return Client(client.id, nickname)

    # -- portfolios ---------------------------------------------------------------------------
    def portfolios(self, kind: str | None = None, client_id: str | None = None) -> list[Portfolio]:
        params = {"order": "created_at.desc"}
        if kind:
            params["kind"] = f"eq.{kind}"
        if client_id:
            params["client_id"] = f"eq.{client_id}"
        return [self._portfolio(r) for r in self.rest.select("portfolios", params)]

    def portfolios_with_sizes(self) -> list[Portfolio]:
        """Every portfolio, newest first, with its number of holdings, in one request."""
        rows = self.rest.select("portfolios", {"select": "*,holdings(isin)", "order": "created_at.desc"})
        return [self._portfolio(r) for r in rows]

    @staticmethod
    def _portfolio(r: dict) -> Portfolio:
        held = r.get("holdings")
        size = None if held is None else len(held)
        return Portfolio(r["id"], r["label"], r["kind"], r.get("client_id"), r["created_at"], size)

    def rename_portfolio(self, portfolio_id: str, label: str) -> str:
        label = check_label(label)
        try:
            self.rest.update("portfolios", {"id": f"eq.{portfolio_id}"}, {"label": label})
        except RestError as exc:
            raise StoreError(f"Couldn't rename the portfolio ({exc.status}).") from None
        return label

    def save(self, label: str, kind: str, weights: dict[str, float], client_id: str | None = None) -> str:
        """Save a portfolio and its holdings. If the holdings can't be saved, the portfolio row is
        removed again so no empty portfolio is left behind."""
        label = check_label(label)
        if kind not in ("current", "model"):
            raise StoreError("Unknown portfolio kind.")
        if kind == "current" and not client_id:
            raise StoreError("Pick the client this portfolio belongs to.")
        bad = [i for i in weights if not re.fullmatch(r"IN[A-Z0-9]{10}", i)]
        if bad:
            raise StoreError(f"Not valid ISINs: {', '.join(bad[:3])}")
        rounded = round_weights(weights)
        try:
            row = self.rest.insert("portfolios", {"label": label, "kind": kind, "client_id": client_id})[0]
        except RestError as exc:
            raise StoreError(f"Couldn't save the portfolio ({exc.status}).") from None
        try:
            self.rest.insert(
                "holdings",
                [{"portfolio_id": row["id"], "isin": i, "weight": str(w)} for i, w in rounded.items()],
            )
        except RestError as exc:
            self.rest.delete("portfolios", {"id": f"eq.{row['id']}"})
            raise StoreError(f"Couldn't save the holdings ({exc.status}); nothing was saved.") from None
        return row["id"]

    def same_name(self, label: str, kind: str, client_id: str | None) -> Portfolio | None:
        """An existing portfolio of this kind, for this client (or no client), with this exact name."""
        label = " ".join(label.split())
        for p in self.portfolios(kind=kind, client_id=client_id):
            if p.client_id == client_id and p.label == label:
                return p
        return None

    def copy_name(self, label: str, kind: str, client_id: str | None) -> str:
        """'Name (2)', or the next free number, among this client's portfolios of this kind."""
        taken = {p.label for p in self.portfolios(kind=kind, client_id=client_id) if p.client_id == client_id}
        n = 2
        while f"{label[:74]} ({n})" in taken:
            n += 1
        return f"{label[:74]} ({n})"

    def replace(
        self, old_id: str, label: str, kind: str, weights: dict[str, float], client_id: str | None
    ) -> str:
        """Save the new version first, then remove the old one, so a failure never loses both."""
        new_id = self.save(label, kind, weights, client_id)
        self.delete_portfolio(old_id)
        return new_id

    def holdings(self, portfolio_id: str) -> dict[str, float]:
        rows = self.rest.select("holdings", {"portfolio_id": f"eq.{portfolio_id}"})
        return {r["isin"]: float(r["weight"]) for r in rows}

    def delete_portfolio(self, portfolio_id: str) -> int:
        return len(self.rest.delete("portfolios", {"id": f"eq.{portfolio_id}"}))

    def simulation_seed(self) -> int:
        """This login's fixed seed, made by the database on first use (003_user_seed.sql)."""
        try:
            return int(self.rest.rpc("my_simulation_seed"))
        except RestError as exc:
            raise StoreError(f"Couldn't get your simulation settings ({exc.status}).") from None

    # -- runs ---------------------------------------------------------------------------------
    def record_run(
        self, portfolio_id: str, compared_with: str | None, sim: dict, prices_as_of: str, engine_version: str
    ) -> str:
        row = self.rest.insert(
            "runs",
            {
                "portfolio_id": portfolio_id,
                "compared_with": compared_with,
                "horizon_months": sim["horizon_months"],
                "simulations": sim["simulations"],
                "block_days": sim["block_days"],
                "seed": sim["seed"],
                "history_start": sim["history_start"],
                "history_end": sim["history_end"],
                "prices_as_of": prices_as_of,
                "engine_version": engine_version,
            },
        )[0]
        return row["id"]
