"""Persist the language profile of native diagrams only.

Revision ID: 225
Revises: 224
"""

import sqlalchemy as sa

from alembic import op

revision = "225"
down_revision = "224"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("diagrams", sa.Column("archimate_version", sa.String(10), nullable=True))
    diagrams = sa.table("diagrams", sa.column("kind"), sa.column("archimate_version"))
    op.get_bind().execute(
        diagrams.update().where(diagrams.c.kind == "archimate").values(archimate_version="3.2")
    )
    op.create_check_constraint(
        "ck_diagrams_archimate_version",
        "diagrams",
        "(kind = 'archimate' AND archimate_version IS NOT NULL AND archimate_version = '3.2') "
        "OR (kind <> 'archimate' AND archimate_version IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_diagrams_archimate_version", "diagrams", type_="check")
    op.drop_column("diagrams", "archimate_version")
