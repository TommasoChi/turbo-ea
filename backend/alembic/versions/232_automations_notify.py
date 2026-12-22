"""Add the queue and the quiet-period state of rule notifications."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "232"
down_revision = "231"
branch_labels = None
depends_on = None


def _fk(name: str, target: str, **kw) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey(target, ondelete="CASCADE"),
        nullable=False,
        **kw,
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "automations_notify_queue",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        _fk("rule_id", "automations_rules.id"),
        _fk("user_id", "users.id"),
        _fk("card_id", "cards.id"),
        sa.Column("card_name", sa.String(500), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("summary_title", sa.Text, nullable=True),
        *_timestamps(),
    )
    op.create_index(
        "ix_automations_notify_queue_rule_user",
        "automations_notify_queue",
        ["rule_id", "user_id"],
    )
    op.create_table(
        "automations_notify_state",
        _fk("rule_id", "automations_rules.id", primary_key=True),
        _fk("user_id", "users.id", primary_key=True),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
    )


def downgrade() -> None:
    op.drop_table("automations_notify_state")
    op.drop_table("automations_notify_queue")
