from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from invoicematch.api import result_routes, upload_routes, workspace_routes
from invoicematch.api.context import Context
from invoicematch.ingest.files import load_file_limits
from invoicematch.ingest.values import load_states
from invoicematch.problems import Problem
from invoicematch.rules_file import load_rules
from invoicematch.settings import config_folder, cookie_must_be_secure, database_url
from invoicematch.store.database import connect
from invoicematch.store.workspaces import load_visitor_limits

ROOM_FOR_FORM_FIELDS = 100_000


def load_context() -> Context:
    config = config_folder()
    return Context(
        engine=connect(database_url()),
        rules=load_rules(config / "rules.toml"),
        states=load_states(config / "states.toml"),
        file_limits=load_file_limits(config / "limits.toml"),
        visitor_limits=load_visitor_limits(config / "limits.toml"),
        secure_cookie=cookie_must_be_secure(),
    )


def show_problem(_request: Request, problem: Problem) -> JSONResponse:
    return JSONResponse({"detail": problem.message}, status_code=problem.status)


def create_app(context: Context | None = None) -> FastAPI:
    context = context or load_context()
    app = FastAPI(
        title="InvoiceMatch",
        description="Checks simulated supplier invoices. Not tax advice.",
        max_body_size=context.file_limits.max_bytes + ROOM_FOR_FORM_FIELDS,
    )
    app.state.context = context
    app.add_exception_handler(Problem, show_problem)
    for routes in (workspace_routes, upload_routes, result_routes):
        app.include_router(routes.router)
    return app
