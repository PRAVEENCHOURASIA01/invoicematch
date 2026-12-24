import secrets

from fastapi import APIRouter, Request

from invoicematch.api.context import context_of
from invoicematch.problems import NotFound
from invoicematch.store.workspaces import purge_all_expired

router = APIRouter(prefix="/api/cleanup", include_in_schema=False)


@router.post("")
def clean_up(request: Request) -> dict[str, int]:
    context = context_of(request)
    expected = f"Bearer {context.cleanup_secret}".encode()
    given = request.headers.get("authorization", "").encode()
    if not context.cleanup_secret or not secrets.compare_digest(given, expected):
        raise NotFound("Not found.")
    return {"purged": purge_all_expired(context.engine, context.visitor_limits)}
