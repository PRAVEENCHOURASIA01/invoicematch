from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import Request
from sqlalchemy import Engine

from invoicematch.engine.models import Rules
from invoicematch.ingest.files import FileLimits
from invoicematch.store.database import transaction
from invoicematch.store.scope import Scope
from invoicematch.store.workspaces import VisitorLimits, count_request, open_scope
from invoicematch.workflow.assistant import Assistant

COOKIE = "invoicematch_workspace"


@dataclass(frozen=True)
class Context:
    engine: Engine
    rules: Rules
    states: dict[str, str]
    file_limits: FileLimits
    visitor_limits: VisitorLimits
    secure_cookie: bool
    assistant: Assistant
    sample_folder: Path
    address_header: str | None = None
    cleanup_secret: str = ""


def context_of(request: Request) -> Context:
    return request.app.state.context


def address_of(request: Request) -> str:
    header = context_of(request).address_header
    if header:
        return request.headers.get(header) or "unknown"
    return request.client.host if request.client else "unknown"


@contextmanager
def scoped(request: Request, count: bool = True) -> Iterator[Scope]:
    context, token = context_of(request), request.cookies.get(COOKIE)
    if count:
        count_visit(context, token)
    with transaction(context.engine) as session:
        yield open_scope(session, token)


def count_visit(context: Context, token: str | None) -> None:
    limits = context.visitor_limits
    with transaction(context.engine) as session:
        key = f"workspace {open_scope(session, token).workspace.id}"
        count_request(session, key, limits.per_workspace, limits.window_seconds)
