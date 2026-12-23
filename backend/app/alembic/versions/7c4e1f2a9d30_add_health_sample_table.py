"""add health_sample table

Revision ID: 7c4e1f2a9d30
Revises: d62c3e5f0841
Create Date: 2026-12-23 07:10:00.000000

"""

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = "7c4e1f2a9d30"
down_revision = "d62c3e5f0841"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "health_sample",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "metric", sqlmodel.sql.sqltypes.AutoString(length=30), nullable=False
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column(
            "source", sqlmodel.sql.sqltypes.AutoString(length=30), nullable=False
        ),
        sa.Column("received_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("metric", "day", "source"),
    )
    op.create_index(
        op.f("ix_health_sample_metric"), "health_sample", ["metric"], unique=False
    )
    op.create_index(
        op.f("ix_health_sample_day"), "health_sample", ["day"], unique=False
    )


def downgrade():
    op.drop_index(op.f("ix_health_sample_day"), table_name="health_sample")
    op.drop_index(op.f("ix_health_sample_metric"), table_name="health_sample")
    op.drop_table("health_sample")
