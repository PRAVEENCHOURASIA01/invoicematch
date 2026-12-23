from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import Engine

from invoicematch.ingest.headers import HeaderBook
from invoicematch.ingest.mapping import Mapping
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.suggest import (
    Choice,
    Choices,
    Columns,
    FormatChoice,
    suggest_by_rules,
    suggest_date_format,
    suggest_number_format,
)
from invoicematch.llm.columns import open_questions, suggest_by_llm
from invoicematch.llm.providers import LlmFailed, LlmLimits, Provider
from invoicematch.problems import TooManyRequests
from invoicematch.store.database import transaction
from invoicematch.store.workspaces import DAY_IN_SECONDS, count_request
from invoicematch.wording.templates import Wording

SWITCHED_OFF = "The LLM is switched off."


@dataclass(frozen=True)
class Assistant:
    provider: Provider | None
    limits: LlmLimits
    wording: Wording
    header_book: HeaderBook


@dataclass(frozen=True)
class Suggestion:
    choices: Choices
    date_format: FormatChoice
    number_format: FormatChoice
    model: str | None = None
    note: str = ""


def with_llm[T](
    assistant: Assistant, engine: Engine, workspace_id: int, work: Callable[[Provider], T]
) -> tuple[T | None, str]:
    if assistant.provider is None:
        return None, SWITCHED_OFF
    limits = assistant.limits
    try:
        with transaction(engine) as session:
            count_request(session, "llm", limits.per_day, DAY_IN_SECONDS)
            key = f"llm workspace {workspace_id}"
            count_request(session, key, limits.per_workspace_per_day, DAY_IN_SECONDS)
        return work(assistant.provider), ""
    except TooManyRequests:
        return None, "The daily limit for the LLM is reached."
    except LlmFailed as failure:
        return None, f"The answer of the LLM was not used. {failure}."


def suggest_mapping(
    assistant: Assistant, engine: Engine, workspace_id: int, kind: str, columns: Columns
) -> Suggestion:
    choices, model, note = suggest_by_rules(kind, columns, assistant.header_book), None, ""
    if open_questions(kind, choices, columns):
        found, note = with_llm(
            assistant,
            engine,
            workspace_id,
            lambda provider: suggest_by_llm(kind, choices, columns, provider),
        )
        if found:
            choices, model = found, assistant.provider.model
    return Suggestion(
        choices,
        suggest_date_format(kind, choices, columns),
        suggest_number_format(kind, choices, columns),
        model,
        note,
    )


def from_saved(kind: str, mapping: Mapping, source_name: str) -> Suggestion:
    reason = f"You approved this for {source_name} before."
    columns = {field: header for header, field in mapping.fields.items() if field}
    return Suggestion(
        {
            name: Choice(columns[name], "saved", reason)
            if name in columns
            else Choice(None, "none", "You left this out before.")
            for name in SCHEMA[kind]
        },
        FormatChoice(mapping.date_format, reason),
        FormatChoice(mapping.number_format, reason),
    )
