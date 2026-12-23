from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Engine

from invoicematch.llm.writing import write
from invoicematch.problems import Conflict, Problem
from invoicematch.store.audit import PERSON, SYSTEM, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import Draft, MatchException, MatchResult
from invoicematch.wording.templates import (
    Heading,
    Mismatch,
    Text,
    Wording,
    explanation,
    mismatches_for_supplier,
    requests,
    supplier_message,
)
from invoicematch.workflow.assistant import Assistant, with_llm
from invoicematch.workflow.runs import fresh_run

KINDS = ("explanation", "supplier_message")
LONGEST_SUBJECT, LONGEST_BODY = 200, 5000


@dataclass(frozen=True)
class Case:
    heading: Heading
    mismatches: list[Mismatch]


@dataclass(frozen=True)
class Written:
    text: Text
    written_by: str
    model: str | None
    note: str


def open_result(scope: Scope, result_id: int) -> MatchResult:
    result = scope.one(MatchResult, result_id)
    if result.run_id != fresh_run(scope).id:
        raise Conflict("This result is from an earlier check.")
    if result.outcome != "needs_review":
        raise Conflict("This invoice has no mismatch to explain.")
    return result


def read_case(scope: Scope, result_id: int, kind: str, wording: Wording) -> Case:
    result = open_result(scope, result_id)
    mismatches = mismatches_of(scope.all(MatchException, MatchException.result_id == result.id))
    if kind == "supplier_message":
        mismatches = mismatches_for_supplier(mismatches, wording)
        if not mismatches:
            raise Conflict("Nothing in this case needs the supplier.")
    return Case(heading_of(result), mismatches)


def heading_of(result: MatchResult) -> Heading:
    return Heading(
        result.supplier_name,
        result.invoice_number,
        result.invoice_date.isoformat(),
        str(result.invoice_total),
    )


def standard_message(result: MatchResult, exceptions: list[MatchException], wording: Wording) -> Text | None:
    mismatches = mismatches_for_supplier(mismatches_of(exceptions), wording)
    if not mismatches:
        return None
    return supplier_message(heading_of(result), requests(mismatches, wording), wording)


def mismatches_of(exceptions: list[MatchException]) -> list[Mismatch]:
    return [Mismatch(found.rule_id, found.facts) for found in exceptions]


def write_text(
    assistant: Assistant, engine: Engine, workspace_id: int, kind: str, case: Case, use_llm: bool
) -> Written:
    wording, note, middle = assistant.wording, "", None
    if use_llm:
        middle, note = with_llm(
            assistant,
            engine,
            workspace_id,
            lambda provider: write(kind, case.mismatches, wording, provider),
        )
    if kind == "explanation":
        text = Text("", middle) if middle else explanation(case.mismatches, wording)
    else:
        text = supplier_message(case.heading, middle or requests(case.mismatches, wording), wording)
    model = assistant.provider.model if middle else None
    return Written(text, "llm" if middle else "template", model, note)


def save_draft(scope: Scope, result_id: int, kind: str, written: Written) -> Draft:
    scope.lock()
    result = open_result(scope, result_id)
    draft = scope.add(
        Draft,
        result_id=result.id,
        entry_number=result.entry_number,
        fingerprint=result.fingerprint,
        kind=kind,
        subject=written.text.subject,
        body=written.text.body,
        written_by=written.written_by,
        model=written.model,
        status="draft",
        created_at=datetime.now(UTC),
    )
    actor = PERSON if written.written_by == "person" else SYSTEM
    details = {"draft": draft.id, "written_by": written.written_by, "model": written.model}
    record(scope, [entry(actor, f"{kind}_written", f"invoice {result.entry_number}", written.note, details)])
    return draft


def save_edited(scope: Scope, result_id: int, kind: str, subject: str, body: str) -> Draft:
    subject, body = " ".join(subject.split()), body.strip()
    if len(subject) > LONGEST_SUBJECT or not 1 <= len(body) <= LONGEST_BODY:
        raise Problem(
            f"Use at most {LONGEST_SUBJECT} characters for the subject and {LONGEST_BODY} for the text."
        )
    return save_draft(scope, result_id, kind, Written(Text(subject, body), "person", None, ""))


def current_drafts(scope: Scope, result: MatchResult) -> list[Draft]:
    same_case = (Draft.entry_number == result.entry_number, Draft.fingerprint == result.fingerprint)
    newest = (
        scope.first(Draft, *same_case, Draft.kind == kind, order_by=(Draft.id.desc(),)) for kind in KINDS
    )
    return [draft for draft in newest if draft]


def approve_message(scope: Scope, result_id: int, draft_id: int) -> Draft:
    scope.lock()
    result = open_result(scope, result_id)
    draft = next((found for found in current_drafts(scope, result) if found.id == draft_id), None)
    if draft is None:
        raise Conflict("There is a newer version of this text.")
    if draft.kind != "supplier_message" or draft.status == "approved":
        raise Conflict("Only a supplier message that is still a draft can be approved.")
    draft.status = "approved"
    note = "Ready to copy. Nothing was sent."
    details = {"draft": draft.id, "written_by": draft.written_by}
    record(
        scope, [entry(PERSON, "supplier_message_approved", f"invoice {result.entry_number}", note, details)]
    )
    return draft
