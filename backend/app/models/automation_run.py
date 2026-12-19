"""One execution of an automation rule.

Instance-local: not part of workspace transfer.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDMixin


class AutomationRun(Base, UUIDMixin):
    __tablename__ = "automations_runs"
    __table_args__ = (
        Index("ix_automations_runs_rule_started", "rule_id", "started_at"),
        Index("ix_automations_runs_subject_started", "subject_id", "started_at"),
    )

    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("automations_rules.id", ondelete="CASCADE"), nullable=False
    )
    execution_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # The card's type when the run began: tells who may see a run once the card is deleted.
    subject_type: Mapped[str | None] = mapped_column(String(100))
    subject_name: Mapped[str | None] = mapped_column(String(500))
    trigger_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    # running / done / failed
    state: Mapped[str] = mapped_column(String(20), nullable=False)
    # No FK: mutation batches are deleted after 15 days.
    batch_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
