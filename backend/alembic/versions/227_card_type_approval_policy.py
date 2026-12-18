"""Per-card-type approval requirements (discussion #1494).

Two columns on ``card_types``:

- ``approval_requires_fields`` Boolean NOT NULL default false — approving a
  card of the type needs every visible required field filled;
- ``approval_min_data_quality`` SmallInteger nullable — approving needs at
  least this data-quality score as displayed (1-100); NULL is no minimum.

Both are off for every existing type, so approval behaves exactly as before
until an admin opts in. The gate lives in ``app/services/approval_gate.py``.

Revision ID: 227
Revises: 226
"""

import sqlalchemy as sa

from alembic import op

revision: str = "227"
down_revision: str | None = "226"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "card_types",
        sa.Column(
            "approval_requires_fields",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "card_types",
        sa.Column("approval_min_data_quality", sa.SmallInteger(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("card_types", "approval_min_data_quality")
    op.drop_column("card_types", "approval_requires_fields")
