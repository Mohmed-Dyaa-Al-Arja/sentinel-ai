"""members (role, last activity, google identity) + scan cancel flag

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06 07:20:00.000000
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("role", sa.String(length=20), nullable=False, server_default="member"))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("google_sub", sa.String(length=100), nullable=True))
    op.add_column("users", sa.Column("avatar_url", sa.String(length=500), nullable=True))
    op.create_unique_constraint("uq_users_google_sub", "users", ["google_sub"])
    # the oldest account owns an existing workspace
    op.execute("UPDATE users SET role = 'owner' WHERE id = (SELECT id FROM users ORDER BY created_at LIMIT 1)")
    op.add_column("scans", sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("scans", "cancel_requested")
    op.drop_constraint("uq_users_google_sub", "users", type_="unique")
    op.drop_column("users", "avatar_url")
    op.drop_column("users", "google_sub")
    op.drop_column("users", "last_active_at")
    op.drop_column("users", "role")
