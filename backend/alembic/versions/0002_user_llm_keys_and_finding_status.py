"""user llm keys + finding triage status

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06 07:00:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_llm_keys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("key_encrypted", sa.Text(), nullable=False),
        sa.Column("key_hint", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.add_column("findings", sa.Column("status", sa.String(length=20), nullable=False, server_default="open"))
    op.create_index(op.f("ix_findings_status"), "findings", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_findings_status"), table_name="findings")
    op.drop_column("findings", "status")
    op.drop_table("user_llm_keys")
