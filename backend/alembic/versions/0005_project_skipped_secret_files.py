"""projects.skipped_secret_files: names of credential files dropped at upload

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("skipped_secret_files", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "skipped_secret_files")
