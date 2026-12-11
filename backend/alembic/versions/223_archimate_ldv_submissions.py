"""Instance-local atomic LDV native creation receipts."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "223"
down_revision = "222"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "archimate_ldv_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("submission_uuid", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "diagram_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagrams.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "actor_id", "submission_uuid", name="uq_archimate_ldv_actor_submission"
        ),
    )


def downgrade() -> None:
    op.drop_table("archimate_ldv_submissions")
