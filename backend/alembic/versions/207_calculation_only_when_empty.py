"""Add calculations.only_when_empty (fill the field only while it is empty).

Revision ID: 207
Revises: 206
"""

import sqlalchemy as sa

from alembic import op

revision = "207"
down_revision = "206"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "calculations",
        sa.Column("only_when_empty", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("calculations", "only_when_empty")
