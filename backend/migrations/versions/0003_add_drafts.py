import sqlalchemy as sa
from alembic import op

from invoicematch.store.types import RowNumber, UtcDateTime

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "drafts",
        sa.Column("result_id", RowNumber, nullable=False),
        sa.Column("entry_number", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("written_by", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("created_at", UtcDateTime(timezone=True), nullable=False),
        sa.Column("id", RowNumber, sa.Identity(always=False), nullable=False),
        sa.Column("workspace_id", RowNumber, nullable=False),
        sa.CheckConstraint("kind IN ('explanation', 'supplier_message')", name=op.f("ck_drafts_kind")),
        sa.CheckConstraint("status IN ('draft', 'approved')", name=op.f("ck_drafts_status")),
        sa.CheckConstraint("written_by IN ('template', 'llm', 'person')", name=op.f("ck_drafts_written_by")),
        sa.ForeignKeyConstraint(
            ["result_id"], ["match_results.id"], name=op.f("fk_drafts_result_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name=op.f("fk_drafts_workspace_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
    )
    op.create_index("ix_drafts_case", "drafts", ["workspace_id", "entry_number", "kind"], unique=False)
    op.create_index(op.f("ix_drafts_result_id"), "drafts", ["result_id"], unique=False)
    op.create_index(op.f("ix_drafts_workspace_id"), "drafts", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_drafts_workspace_id"), table_name="drafts")
    op.drop_index(op.f("ix_drafts_result_id"), table_name="drafts")
    op.drop_index("ix_drafts_case", table_name="drafts")
    op.drop_table("drafts")
