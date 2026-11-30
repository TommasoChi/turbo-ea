"""Add ppm_cost_lines.erp and the Initiative ``costErp`` field.

Revision ID: 208
Revises: 207

``costErp`` is the sum of an Initiative's cost-line ERP values, kept by PPM like
``costActual``. The step is guarded and idempotent: it adds the field to the
Initiative type only when missing, and writes ``costErp`` only on cards whose
lines carry an ERP value.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "208"
down_revision = "207"
branch_labels = None
depends_on = None

FIELD_KEY = "costErp"
SIBLING_KEY = "costActual"

card_types = sa.table(
    "card_types",
    sa.column("key", sa.String),
    sa.column("fields_schema", JSONB),
)
cards = sa.table(
    "cards",
    sa.column("id", sa.Uuid),
    sa.column("type", sa.String),
    sa.column("attributes", JSONB),
)
cost_lines = sa.table(
    "ppm_cost_lines",
    sa.column("initiative_id", sa.Uuid),
    sa.column("erp", sa.Float),
)


def _add_field(connection) -> None:
    schema = connection.execute(
        sa.select(card_types.c.fields_schema).where(card_types.c.key == "Initiative")
    ).scalar_one_or_none()
    if schema is None:
        return
    sections = [s for s in schema if isinstance(s, dict)]
    fields = [f for s in sections for f in (s.get("fields") or []) if isinstance(f, dict)]
    if any(f.get("key") == FIELD_KEY for f in fields):
        return
    target = next(
        (s for s in sections if any(f.get("key") == SIBLING_KEY for f in s.get("fields") or [])),
        None,
    )
    if target is None:
        target = {"section": "Cost & Timeline", "fields": []}
        schema.append(target)
    target["fields"].append(
        {"key": FIELD_KEY, "label": "Cost ERP", "type": "cost", "weight": 0, "built_in": True}
    )
    connection.execute(
        card_types.update().where(card_types.c.key == "Initiative").values(fields_schema=schema)
    )


def _backfill_totals(connection) -> None:
    totals = connection.execute(
        sa.select(cost_lines.c.initiative_id, sa.func.sum(cost_lines.c.erp))
        .group_by(cost_lines.c.initiative_id)
        .having(sa.func.sum(cost_lines.c.erp) != 0)
    ).all()
    for initiative_id, total in totals:
        attrs = connection.execute(
            sa.select(cards.c.attributes).where(
                cards.c.id == initiative_id, cards.c.type == "Initiative"
            )
        ).scalar_one_or_none()
        if attrs is None or attrs.get(FIELD_KEY) == float(total):
            continue
        connection.execute(
            cards.update()
            .where(cards.c.id == initiative_id)
            .values(attributes={**attrs, FIELD_KEY: float(total)})
        )


def backfill_cost_erp(connection) -> None:
    _add_field(connection)
    _backfill_totals(connection)


def upgrade() -> None:
    op.add_column(
        "ppm_cost_lines",
        sa.Column("erp", sa.Float(), nullable=False, server_default="0"),
    )
    backfill_cost_erp(op.get_bind())


def downgrade() -> None:
    op.drop_column("ppm_cost_lines", "erp")
