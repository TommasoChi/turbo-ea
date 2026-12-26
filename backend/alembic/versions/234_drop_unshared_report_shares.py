"""Delete the shares of saved reports and inventory views that are no longer shared.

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
views = sa.table("bookmarks", sa.column("id", sa.Uuid), sa.column("visibility", sa.String))
view_shares = sa.table("bookmark_shares", sa.column("bookmark_id", sa.Uuid))


def upgrade() -> None:
    for item, owned_by in ((reports, shares.c.saved_report_id), (views, view_shares.c.bookmark_id)):
        unshared = sa.select(item.c.id).where(item.c.visibility != "shared")
        op.execute(sa.delete(owned_by.table).where(owned_by.in_(unshared)))


def downgrade() -> None:
    """Nothing to undo: deleted shares cannot be restored."""
