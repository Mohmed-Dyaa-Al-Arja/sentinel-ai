"""bind analyst conversations to one project"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("assistant_conversations") as batch:
        batch.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_conversation_project", "projects", ["project_id"], ["id"], ondelete="SET NULL")


def downgrade():
    with op.batch_alter_table("assistant_conversations") as batch:
        batch.drop_constraint("fk_conversation_project", type_="foreignkey")
        batch.drop_column("project_id")
