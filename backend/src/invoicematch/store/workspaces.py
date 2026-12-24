import secrets
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from sqlalchemy import Engine, delete, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from invoicematch.problems import NoWorkspace, TooManyRequests
from invoicematch.store.audit import PERSON, entry, record
from invoicematch.store.database import transaction
from invoicematch.store.scope import Scope
from invoicematch.store.tables import Base, RequestCounter, Workspace

PURGED_PER_REQUEST = 20
DAY_IN_SECONDS = 86400


@dataclass(frozen=True)
class VisitorLimits:
    hours: int
    max_uploads: int
    window_seconds: int
    per_workspace: int
    new_workspaces_per_address: int
    new_workspaces_per_day: int


def load_visitor_limits(path: Path) -> VisitorLimits:
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    return VisitorLimits(**settings["workspace"], **settings["requests"])


def hashed(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def create_workspace(session: Session, limits: VisitorLimits) -> tuple[str, Workspace]:
    token, now = secrets.token_urlsafe(32), datetime.now(UTC)
    workspace = Workspace(
        token_hash=hashed(token),
        state="active",
        created_at=now,
        expires_at=now + timedelta(hours=limits.hours),
    )
    session.add(workspace)
    session.flush()
    record(Scope(session, workspace), [entry(PERSON, "workspace_created", "workspace")])
    return token, workspace


def open_scope(session: Session, token: str | None) -> Scope:
    wanted = select(Workspace).where(
        Workspace.token_hash == hashed(token or ""),
        Workspace.state == "active",
        Workspace.expires_at > datetime.now(UTC),
    )
    workspace = session.scalar(wanted) if token else None
    if workspace is None:
        raise NoWorkspace("Your workspace has expired or does not exist. Start a new one.")
    return Scope(session, workspace)


def purge(session: Session, workspace: Workspace) -> None:
    workspace.state = "purging"
    session.flush()
    for table in reversed(Base.metadata.sorted_tables):
        if "workspace_id" in table.c:
            session.execute(delete(table).where(table.c.workspace_id == workspace.id))
    workspace.token_hash = None
    workspace.state = "purged"
    session.flush()


def purge_expired(session: Session, limits: VisitorLimits) -> int:
    now = datetime.now(UTC)
    wanted = (
        select(Workspace)
        .where(Workspace.expires_at <= now, Workspace.state != "purged")
        .order_by(Workspace.expires_at)
        .limit(PURGED_PER_REQUEST)
        .with_for_update(skip_locked=True)
    )
    expired = list(session.scalars(wanted))
    for workspace in expired:
        purge(session, workspace)
    session.execute(
        delete(RequestCounter).where(
            RequestCounter.window_start < now - timedelta(seconds=max(limits.window_seconds, DAY_IN_SECONDS))
        )
    )
    return len(expired)


def purge_all_expired(engine: Engine, limits: VisitorLimits) -> int:
    total = 0
    while True:
        with transaction(engine) as session:
            purged = purge_expired(session, limits)
        total += purged
        if purged < PURGED_PER_REQUEST:
            return total


def count_new_workspace(engine: Engine, address: str, limits: VisitorLimits) -> None:
    with transaction(engine) as session:
        count_request(session, f"address {address}", limits.new_workspaces_per_address, limits.window_seconds)
    try:
        with transaction(engine) as session:
            count_request(session, "new workspaces", limits.new_workspaces_per_day, DAY_IN_SECONDS)
    except TooManyRequests:
        raise TooManyRequests(
            "The demo has reached its limit for today. Please try again tomorrow."
        ) from None


def count_request(session: Session, key: str, allowed: int, window_seconds: int) -> None:
    now = int(datetime.now(UTC).timestamp())
    window = datetime.fromtimestamp(now - now % window_seconds, UTC)
    dialect = sqlite if session.get_bind().dialect.name == "sqlite" else postgresql
    counted = (
        dialect.insert(RequestCounter)
        .values(key=hashed(key), window_start=window, count=1)
        .on_conflict_do_update(
            index_elements=["key", "window_start"], set_={"count": RequestCounter.count + 1}
        )
        .returning(RequestCounter.count)
    )
    if session.scalar(counted) > allowed:
        raise TooManyRequests("Too many requests. Wait a minute and try again.")
