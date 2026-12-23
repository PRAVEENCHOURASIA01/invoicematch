from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, MetaData, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from invoicematch.store.types import ExactDecimal, Json, RowNumber, UtcDateTime

Id = Annotated[int, mapped_column(RowNumber, Identity(), primary_key=True)]
Money = Annotated[Decimal, mapped_column(ExactDecimal(14, 2))]
Price = Annotated[Decimal, mapped_column(ExactDecimal(16, 4))]
Quantity = Annotated[Decimal, mapped_column(ExactDecimal(16, 4))]
Rate = Annotated[Decimal, mapped_column(ExactDecimal(5, 2))]
Moment = Annotated[datetime, mapped_column(UtcDateTime)]
NAMES = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMES)
    type_annotation_map = {str: Text, dict: Json, list: Json, int: RowNumber}


def one_of(column: str, *values: str) -> CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


def child_of(table: str) -> Mapped[int]:
    return mapped_column(ForeignKey(f"{table}.id", ondelete="CASCADE"), index=True)


class Workspace(Base):
    __tablename__ = "workspaces"
    __table_args__ = (one_of("state", "active", "purging", "purged"),)

    id: Mapped[Id]
    token_hash: Mapped[str | None] = mapped_column(unique=True)
    state: Mapped[str] = mapped_column(default="active")
    data_version: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[Moment]
    expires_at: Mapped[Moment] = mapped_column(index=True)


class RequestCounter(Base):
    __tablename__ = "request_counters"

    key: Mapped[str] = mapped_column(primary_key=True)
    window_start: Mapped[Moment] = mapped_column(primary_key=True)
    count: Mapped[int]


class Owned:
    id: Mapped[Id]

    @declared_attr
    def workspace_id(cls) -> Mapped[int]:
        return mapped_column(ForeignKey("workspaces.id"), index=True)


class Upload(Owned, Base):
    __tablename__ = "uploads"
    __table_args__ = (
        one_of("kind", "purchase_order", "goods_receipt", "invoice", "gstr2b"),
        one_of("status", "needs_mapping", "ready", "removed"),
    )

    kind: Mapped[str]
    source_name: Mapped[str]
    file_name: Mapped[str]
    file_hash: Mapped[str]
    headers: Mapped[list]
    header_fingerprint: Mapped[str]
    row_count: Mapped[int]
    rows_set_aside: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(default="needs_mapping")
    created_at: Mapped[Moment]


class ColumnMapping(Owned, Base):
    __tablename__ = "column_mappings"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id", "source_name", "kind", "header_fingerprint", name="uq_column_mappings_source"
        ),
    )

    source_name: Mapped[str]
    kind: Mapped[str]
    header_fingerprint: Mapped[str]
    fields: Mapped[dict]
    date_format: Mapped[str]
    number_format: Mapped[str]
    approved_at: Mapped[Moment]


class SourceRow(Owned, Base):
    __tablename__ = "source_rows"
    __table_args__ = (UniqueConstraint("upload_id", "row_number"),)

    upload_id: Mapped[int] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"))
    row_number: Mapped[int]
    raw: Mapped[list]
    issues: Mapped[list]
    set_aside: Mapped[bool] = mapped_column(default=False)


class FromSourceRow(Owned):
    @declared_attr
    def source_row_id(cls) -> Mapped[int]:
        return child_of("source_rows")


class PurchaseOrderLine(FromSourceRow, Base):
    __tablename__ = "purchase_order_lines"

    po_number: Mapped[str]
    supplier_gstin: Mapped[str]
    item_code: Mapped[str]
    quantity: Mapped[Quantity]
    unit_price: Mapped[Price]
    gst_rate: Mapped[Rate]


class GoodsReceiptLine(FromSourceRow, Base):
    __tablename__ = "goods_receipt_lines"

    grn_number: Mapped[str]
    received_on: Mapped[date | None]
    po_number: Mapped[str]
    item_code: Mapped[str]
    quantity: Mapped[Quantity]


class Invoice(Owned, Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("workspace_id", "entry_number"),)

    entry_number: Mapped[str]
    supplier_gstin: Mapped[str]
    supplier_name: Mapped[str]
    invoice_number: Mapped[str]
    invoice_date: Mapped[date]
    po_number: Mapped[str]
    place_of_supply: Mapped[str]
    invoice_total: Mapped[Money]


class InvoiceLine(FromSourceRow, Base):
    __tablename__ = "invoice_lines"

    invoice_id: Mapped[int] = child_of("invoices")
    item_code: Mapped[str]
    quantity: Mapped[Quantity]
    unit_price: Mapped[Price]
    taxable_value: Mapped[Money]
    gst_rate: Mapped[Rate]
    igst: Mapped[Money]
    cgst: Mapped[Money]
    sgst: Mapped[Money]
    cess: Mapped[Money]


class Gstr2bEntry(FromSourceRow, Base):
    __tablename__ = "gstr2b_entries"

    return_period: Mapped[date]
    supplier_gstin: Mapped[str]
    invoice_number: Mapped[str]
    invoice_date: Mapped[date]
    taxable_value: Mapped[Money]
    igst: Mapped[Money]
    cgst: Mapped[Money]
    sgst: Mapped[Money]
    cess: Mapped[Money]
    reverse_charge: Mapped[bool]
    itc_available: Mapped[bool]
    itc_reason: Mapped[str]


class MatchRun(Owned, Base):
    __tablename__ = "match_runs"

    engine_version: Mapped[str]
    config_snapshot: Mapped[dict]
    data_version: Mapped[int]
    started_at: Mapped[Moment]
    finished_at: Mapped[Moment]


class MatchResult(Owned, Base):
    __tablename__ = "match_results"
    __table_args__ = (
        one_of("outcome", "cleared", "needs_review", "waiting_for_gstr2b"),
        one_of("review_status", "not_needed", "open", "approved", "rejected"),
        UniqueConstraint("run_id", "entry_number"),
        Index("ix_match_results_queue", "run_id", "outcome", "amount_at_risk"),
    )

    run_id: Mapped[int] = mapped_column(ForeignKey("match_runs.id", ondelete="CASCADE"))
    entry_number: Mapped[str]
    supplier_gstin: Mapped[str]
    supplier_name: Mapped[str]
    invoice_number: Mapped[str]
    invoice_date: Mapped[date]
    invoice_total: Mapped[Money]
    outcome: Mapped[str]
    order_level: Mapped[str]
    order_number: Mapped[str | None]
    filing_level: Mapped[str]
    filed_number: Mapped[str | None]
    overpayment_at_risk: Mapped[Money]
    credit_at_risk: Mapped[Money]
    amount_at_risk: Mapped[Money]
    fingerprint: Mapped[str]
    review_status: Mapped[str]


class MatchException(Owned, Base):
    __tablename__ = "match_exceptions"

    result_id: Mapped[int] = child_of("match_results")
    type: Mapped[str]
    rule_id: Mapped[str]
    facts: Mapped[dict]
    overpayment: Mapped[Money]
    credit: Mapped[Money]


class ResultEvidence(Owned, Base):
    __tablename__ = "result_evidence"

    result_id: Mapped[int] = child_of("match_results")
    source_row_id: Mapped[int] = child_of("source_rows")


class Draft(Owned, Base):
    __tablename__ = "drafts"
    __table_args__ = (
        one_of("kind", "explanation", "supplier_message"),
        one_of("written_by", "template", "llm", "person"),
        one_of("status", "draft", "approved"),
        Index("ix_drafts_case", "workspace_id", "entry_number", "kind"),
    )

    result_id: Mapped[int] = child_of("match_results")
    entry_number: Mapped[str]
    fingerprint: Mapped[str]
    kind: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    written_by: Mapped[str]
    model: Mapped[str | None]
    status: Mapped[str]
    created_at: Mapped[Moment]


class AuditEntry(Owned, Base):
    __tablename__ = "audit_log"
    __table_args__ = (one_of("actor_type", "person", "engine", "system"),)

    occurred_at: Mapped[Moment]
    actor_type: Mapped[str]
    actor_name: Mapped[str]
    action: Mapped[str]
    subject: Mapped[str]
    reason: Mapped[str]
    details: Mapped[dict]
