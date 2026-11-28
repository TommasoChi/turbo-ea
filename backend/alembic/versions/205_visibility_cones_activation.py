"""Require explicit visibility-cone activation after upgrade.

Revision ID: 205
Revises: 204
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "205"
down_revision = "204"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "app_settings",
        sa.Column(
            "organization_visibility_cones", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    settings = sa.table(
        "app_settings",
        sa.column("id", sa.String()),
        sa.column("general_settings", JSONB()),
    )
    general = settings.c.general_settings
    op.get_bind().execute(
        settings.update()
        .where(
            settings.c.id == "default",
            sa.func.jsonb_typeof(general) == "object",
            general.has_key("organizationVisibilityCones"),
        )
        .values(general_settings=general.op("-")("organizationVisibilityCones"))
    )


def downgrade():
    # Activation before chart review cannot be recovered safely.
    op.drop_column("app_settings", "organization_visibility_cones")
