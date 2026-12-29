"""work section follow ups and publish task link

Revision ID: c4692e33962c
Revises: b4f99426e326
Create Date: 2026-12-29 07:10:39.369020

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# revision identifiers, used by Alembic.
revision = "c4692e33962c"
down_revision = "b4f99426e326"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "job_application",
        sa.Column(
            "followup_snoozed_until", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True
        ),
    )
    op.add_column(
        "task",
        sa.Column("source_application_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "task_source_application_id_fkey",
        "task",
        "job_application",
        ["source_application_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "content_slot",
        sa.Column("publish_task_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "content_slot_publish_task_id_fkey",
        "content_slot",
        "task",
        ["publish_task_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "content_slot_publish_task_id_fkey", "content_slot", type_="foreignkey"
    )
    op.drop_column("content_slot", "publish_task_id")
    op.drop_constraint("task_source_application_id_fkey", "task", type_="foreignkey")
    op.drop_column("task", "source_application_id")
    op.drop_column("job_application", "followup_snoozed_until")
