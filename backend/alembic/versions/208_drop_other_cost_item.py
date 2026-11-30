"""Drop the cost item type ``other`` ("Other costs") unless a card still records an amount on it.

Revision ID: 208
Revises: 207
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "208"
down_revision = "207"
branch_labels = None
depends_on = None

KEY = "other"
LABEL = "Other costs"

item_types = sa.table(
    "cost_item_types",
    sa.column("id", sa.Uuid),
    sa.column("key", sa.String),
    sa.column("label", sa.String),
    sa.column("sort_order", sa.Integer),
    sa.column("archived", sa.Boolean),
)
card_costs = sa.table("card_costs", sa.column("items", JSONB))


def upgrade() -> None:
    used = sa.exists().where(card_costs.c["items"].has_key(KEY))
    op.execute(sa.delete(item_types).where(item_types.c.key == KEY, ~used))


def downgrade() -> None:
    absent = ~sa.exists().where(item_types.c.key == KEY)
    next_order = sa.select(
        sa.func.gen_random_uuid(),
        sa.literal(KEY),
        sa.literal(LABEL),
        sa.select(sa.func.coalesce(sa.func.max(item_types.c.sort_order) + 1, 0)).scalar_subquery(),
        sa.false(),
    ).where(absent)
    op.execute(
        sa.insert(item_types).from_select(
            ["id", "key", "label", "sort_order", "archived"], next_order
        )
    )
