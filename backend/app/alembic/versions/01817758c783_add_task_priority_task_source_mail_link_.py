"""add task priority, task source mail link and mail handled_at

Revision ID: 01817758c783
Revises: 2b2256559d7d
Create Date: 2026-12-29 05:41:45.714865

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# revision identifiers, used by Alembic.
revision = "01817758c783"
down_revision = "2b2256559d7d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "mail_message",
        sa.Column("handled_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    )
    op.add_column(
        "task",
        sa.Column(
            "priority",
            sqlmodel.sql.sqltypes.AutoString(length=10),
            nullable=False,
            server_default="medium",
        ),
    )
    op.add_column("task", sa.Column("source_mail_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_task_source_mail_id_mail_message",
        "task",
        "mail_message",
        ["source_mail_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "fk_task_source_mail_id_mail_message", "task", type_="foreignkey"
    )
    op.drop_column("task", "source_mail_id")
    op.drop_column("task", "priority")
    op.drop_column("mail_message", "handled_at")
