from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import Engine

from invoicematch.engine.models import Rules
from invoicematch.ingest.files import FileLimits
from invoicematch.store.database import transaction
from invoicematch.store.scope import Scope
from invoicematch.store.workspaces import VisitorLimits, count_request, open_scope

COOKIE = "invoicematch_workspace"


@dataclass(frozen=True)
class Context:
    engine: Engine
    rules: Rules
    states: dict[str, str]
    file_limits: FileLimits
    visitor_limits: VisitorLimits
    secure_cookie: bool


def context_of(request: Request) -> Context:
    return request.app.state.context


@contextmanager
def scoped(request: Request) -> Iterator[Scope]:
    context, token = context_of(request), request.cookies.get(COOKIE)
    limits = context.visitor_limits
    with transaction(context.engine) as session:
        workspace_id = open_scope(session, token).workspace.id
        count_request(session, f"workspace {workspace_id}", limits.per_workspace, limits.window_seconds)
    with transaction(context.engine) as session:
        yield open_scope(session, token)
