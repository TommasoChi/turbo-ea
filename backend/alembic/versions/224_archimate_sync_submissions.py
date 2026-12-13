"""Instance-local native Sync write protection and completed receipts."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "224"
down_revision = "223"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "diagrams",
        sa.Column(
            "archimate_sync_enabled", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.create_table(
        "archimate_sync_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "effective_actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("effective_role_key", sa.String(50), nullable=False),
        sa.Column(
            "diagram_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("diagrams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("submission_uuid", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("result_digest", sa.String(64), nullable=False),
        sa.Column("operation_results", postgresql.JSONB(), nullable=False),
        sa.Column(
            "mutation_batch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("mutation_batches.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "actor_id",
            "diagram_id",
            "submission_uuid",
            name="uq_archimate_sync_actor_diagram_submission",
        ),
    )


def downgrade() -> None:
    op.drop_table("archimate_sync_submissions")
    op.drop_column("diagrams", "archimate_sync_enabled")
