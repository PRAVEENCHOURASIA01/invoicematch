from fastapi import APIRouter, Request, Response

from invoicematch.api.context import COOKIE, context_of, scoped
from invoicematch.api.shapes import WorkspaceOut
from invoicematch.store.database import transaction
from invoicematch.store.workspaces import count_request, create_workspace, purge, purge_expired

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


@router.post("", status_code=201)
def start(request: Request, response: Response) -> WorkspaceOut:
    context = context_of(request)
    limits = context.visitor_limits
    address = request.client.host if request.client else "unknown"
    with transaction(context.engine) as session:
        count_request(session, f"address {address}", limits.new_workspaces_per_address, limits.window_seconds)
    with transaction(context.engine) as session:
        purge_expired(session, limits)
    with transaction(context.engine) as session:
        token, workspace = create_workspace(session, limits)
        started = WorkspaceOut(expires_at=workspace.expires_at, data_version=workspace.data_version)
    response.set_cookie(
        COOKIE,
        token,
        max_age=limits.hours * 3600,
        httponly=True,
        secure=context.secure_cookie,
        samesite="lax",
        path="/api",
    )
    return started


@router.get("")
def show(request: Request) -> WorkspaceOut:
    with scoped(request) as scope:
        workspace = scope.workspace
        return WorkspaceOut(expires_at=workspace.expires_at, data_version=workspace.data_version)


@router.delete("", status_code=204)
def erase(request: Request, response: Response) -> None:
    with scoped(request) as scope:
        purge(scope.session, scope.workspace)
    response.delete_cookie(COOKIE, path="/api")
