"""add task life_area

Revision ID: a32bda2a9177
Revises: 01817758c783
Create Date: 2026-12-29 05:48:13.370468

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# revision identifiers, used by Alembic.
revision = "a32bda2a9177"
down_revision = "01817758c783"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "task",
        sa.Column(
            "life_area", sqlmodel.sql.sqltypes.AutoString(length=20), nullable=True
        ),
    )


def downgrade():
    op.drop_column("task", "life_area")
