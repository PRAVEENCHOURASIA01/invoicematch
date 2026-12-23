from collections.abc import Iterable
from datetime import UTC, datetime

from invoicematch.store.scope import Scope
from invoicematch.store.tables import AuditEntry

PERSON, ENGINE, SYSTEM = ("person", "visitor"), ("engine", "matching engine"), ("system", "invoicematch")


def entry(
    actor: tuple[str, str], action: str, subject: str, reason: str = "", details: dict | None = None
) -> dict:
    return {
        "occurred_at": datetime.now(UTC),
        "actor_type": actor[0],
        "actor_name": actor[1],
        "action": action,
        "subject": subject,
        "reason": reason,
        "details": details or {},
    }


def record(scope: Scope, entries: Iterable[dict]) -> None:
    scope.add_many(AuditEntry, entries)
