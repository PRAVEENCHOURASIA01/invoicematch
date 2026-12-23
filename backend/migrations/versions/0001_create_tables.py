import sqlalchemy as sa
from alembic import op

from invoicematch.store.types import ExactDecimal, Json, RowNumber, UtcDateTime

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "request_counters",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("window_start", UtcDateTime(timezone=True), nullable=False),
        sa.Column("count", RowNumber, nullable=False),
        sa.PrimaryKeyConstraint("key", "window_start", name=op.f("pk_request_counters")),
    )
    op.create_table(
        "workspaces",
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("token_hash", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("data_version", RowNumber, nullable=False),
        sa.Column("created_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column("expires_at", UtcDateTime(timezone=True), nullable=False),
        sa.CheckConstraint("state IN ('active', 'purging', 'purged')", name=op.f("ck_workspaces_state")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspaces")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_workspaces_token_hash")),
    )
    op.create_index(op.f("ix_workspaces_expires_at"), "workspaces", ["expires_at"], unique=False)
    op.create_table(
        "audit_log",
        sa.Column("occurred_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_name", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "details",
            Json,
            nullable=False,
        ),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('person', 'engine', 'system')", name=op.f("ck_audit_log_actor_type")
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_audit_log_workspace_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index(op.f("ix_audit_log_workspace_id"), "audit_log", ["workspace_id"], unique=False)
    op.create_table(
        "column_mappings",
        sa.Column("source_name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("header_fingerprint", sa.Text(), nullable=False),
        sa.Column(
            "fields",
            Json,
            nullable=False,
        ),
        sa.Column("date_format", sa.Text(), nullable=False),
        sa.Column("number_format", sa.Text(), nullable=False),
        sa.Column("approved_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_column_mappings_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_column_mappings")),
        sa.UniqueConstraint(
            "workspace_id",
            "source_name",
            "kind",
            "header_fingerprint",
            name=op.f("uq_column_mappings_source"),
        ),
    )
    op.create_index(
        op.f("ix_column_mappings_workspace_id"), "column_mappings", ["workspace_id"], unique=False
    )
    op.create_table(
        "invoices",
        sa.Column("entry_number", sa.Text(), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("supplier_name", sa.Text(), nullable=False),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("po_number", sa.Text(), nullable=False),
        sa.Column("place_of_supply", sa.Text(), nullable=False),
        sa.Column("invoice_total", ExactDecimal(14, 2), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_invoices_workspace_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoices")),
        sa.UniqueConstraint(
            "workspace_id", "entry_number", name=op.f("uq_invoices_workspace_id_entry_number")
        ),
    )
    op.create_index(op.f("ix_invoices_workspace_id"), "invoices", ["workspace_id"], unique=False)
    op.create_table(
        "match_runs",
        sa.Column("engine_version", sa.Text(), nullable=False),
        sa.Column(
            "config_snapshot",
            Json,
            nullable=False,
        ),
        sa.Column("data_version", RowNumber, nullable=False),
        sa.Column("started_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column("finished_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_match_runs_workspace_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_runs")),
    )
    op.create_index(op.f("ix_match_runs_workspace_id"), "match_runs", ["workspace_id"], unique=False)
    op.create_table(
        "uploads",
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source_name", sa.Text(), nullable=False),
        sa.Column("file_name", sa.Text(), nullable=False),
        sa.Column("file_hash", sa.Text(), nullable=False),
        sa.Column(
            "headers",
            Json,
            nullable=False,
        ),
        sa.Column("header_fingerprint", sa.Text(), nullable=False),
        sa.Column("row_count", RowNumber, nullable=False),
        sa.Column("rows_set_aside", RowNumber, nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.CheckConstraint(
            "kind IN ('purchase_order', 'goods_receipt', 'invoice', 'gstr2b')", name=op.f("ck_uploads_kind")
        ),
        sa.CheckConstraint("status IN ('needs_mapping', 'ready', 'removed')", name=op.f("ck_uploads_status")),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_uploads_workspace_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uploads")),
    )
    op.create_index(op.f("ix_uploads_workspace_id"), "uploads", ["workspace_id"], unique=False)
    op.create_table(
        "match_results",
        sa.Column("run_id", RowNumber, nullable=False),
        sa.Column("entry_number", sa.Text(), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("supplier_name", sa.Text(), nullable=False),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("invoice_total", ExactDecimal(14, 2), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("order_level", sa.Text(), nullable=False),
        sa.Column("order_number", sa.Text(), nullable=True),
        sa.Column("filing_level", sa.Text(), nullable=False),
        sa.Column("filed_number", sa.Text(), nullable=True),
        sa.Column("overpayment_at_risk", ExactDecimal(14, 2), nullable=False),
        sa.Column("credit_at_risk", ExactDecimal(14, 2), nullable=False),
        sa.Column("amount_at_risk", ExactDecimal(14, 2), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("review_status", sa.Text(), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.CheckConstraint(
            "outcome IN ('cleared', 'needs_review', 'waiting_for_gstr2b')",
            name=op.f("ck_match_results_outcome"),
        ),
        sa.CheckConstraint(
            "review_status IN ('not_needed', 'open', 'approved', 'rejected')",
            name=op.f("ck_match_results_review_status"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["match_runs.id"], name=op.f("fk_match_results_run_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_match_results_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_results")),
        sa.UniqueConstraint("run_id", "entry_number", name=op.f("uq_match_results_run_id_entry_number")),
    )
    op.create_index(
        "ix_match_results_queue", "match_results", ["run_id", "outcome", "amount_at_risk"], unique=False
    )
    op.create_index(op.f("ix_match_results_workspace_id"), "match_results", ["workspace_id"], unique=False)
    op.create_table(
        "source_rows",
        sa.Column("upload_id", RowNumber, nullable=False),
        sa.Column("row_number", RowNumber, nullable=False),
        sa.Column(
            "raw",
            Json,
            nullable=False,
        ),
        sa.Column(
            "issues",
            Json,
            nullable=False,
        ),
        sa.Column("set_aside", sa.Boolean(), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["upload_id"], ["uploads.id"], name=op.f("fk_source_rows_upload_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_source_rows_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_rows")),
        sa.UniqueConstraint("upload_id", "row_number", name=op.f("uq_source_rows_upload_id_row_number")),
    )
    op.create_index(op.f("ix_source_rows_workspace_id"), "source_rows", ["workspace_id"], unique=False)
    op.create_table(
        "goods_receipt_lines",
        sa.Column("grn_number", sa.Text(), nullable=False),
        sa.Column("received_on", sa.Date(), nullable=True),
        sa.Column("po_number", sa.Text(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("quantity", ExactDecimal(16, 4), nullable=False),
        sa.Column("source_row_id", RowNumber, nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["source_row_id"],
            ["source_rows.id"],
            name=op.f("fk_goods_receipt_lines_source_row_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_goods_receipt_lines_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goods_receipt_lines")),
    )
    op.create_index(
        op.f("ix_goods_receipt_lines_source_row_id"), "goods_receipt_lines", ["source_row_id"], unique=False
    )
    op.create_index(
        op.f("ix_goods_receipt_lines_workspace_id"), "goods_receipt_lines", ["workspace_id"], unique=False
    )
    op.create_table(
        "gstr2b_entries",
        sa.Column("return_period", sa.Date(), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("invoice_number", sa.Text(), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("taxable_value", ExactDecimal(14, 2), nullable=False),
        sa.Column("igst", ExactDecimal(14, 2), nullable=False),
        sa.Column("cgst", ExactDecimal(14, 2), nullable=False),
        sa.Column("sgst", ExactDecimal(14, 2), nullable=False),
        sa.Column("cess", ExactDecimal(14, 2), nullable=False),
        sa.Column("reverse_charge", sa.Boolean(), nullable=False),
        sa.Column("itc_available", sa.Boolean(), nullable=False),
        sa.Column("itc_reason", sa.Text(), nullable=False),
        sa.Column("source_row_id", RowNumber, nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["source_row_id"],
            ["source_rows.id"],
            name=op.f("fk_gstr2b_entries_source_row_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_gstr2b_entries_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gstr2b_entries")),
    )
    op.create_index(
        op.f("ix_gstr2b_entries_source_row_id"), "gstr2b_entries", ["source_row_id"], unique=False
    )
    op.create_index(op.f("ix_gstr2b_entries_workspace_id"), "gstr2b_entries", ["workspace_id"], unique=False)
    op.create_table(
        "invoice_lines",
        sa.Column("invoice_id", RowNumber, nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("quantity", ExactDecimal(16, 4), nullable=False),
        sa.Column("unit_price", ExactDecimal(16, 4), nullable=False),
        sa.Column("taxable_value", ExactDecimal(14, 2), nullable=False),
        sa.Column("gst_rate", ExactDecimal(5, 2), nullable=False),
        sa.Column("igst", ExactDecimal(14, 2), nullable=False),
        sa.Column("cgst", ExactDecimal(14, 2), nullable=False),
        sa.Column("sgst", ExactDecimal(14, 2), nullable=False),
        sa.Column("cess", ExactDecimal(14, 2), nullable=False),
        sa.Column("source_row_id", RowNumber, nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["invoice_id"], ["invoices.id"], name=op.f("fk_invoice_lines_invoice_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_row_id"],
            ["source_rows.id"],
            name=op.f("fk_invoice_lines_source_row_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_invoice_lines_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice_lines")),
    )
    op.create_index(op.f("ix_invoice_lines_invoice_id"), "invoice_lines", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_invoice_lines_source_row_id"), "invoice_lines", ["source_row_id"], unique=False)
    op.create_index(op.f("ix_invoice_lines_workspace_id"), "invoice_lines", ["workspace_id"], unique=False)
    op.create_table(
        "match_exceptions",
        sa.Column("result_id", RowNumber, nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("rule_id", sa.Text(), nullable=False),
        sa.Column(
            "facts",
            Json,
            nullable=False,
        ),
        sa.Column("overpayment", ExactDecimal(14, 2), nullable=False),
        sa.Column("credit", ExactDecimal(14, 2), nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["match_results.id"],
            name=op.f("fk_match_exceptions_result_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_match_exceptions_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_match_exceptions")),
    )
    op.create_index(op.f("ix_match_exceptions_result_id"), "match_exceptions", ["result_id"], unique=False)
    op.create_index(
        op.f("ix_match_exceptions_workspace_id"), "match_exceptions", ["workspace_id"], unique=False
    )
    op.create_table(
        "purchase_order_lines",
        sa.Column("po_number", sa.Text(), nullable=False),
        sa.Column("supplier_gstin", sa.Text(), nullable=False),
        sa.Column("item_code", sa.Text(), nullable=False),
        sa.Column("quantity", ExactDecimal(16, 4), nullable=False),
        sa.Column("unit_price", ExactDecimal(16, 4), nullable=False),
        sa.Column("gst_rate", ExactDecimal(5, 2), nullable=False),
        sa.Column("source_row_id", RowNumber, nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["source_row_id"],
            ["source_rows.id"],
            name=op.f("fk_purchase_order_lines_source_row_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_purchase_order_lines_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_lines")),
    )
    op.create_index(
        op.f("ix_purchase_order_lines_source_row_id"), "purchase_order_lines", ["source_row_id"], unique=False
    )
    op.create_index(
        op.f("ix_purchase_order_lines_workspace_id"), "purchase_order_lines", ["workspace_id"], unique=False
    )
    op.create_table(
        "result_evidence",
        sa.Column("result_id", RowNumber, nullable=False),
        sa.Column("source_row_id", RowNumber, nullable=False),
        sa.Column(
            "id",
            RowNumber,
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.ForeignKeyConstraint(
            ["result_id"], ["match_results.id"], name=op.f("fk_result_evidence_result_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["source_row_id"],
            ["source_rows.id"],
            name=op.f("fk_result_evidence_source_row_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f("fk_result_evidence_workspace_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_result_evidence")),
    )
    op.create_index(op.f("ix_result_evidence_result_id"), "result_evidence", ["result_id"], unique=False)
    op.create_index(
        op.f("ix_result_evidence_source_row_id"), "result_evidence", ["source_row_id"], unique=False
    )
    op.create_index(
        op.f("ix_result_evidence_workspace_id"), "result_evidence", ["workspace_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_result_evidence_workspace_id"), table_name="result_evidence")
    op.drop_index(op.f("ix_result_evidence_source_row_id"), table_name="result_evidence")
    op.drop_index(op.f("ix_result_evidence_result_id"), table_name="result_evidence")
    op.drop_table("result_evidence")
    op.drop_index(op.f("ix_purchase_order_lines_workspace_id"), table_name="purchase_order_lines")
    op.drop_index(op.f("ix_purchase_order_lines_source_row_id"), table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index(op.f("ix_match_exceptions_workspace_id"), table_name="match_exceptions")
    op.drop_index(op.f("ix_match_exceptions_result_id"), table_name="match_exceptions")
    op.drop_table("match_exceptions")
    op.drop_index(op.f("ix_invoice_lines_workspace_id"), table_name="invoice_lines")
    op.drop_index(op.f("ix_invoice_lines_source_row_id"), table_name="invoice_lines")
    op.drop_index(op.f("ix_invoice_lines_invoice_id"), table_name="invoice_lines")
    op.drop_table("invoice_lines")
    op.drop_index(op.f("ix_gstr2b_entries_workspace_id"), table_name="gstr2b_entries")
    op.drop_index(op.f("ix_gstr2b_entries_source_row_id"), table_name="gstr2b_entries")
    op.drop_table("gstr2b_entries")
    op.drop_index(op.f("ix_goods_receipt_lines_workspace_id"), table_name="goods_receipt_lines")
    op.drop_index(op.f("ix_goods_receipt_lines_source_row_id"), table_name="goods_receipt_lines")
    op.drop_table("goods_receipt_lines")
    op.drop_index(op.f("ix_source_rows_workspace_id"), table_name="source_rows")
    op.drop_table("source_rows")
    op.drop_index(op.f("ix_match_results_workspace_id"), table_name="match_results")
    op.drop_index("ix_match_results_queue", table_name="match_results")
    op.drop_table("match_results")
    op.drop_index(op.f("ix_uploads_workspace_id"), table_name="uploads")
    op.drop_table("uploads")
    op.drop_index(op.f("ix_match_runs_workspace_id"), table_name="match_runs")
    op.drop_table("match_runs")
    op.drop_index(op.f("ix_invoices_workspace_id"), table_name="invoices")
    op.drop_table("invoices")
    op.drop_index(op.f("ix_column_mappings_workspace_id"), table_name="column_mappings")
    op.drop_table("column_mappings")
    op.drop_index(op.f("ix_audit_log_workspace_id"), table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index(op.f("ix_workspaces_expires_at"), table_name="workspaces")
    op.drop_table("workspaces")
    op.drop_table("request_counters")
