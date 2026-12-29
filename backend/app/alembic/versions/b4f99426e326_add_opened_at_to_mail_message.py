"""add opened_at to mail_message

Revision ID: b4f99426e326
Revises: a32bda2a9177
Create Date: 2026-12-29 06:51:54.715270

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# revision identifiers, used by Alembic.
revision = "b4f99426e326"
down_revision = "a32bda2a9177"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "mail_message",
        sa.Column("opened_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
    )


def downgrade():
    op.drop_column("mail_message", "opened_at")
