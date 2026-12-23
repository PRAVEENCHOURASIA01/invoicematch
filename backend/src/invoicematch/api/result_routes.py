from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from invoicematch.api.context import context_of, scoped
from invoicematch.api.shapes import (
    AuditOut,
    DashboardOut,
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
from invoicematch.workflow import reports
from invoicematch.workflow.reviews import review
from invoicematch.workflow.runs import check_invoices

router = APIRouter(prefix="/api", tags=["results"])
Limit = Annotated[int, Query(ge=1, le=200)]
COLUMNS = [name for name in ResultOut.model_fields if name != "exceptions"]


def summary(result: MatchResult, exceptions: list[MatchException]) -> dict:
    return {name: getattr(result, name) for name in COLUMNS} | {
        "exceptions": [ExceptionOut.model_validate(found) for found in exceptions]
    }


def detail(scope: Scope, result: MatchResult) -> ResultDetail:
    exceptions = scope.all(MatchException, MatchException.result_id == result.id)
    rows = [SourceRowOut(**row) for row in reports.evidence(scope, result)]
    return ResultDetail(**summary(result, exceptions), rows=rows)


@router.post("/runs", status_code=201)
def run(request: Request) -> RunOut:
    with scoped(request) as scope:
        return RunOut.model_validate(check_invoices(scope, context_of(request).rules))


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
        return [ResultOut(**summary(result, exceptions[result.id])) for result in found]


@router.get("/results/{result_id}")
def one_result(request: Request, result_id: int) -> ResultDetail:
    with scoped(request) as scope:
        return detail(scope, scope.one(MatchResult, result_id))


@router.post("/results/{result_id}/review")
def decide(request: Request, result_id: int, body: ReviewIn) -> ResultDetail:
    with scoped(request) as scope:
        return detail(scope, review(scope, result_id, body.decision, body.reason))


@router.get("/audit")
def audit(request: Request, before: int | None = None, limit: Limit = 50) -> list[AuditOut]:
    with scoped(request) as scope:
        where = [AuditEntry.id < before] if before else []
        found = scope.all(AuditEntry, *where, order_by=(AuditEntry.id.desc(),), limit=limit)
        return [AuditOut.model_validate(row) for row in found]


@router.get("/exports/{name}")
def export(request: Request, name: str) -> Response:
    with scoped(request) as scope:
        content = reports.export(scope, name)
    headers = {"Content-Disposition": f'attachment; filename="invoicematch-{name}.csv"'}
    return Response("\ufeff" + content, media_type="text/csv; charset=utf-8", headers=headers)
