from typing import Literal

from fastapi import APIRouter, Request

from invoicematch.api.context import context_of, scoped
from invoicematch.api.shapes import DraftIn, DraftOut, DraftRequest, NewDraftOut
from invoicematch.workflow.drafts import approve_message, read_case, save_draft, save_edited, write_text

router = APIRouter(prefix="/api/results/{result_id}/drafts", tags=["drafts"])


@router.post("", status_code=201)
def write_draft(request: Request, result_id: int, body: DraftRequest) -> NewDraftOut:
    context = context_of(request)
    with scoped(request) as scope:
        workspace_id = scope.workspace.id
        case = read_case(scope, result_id, body.kind, context.assistant.wording)
    written = write_text(context.assistant, context.engine, workspace_id, body.kind, case, body.use_llm)
    with scoped(request, count=False) as scope:
        draft = DraftOut.model_validate(save_draft(scope, result_id, body.kind, written))
    return NewDraftOut(**draft.model_dump(), note=written.note)


@router.put("/{kind}")
def edit_draft(
    request: Request, result_id: int, kind: Literal["explanation", "supplier_message"], body: DraftIn
) -> DraftOut:
    with scoped(request) as scope:
        return DraftOut.model_validate(save_edited(scope, result_id, kind, body.subject, body.body))


@router.post("/{draft_id}/approval")
def approve(request: Request, result_id: int, draft_id: int) -> DraftOut:
    with scoped(request) as scope:
        return DraftOut.model_validate(approve_message(scope, result_id, draft_id))
