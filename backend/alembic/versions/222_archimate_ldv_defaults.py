"""Instance-local optional LDV defaults; legacy mappings remain unpreferred."""

import sqlalchemy as sa

from alembic import op

revision = "222"
down_revision = "221"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "enterprise_object_card_mappings",
        sa.Column("is_ldv_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "uq_enterprise_object_ldv_default",
        "enterprise_object_card_mappings",
        ["card_type_key", "card_subtype_key"],
        unique=True,
        postgresql_where=sa.column("is_ldv_default").is_(True),
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    op.drop_index("uq_enterprise_object_ldv_default", table_name="enterprise_object_card_mappings")
    op.drop_column("enterprise_object_card_mappings", "is_ldv_default")
