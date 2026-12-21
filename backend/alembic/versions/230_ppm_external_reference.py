"""An optional external reference on PPM work packages and tasks (discussion 1525).

Two nullable columns on ``ppm_wbs`` and ``ppm_tasks``: ``external_url`` (an
http(s) link to the item in another tool such as Jira, Planner or Azure DevOps)
and ``external_ref`` (an optional display name such as ``PROJ-123``). A link
only: nothing is synchronised. Validation is in
``app/services/ppm_external_ref.py``. Nothing to backfill.

Revision ID: 230
Revises: 229
"""

import sqlalchemy as sa

from alembic import op

revision: str = "230"
down_revision: str | None = "229"
branch_labels: str | None = None
depends_on: str | None = None

_TABLES = ("ppm_wbs", "ppm_tasks")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(table, sa.Column("external_url", sa.String(2048), nullable=True))
        op.add_column(table, sa.Column("external_ref", sa.String(200), nullable=True))


def downgrade() -> None:
    for table in _TABLES:
        op.drop_column(table, "external_ref")
        op.drop_column(table, "external_url")
