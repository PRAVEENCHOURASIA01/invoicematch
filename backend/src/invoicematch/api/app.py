from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from invoicematch.api import cleanup_routes, draft_routes, result_routes, upload_routes, workspace_routes
from invoicematch.api.context import Context
from invoicematch.ingest.files import load_file_limits
from invoicematch.ingest.headers import load_header_book
from invoicematch.ingest.values import load_states
from invoicematch.llm.providers import load_llm_limits, provider_from
from invoicematch.problems import Problem
from invoicematch.rules_file import load_rules
from invoicematch.settings import (
    address_header,
    cleanup_secret,
    config_folder,
    cookie_must_be_secure,
    database_url,
    llm_environment,
    sample_folder,
)
from invoicematch.store.database import connect
from invoicematch.store.workspaces import load_visitor_limits
from invoicematch.wording.templates import load_wording
from invoicematch.workflow.assistant import Assistant

ROOM_FOR_FORM_FIELDS = 100_000


def load_assistant(config: Path, states: dict[str, str]) -> Assistant:
    limits = load_llm_limits(config / "limits.toml")
    return Assistant(
        provider=provider_from(llm_environment(), limits),
        limits=limits,
        wording=load_wording(config / "wording.toml", states),
        header_book=load_header_book(config / "columns.toml"),
    )


def load_context() -> Context:
    config = config_folder()
    states = load_states(config / "states.toml")
    return Context(
        engine=connect(database_url()),
        rules=load_rules(config / "rules.toml"),
        states=states,
        file_limits=load_file_limits(config / "limits.toml"),
        visitor_limits=load_visitor_limits(config / "limits.toml"),
        secure_cookie=cookie_must_be_secure(),
        assistant=load_assistant(config, states),
        sample_folder=sample_folder(),
        address_header=address_header(),
        cleanup_secret=cleanup_secret(),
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
    for routes in (workspace_routes, upload_routes, result_routes, draft_routes, cleanup_routes):
        app.include_router(routes.router)
    return app
