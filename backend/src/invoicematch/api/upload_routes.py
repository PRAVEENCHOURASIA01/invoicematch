from typing import Annotated

from fastapi import APIRouter, Form, Query, Request, UploadFile

from invoicematch.api.context import context_of, scoped
from invoicematch.api.shapes import (
    FieldOut,
    MappingIn,
    MappingOut,
    SchemaOut,
    SourceRowOut,
    SuggestedField,
    SuggestedFormat,
    SuggestionOut,
    UploadDetail,
    UploadOut,
)
from invoicematch.ingest.cells import from_json
from invoicematch.ingest.mapping import Mapping
from invoicematch.ingest.schema import SCHEMA
from invoicematch.ingest.suggest import Columns
from invoicematch.ingest.values import DATE_FORMATS, NUMBER_FORMATS
from invoicematch.store.scope import Scope
from invoicematch.store.tables import SourceRow, Upload
from invoicematch.workflow.assistant import Suggestion, from_saved, suggest_mapping
from invoicematch.workflow.reports import source_row
from invoicematch.workflow.uploads import (
    add_upload,
    approve_mapping,
    log_suggestion,
    remove_upload,
    saved_mapping,
    stored_sheet,
    usable_upload,
)

router = APIRouter(prefix="/api", tags=["uploads"])
SAMPLE_ROWS = 5


@router.get("/schema")
def schema(request: Request) -> SchemaOut:
    provider = context_of(request).assistant.provider
    kinds = {
        kind: [
            FieldOut(name=name, label=field.label, kind=field.kind, required=field.required)
            for name, field in fields.items()
        ]
        for kind, fields in SCHEMA.items()
    }
    return SchemaOut(
        kinds=kinds,
        date_formats=list(DATE_FORMATS),
        number_formats=list(NUMBER_FORMATS),
        max_file_bytes=context_of(request).file_limits.max_bytes,
        llm=provider.model if provider else None,
    )


def detail(scope: Scope, upload: Upload) -> UploadDetail:
    rows = scope.all(
        SourceRow, SourceRow.upload_id == upload.id, order_by=(SourceRow.row_number,), limit=SAMPLE_ROWS
    )
    saved = saved_mapping(scope, upload)
    return UploadDetail(
        **UploadOut.model_validate(upload).model_dump(),
        sample_rows=[[from_json(cell).text for cell in row.raw] for row in rows],
        saved_mapping=MappingOut.model_validate(saved) if saved else None,
    )


@router.post("/uploads", status_code=201)
def upload(
    request: Request, file: UploadFile, kind: Annotated[str, Form()], source_name: Annotated[str, Form()]
) -> UploadDetail:
    context = context_of(request)
    limits = context.file_limits
    content = file.file.read(limits.max_bytes + 1)
    with scoped(request) as scope:
        added = add_upload(
            scope,
            kind,
            source_name,
            file.filename or "",
            content,
            limits,
            context.visitor_limits.max_uploads,
        )
        return detail(scope, added)


@router.get("/uploads")
def uploads(request: Request) -> list[UploadOut]:
    with scoped(request) as scope:
        return [UploadOut.model_validate(found) for found in scope.all(Upload, Upload.status != "removed")]


@router.get("/uploads/{upload_id}")
def one_upload(request: Request, upload_id: int) -> UploadDetail:
    with scoped(request) as scope:
        return detail(scope, scope.one(Upload, upload_id))


@router.post("/uploads/{upload_id}/suggestion")
def suggest(request: Request, upload_id: int) -> SuggestionOut:
    context = context_of(request)
    with scoped(request) as scope:
        workspace_id = scope.workspace.id
        upload = usable_upload(scope, upload_id)
        kind, source_name = upload.kind, upload.source_name
        saved = saved_mapping(scope, upload)
        columns = Columns(stored_sheet(scope, upload), context.states)
    if saved:
        mapping = Mapping(saved.fields, saved.date_format, saved.number_format)
        found = from_saved(kind, mapping, source_name)
    else:
        found = suggest_mapping(context.assistant, context.engine, workspace_id, kind, columns)
    with scoped(request, count=False) as scope:
        log_suggestion(scope, upload_id, found)
    return suggestion_out(kind, found)


def suggestion_out(kind: str, found: Suggestion) -> SuggestionOut:
    fields = [
        SuggestedField(
            field=name,
            label=field.label,
            required=field.required,
            column=found.choices[name].column,
            source=found.choices[name].source,
            reason=found.choices[name].reason,
        )
        for name, field in SCHEMA[kind].items()
    ]
    return SuggestionOut(
        fields=fields,
        date_format=SuggestedFormat.model_validate(found.date_format),
        number_format=SuggestedFormat.model_validate(found.number_format),
        model=found.model,
        note=found.note,
    )


@router.put("/uploads/{upload_id}/mapping")
def map_columns(request: Request, upload_id: int, body: MappingIn) -> UploadDetail:
    context = context_of(request)
    mapping = Mapping(body.fields, body.date_format, body.number_format)
    with scoped(request) as scope:
        return detail(scope, approve_mapping(scope, upload_id, mapping, context.states, context.rules))


@router.get("/uploads/{upload_id}/rows")
def rows(
    request: Request,
    upload_id: int,
    only_set_aside: bool = False,
    after: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[SourceRowOut]:
    with scoped(request) as scope:
        found = scope.one(Upload, upload_id)
        where = [SourceRow.upload_id == found.id, SourceRow.row_number > after]
        if only_set_aside:
            where.append(SourceRow.set_aside)
        wanted = scope.all(SourceRow, *where, order_by=(SourceRow.row_number,), limit=limit)
        return [SourceRowOut(**source_row(row, found)) for row in wanted]


@router.delete("/uploads/{upload_id}", status_code=204)
def remove(request: Request, upload_id: int) -> None:
    with scoped(request) as scope:
        remove_upload(scope, upload_id)
