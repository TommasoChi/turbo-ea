"""Add required stakeholder role configuration and upgrade built-in defaults.

Revision ID: 206
Revises: 205
"""

import sqlalchemy as sa

from alembic import op

revision = "206"
down_revision = "205"
branch_labels = None
depends_on = None

REQUIRED_ROLES = {
    "Initiative": {"responsible", "itProjectManager", "costController", "businessSponsor"},
    "Application": {
        "responsible",
        "technicalApplicationOwner",
        "businessApplicationOwner",
        "costController",
    },
    "ITComponent": {"responsible", "technicalComponentOwner", "costController"},
    "Provider": {"responsible"},
    "Organization": {"responsible"},
    "BusinessProcess": {"responsible", "processDesign", "processOwner"},
}


def upgrade() -> None:
    op.add_column(
        "stakeholder_role_definitions",
        sa.Column("is_required", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    types = sa.table(
        "card_types", sa.column("key", sa.String()), sa.column("built_in", sa.Boolean())
    )
    definitions = sa.table(
        "stakeholder_role_definitions",
        sa.column("card_type_key", sa.String()),
        sa.column("key", sa.String()),
        sa.column("is_required", sa.Boolean()),
    )
    built_in_types = sa.select(types.c.key).where(types.c.built_in.is_(True))
    connection = op.get_bind()
    for type_key, role_keys in REQUIRED_ROLES.items():
        connection.execute(
            definitions.update()
            .where(
                definitions.c.card_type_key == type_key,
                definitions.c.card_type_key.in_(built_in_types),
                definitions.c.key.in_(sorted(role_keys)),
            )
            .values(is_required=True)
        )


def downgrade() -> None:
    op.drop_column("stakeholder_role_definitions", "is_required")
