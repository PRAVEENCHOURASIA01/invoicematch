from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

Outcome = Literal["cleared", "needs_review", "waiting_for_gstr2b"]
ReviewStatus = Literal["not_needed", "open", "approved", "rejected"]
Actor = Literal["person", "engine", "system"]


class Shape(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class WorkspaceOut(Shape):
    expires_at: datetime
    data_version: int


class MappingIn(Shape):
    fields: dict[str, str | None]
    date_format: str
    number_format: str


class MappingOut(MappingIn):
    approved_at: datetime


class UploadOut(Shape):
    id: int
    kind: str
    source_name: str
    file_name: str
    headers: list[str]
    row_count: int
    rows_set_aside: int
    status: str
    created_at: datetime


class UploadDetail(UploadOut):
    sample_rows: list[list[str]]
    saved_mapping: MappingOut | None


class IssueOut(Shape):
    code: str
    message: str
    field: str | None
    blocks: bool


class SuggestedField(Shape):
    field: str
    label: str
    required: bool
    column: str | None
    source: Literal["saved", "rules", "llm", "none"]
    reason: str


class SuggestedFormat(Shape):
    name: str | None
    reason: str


class SuggestionOut(Shape):
    fields: list[SuggestedField]
    date_format: SuggestedFormat
    number_format: SuggestedFormat
    model: str | None
    note: str


class SourceRowOut(Shape):
    id: int
    kind: str
    file_name: str
    row_number: int
    values: dict[str, str]
    fields: dict[str, str]
    issues: list[IssueOut]
    set_aside: bool


class FieldOut(Shape):
    name: str
    label: str
    kind: str
    required: bool


class SchemaOut(Shape):
    llm: str | None
    kinds: dict[str, list[FieldOut]]
    date_formats: list[str]
    number_formats: list[str]
    max_file_bytes: int


class RunOut(Shape):
    id: int
    engine_version: str
    config_snapshot: dict
    started_at: datetime
    finished_at: datetime


class ExceptionOut(Shape):
    type: str
    rule_id: str
    facts: dict
    overpayment: Decimal
    credit: Decimal
    explanation: str


class ResultOut(Shape):
    id: int
    entry_number: str
    supplier_gstin: str
    supplier_name: str
    invoice_number: str
    invoice_date: date
    invoice_total: Decimal
    outcome: Outcome
    order_level: str
    order_number: str | None
    filing_level: str
    filed_number: str | None
    overpayment_at_risk: Decimal
    credit_at_risk: Decimal
    amount_at_risk: Decimal
    review_status: ReviewStatus
    exceptions: list[ExceptionOut]


class DraftIn(Shape):
    subject: str
    body: str


class DraftOut(DraftIn):
    id: int
    kind: str
    written_by: str
    model: str | None
    status: str
    created_at: datetime


class NewDraftOut(DraftOut):
    note: str


class DraftRequest(Shape):
    kind: Literal["explanation", "supplier_message"]
    use_llm: bool = True


class ResultDetail(ResultOut):
    rows: list[SourceRowOut]
    drafts: list[DraftOut]
    standard_message: DraftIn | None


class ReviewIn(Shape):
    decision: Literal["approved", "rejected"]
    reason: str


class ExceptionTotal(Shape):
    invoices: int
    overpayment: Decimal
    credit: Decimal


class DashboardOut(Shape):
    run_id: int
    checked_at: datetime
    is_stale: bool
    invoices: int
    outcomes: dict[str, int]
    review_status: dict[str, int]
    open_exceptions: dict[str, ExceptionTotal]
    open_overpayment_at_risk: Decimal
    open_credit_at_risk: Decimal
    rows_set_aside: dict[str, int]


class AuditOut(Shape):
    id: int
    occurred_at: datetime
    actor_type: str
    actor_name: str
    action: str
    subject: str
    reason: str
    details: dict
