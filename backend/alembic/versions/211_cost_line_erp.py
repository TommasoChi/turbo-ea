"""Add ppm_cost_lines.erp and the Initiative ``costErp`` field.

Revision ID: 211
Revises: 210

``costErp`` is the sum of an Initiative's cost-line ERP values, kept by PPM like
``costActual``. The column starts at 0 on every row, so there is nothing to backfill. The
field step is guarded and idempotent: it adds the field to the Initiative type only when
missing, and refuses a clashing ``costErp`` field or custom cost-item field keyed ``erp``.
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "211"
down_revision = "210"
branch_labels = None
depends_on = None

FIELD_KEY = "costErp"
SIBLING_KEY = "costActual"
CUSTOM_FIELDS_KEY = "pml.financial_fields.cost_item"

card_types = sa.table(
    "card_types",
    sa.column("key", sa.String),
    sa.column("fields_schema", JSONB),
)
cards = sa.table(
    "cards",
    sa.column("type", sa.String),
    sa.column("attributes", JSONB),
)
settings = sa.table(
    "app_settings",
    sa.column("id", sa.String),
    sa.column("general_settings", JSONB),
)


def _add_field(connection) -> None:
    config = connection.execute(
        sa.select(settings.c.general_settings[CUSTOM_FIELDS_KEY]).where(settings.c.id == "default")
    ).scalar_one_or_none()
    custom = config.get("fields") if isinstance(config, dict) else None
    if any(isinstance(f, dict) and f.get("key") == "erp" for f in custom or []):
        raise RuntimeError(
            "A custom cost-item field keyed 'erp' exists; rename it in Admin > Settings > "
            "Project Master List before upgrading, because 'erp' is now a built-in cost-line value"
        )
    schema = connection.execute(
        sa.select(card_types.c.fields_schema).where(card_types.c.key == "Initiative")
    ).scalar_one_or_none()
    if schema is None:
        return
    sections = [s for s in schema if isinstance(s, dict)]
    fields = [f for s in sections for f in (s.get("fields") or []) if isinstance(f, dict)]
    existing = next((f for f in fields if f.get("key") == FIELD_KEY), None)
    if existing is not None:
        if existing.get("type") != "cost":
            raise RuntimeError(f"Initiative field {FIELD_KEY} exists and is not a cost field")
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


def _remove_field(connection) -> None:
    schema = connection.execute(
        sa.select(card_types.c.fields_schema).where(card_types.c.key == "Initiative")
    ).scalar_one_or_none()
    if schema is None:
        return
    sections = [s for s in schema if isinstance(s, dict)]
    fields = [f for s in sections for f in (s.get("fields") or []) if isinstance(f, dict)]
    if not any(f.get("key") == FIELD_KEY and f.get("type") == "cost" for f in fields):
        return
    for section in sections:
        section["fields"] = [
            f
            for f in section.get("fields") or []
            if not (isinstance(f, dict) and f.get("key") == FIELD_KEY)
        ]
    connection.execute(
        card_types.update().where(card_types.c.key == "Initiative").values(fields_schema=schema)
    )
    connection.execute(
        cards.update()
        .where(cards.c.type == "Initiative", cards.c.attributes.has_key(FIELD_KEY))
        .values(attributes=cards.c.attributes.op("-")(FIELD_KEY))
    )


def upgrade() -> None:
    op.add_column(
        "ppm_cost_lines",
        sa.Column("erp", sa.Float(), nullable=False, server_default="0"),
    )
    _add_field(op.get_bind())


def downgrade() -> None:
    _remove_field(op.get_bind())
    op.drop_column("ppm_cost_lines", "erp")
