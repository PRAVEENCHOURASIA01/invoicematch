from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from invoicematch.api.context import context_of, scoped
from invoicematch.api.shapes import (
    Actor,
    AuditOut,
    DashboardOut,
    DraftIn,
    DraftOut,
    ExceptionOut,
    Outcome,
    ResultDetail,
    ResultOut,
    ReviewIn,
    ReviewStatus,
    RunOut,
    SourceRowOut,
)
from invoicematch.engine.models import ExceptionType
from invoicematch.store.scope import Scope
from invoicematch.store.tables import AuditEntry, MatchException, MatchResult
from invoicematch.wording.templates import Mismatch, Wording, explain
from invoicematch.workflow import reports
from invoicematch.workflow.drafts import current_drafts, standard_message
from invoicematch.workflow.reviews import review
from invoicematch.workflow.runs import check_invoices
from invoicematch.workflow.sample import load_sample

router = APIRouter(prefix="/api", tags=["results"])
Limit = Annotated[int, Query(ge=1, le=200)]
COLUMNS = [name for name in ResultOut.model_fields if name != "exceptions"]


def wording_of(request: Request) -> Wording:
    return context_of(request).assistant.wording


def summary(result: MatchResult, exceptions: list[MatchException], wording: Wording) -> dict:
    return {name: getattr(result, name) for name in COLUMNS} | {
        "exceptions": [
            ExceptionOut(
                type=found.type,
                rule_id=found.rule_id,
                facts=found.facts,
                overpayment=found.overpayment,
                credit=found.credit,
                explanation=explain(Mismatch(found.rule_id, found.facts), wording),
            )
            for found in exceptions
        ]
    }


def detail(scope: Scope, result: MatchResult, wording: Wording) -> ResultDetail:
    exceptions = scope.all(MatchException, MatchException.result_id == result.id)
    rows = [SourceRowOut(**row) for row in reports.evidence(scope, result)]
    drafts = [DraftOut.model_validate(draft) for draft in current_drafts(scope, result)]
    message = standard_message(result, exceptions, wording)
    return ResultDetail(
        **summary(result, exceptions, wording),
        rows=rows,
        drafts=drafts,
        standard_message=DraftIn.model_validate(message) if message else None,
    )


@router.post("/runs", status_code=201)
def run(request: Request) -> RunOut:
    with scoped(request) as scope:
        return RunOut.model_validate(check_invoices(scope, context_of(request).rules))


@router.post("/sample", status_code=201)
def sample(request: Request) -> RunOut:
    context = context_of(request)
    book = context.assistant.header_book
    with scoped(request) as scope:
        run = load_sample(
            scope, context.sample_folder, book, context.states, context.rules, context.file_limits
        )
        return RunOut.model_validate(run)


@router.get("/dashboard")
def dashboard(request: Request) -> DashboardOut:
    with scoped(request) as scope:
        return DashboardOut(**reports.dashboard(scope))


@router.get("/results")
def results(
    request: Request,
    outcome: Outcome | None = None,
    exception_type: ExceptionType | None = None,
    review_status: ReviewStatus | None = None,
    after: int | None = None,
    limit: Limit = 50,
) -> list[ResultOut]:
    with scoped(request) as scope:
        found, exceptions = reports.queue(scope, outcome, exception_type, review_status, after, limit)
        wording = wording_of(request)
        return [ResultOut(**summary(result, exceptions[result.id], wording)) for result in found]


@router.get("/results/{result_id}")
def one_result(request: Request, result_id: int) -> ResultDetail:
    with scoped(request) as scope:
        return detail(scope, scope.one(MatchResult, result_id), wording_of(request))


@router.post("/results/{result_id}/review")
def decide(request: Request, result_id: int, body: ReviewIn) -> ResultDetail:
    with scoped(request) as scope:
        reviewed = review(scope, result_id, body.decision, body.reason)
        return detail(scope, reviewed, wording_of(request))


@router.get("/audit")
def audit(
    request: Request, actor_type: Actor | None = None, before: int | None = None, limit: Limit = 50
) -> list[AuditOut]:
    with scoped(request) as scope:
        where = [AuditEntry.id < before] if before else []
        if actor_type:
            where.append(AuditEntry.actor_type == actor_type)
        found = scope.all(AuditEntry, *where, order_by=(AuditEntry.id.desc(),), limit=limit)
        return [AuditOut.model_validate(row) for row in found]


@router.get("/exports/{name}")
def export(request: Request, name: str) -> Response:
    with scoped(request) as scope:
        content = reports.export(scope, name, wording_of(request))
    headers = {"Content-Disposition": f'attachment; filename="invoicematch-{name}.csv"'}
    return Response("\ufeff" + content, media_type="text/csv; charset=utf-8", headers=headers)
