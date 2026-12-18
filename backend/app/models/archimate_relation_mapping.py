"""Mapping per inventory relation and profile. Native mapping stays instance-local.

Draw.io values travel with the relation type, never by this local UUID.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class ArchimateRelationMapping(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "archimate_relation_mappings"
    __table_args__ = (
        UniqueConstraint(
            "relation_type_id", "archimate_version", name="uq_archimate_relation_version"
        ),
    )

    relation_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("relation_types.id", ondelete="CASCADE")
    )
    archimate_version: Mapped[str] = mapped_column(String(10))
    relationship: Mapped[str | None] = mapped_column(String(64))
    access_mode: Mapped[str | None] = mapped_column(String(16))
    inverse: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
