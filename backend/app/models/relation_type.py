from __future__ import annotations

from sqlalchemy import Boolean, Column, Integer, String, Text, and_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.archimate_relation_mapping import ArchimateRelationMapping
from app.models.base import Base, TimestampMixin, UUIDMixin


class RelationType(Base, UUIDMixin, TimestampMixin):
    """Configurable metamodel: defines an allowed relation between two card types."""

    __tablename__ = "relation_types"

    # Built-in TEA keys are short (``relAppToBC``, …) but the migration
    # apply pipeline materialises custom source relation types using the
    # source's native name as the key. LeanIX in particular surfaces
    # synthetic concatenated names like ``proposedSolutionToApp…`` that
    # exceed 100 chars, so TEXT — source-agnostic, mirrors the staging
    # treatment in migration 097.
    key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    reverse_label: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    source_type_key: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type_key: Mapped[str] = mapped_column(String(100), nullable=False)
    cardinality: Mapped[str] = mapped_column(String(10), default="n:m")  # "1:1", "1:n", "n:m"
    attributes_schema: Mapped[list] = mapped_column(JSONB, default=list)
    built_in: Mapped[bool] = mapped_column(Boolean, default=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    translations: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    source_visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    source_mandatory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    target_visible: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    target_mandatory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Keep the physical legacy columns through the recovery window, outside
    # the ORM mapper. The 3.2 client fields expose only the versioned row.
    __table_args__ = (
        Column("archimate_type", String(64)),
        Column("archimate_access", String(16)),
        Column("archimate_reversed", Boolean, nullable=False, server_default="false"),
    )
    __mapper_args__ = {
        "exclude_properties": ["archimate_type", "archimate_access", "archimate_reversed"]
    }

    native_mapping: Mapped[ArchimateRelationMapping | None] = relationship(
        primaryjoin=lambda: and_(
            RelationType.id == ArchimateRelationMapping.relation_type_id,
            ArchimateRelationMapping.archimate_version == "3.2",
        ),
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __init__(self, **kwargs: object) -> None:
        # Keep new, unmapped types usable after flush without implicit async IO.
        self.native_mapping = None
        super().__init__(**kwargs)

    def _native(self) -> ArchimateRelationMapping:
        if self.native_mapping is None:
            self.native_mapping = ArchimateRelationMapping(archimate_version="3.2", inverse=False)
        return self.native_mapping

    @property
    def archimate_type(self) -> str | None:
        return self.native_mapping.relationship if self.native_mapping else None

    @archimate_type.setter
    def archimate_type(self, value: str | None) -> None:
        self._native().relationship = value

    @property
    def archimate_access(self) -> str | None:
        return self.native_mapping.access_mode if self.native_mapping else None

    @archimate_access.setter
    def archimate_access(self, value: str | None) -> None:
        self._native().access_mode = value

    @property
    def archimate_reversed(self) -> bool:
        return self.native_mapping.inverse if self.native_mapping else False

    @archimate_reversed.setter
    def archimate_reversed(self, value: bool) -> None:
        self._native().inverse = value

    # Whether the UI offers the relation lifecycle editor on this type
    # (migration 180). It governs the editor only: a relation of any type may
    # carry dates, and they count whatever this says.
    lifecycle_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
