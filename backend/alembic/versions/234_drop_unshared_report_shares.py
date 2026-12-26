"""Delete the shares of saved reports that are no longer shared.

Revision ID: 234
Revises: 233
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "234"
down_revision: str | None = "233"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Literals rather than model imports, so the migration keeps describing the database as it was.
reports = sa.table("saved_reports", sa.column("id", sa.Uuid), sa.column("visibility", sa.String))
shares = sa.table("saved_report_shares", sa.column("saved_report_id", sa.Uuid))


def upgrade() -> None:
    unshared = sa.select(reports.c.id).where(reports.c.visibility != "shared")
    op.execute(sa.delete(shares).where(shares.c.saved_report_id.in_(unshared)))


def downgrade() -> None:
    """Nothing to undo: deleted shares cannot be restored."""
