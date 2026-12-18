from __future__ import annotations

from sqlalchemy import (
    Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class ArchimateViewpoint(Base, UUIDMixin, TimestampMixin):
    """Registry of ArchiMate viewpoints available in the catalog."""

    __tablename__ = "archimate_viewpoints"
    archimate_version: Mapped[str] = mapped_column(String(10), default="3.2")
    __table_args__ = (
        UniqueConstraint("archimate_version", "key", name="uq_archimate_viewpoints_version_key"),
    )

    key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    icon: Mapped[str] = mapped_column(String(100), default="category")
    description: Mapped[str | None] = mapped_column(Text)
    # One of taxonomy.py's LAYERS keys.
    layer: Mapped[str] = mapped_column(String(32), nullable=False)
    is_standard: Mapped[bool] = mapped_column(Boolean, default=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Which of taxonomy.TAB_LAYERS' tabs ("business"/"application"/"technology") this viewpoint is
    # tagged under -- seeded from its allowed objects' layers (viewpoint_seed.py) but editable
    # afterward independently of them (an admin's own categorization, not re-derived on read).
    domains: Mapped[list | None] = mapped_column(JSONB, default=list)


class ArchimateViewpointObject(Base, UUIDMixin, TimestampMixin):
    """Bridge table: which enterprise objects a viewpoint allows."""

    __tablename__ = "archimate_viewpoint_objects"
    archimate_version: Mapped[str] = mapped_column(String(10), default="3.2")
    __table_args__ = (
        ForeignKeyConstraint(
            ["archimate_version", "enterprise_object_key"],
            ["enterprise_objects.archimate_version", "enterprise_objects.key"],
            name="fk_vp_object_enterprise_objects",
        ),
        ForeignKeyConstraint(
            ["archimate_version", "viewpoint_key"],
            ["archimate_viewpoints.archimate_version", "archimate_viewpoints.key"],
            name="fk_vp_object_archimate_viewpoints",
        ),
        UniqueConstraint(
            "archimate_version",
            "viewpoint_key",
            "enterprise_object_key",
            name="uq_archimate_viewpoint_objects_viewpoint_eo",
        ),
    )

    viewpoint_key: Mapped[str] = mapped_column(String(64), nullable=False)
    enterprise_object_key: Mapped[str] = mapped_column(String(64), nullable=False)


class ArchimateViewpointExample(Base, UUIDMixin, TimestampMixin):
    """Example diagram (ArchiMate Exchange Format XML) seeded for a viewpoint."""

    __tablename__ = "archimate_viewpoint_examples"
    archimate_version: Mapped[str] = mapped_column(String(10), default="3.2")
    __table_args__ = (
        ForeignKeyConstraint(
            ["archimate_version", "viewpoint_key"],
            ["archimate_viewpoints.archimate_version", "archimate_viewpoints.key"],
            name="fk_vp_example_archimate_viewpoints",
        ),
    )

    viewpoint_key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    exchange_xml: Mapped[str] = mapped_column(Text, nullable=False)


class ArchimateViewpointTabCard(Base, UUIDMixin, TimestampMixin):
    """Which card type(s) a card detail tab suggests creating for a viewpoint."""

    __tablename__ = "archimate_viewpoint_tab_cards"
    archimate_version: Mapped[str] = mapped_column(String(10), default="3.2")
    __table_args__ = (
        ForeignKeyConstraint(
            ["archimate_version", "viewpoint_key"],
            ["archimate_viewpoints.archimate_version", "archimate_viewpoints.key"],
            name="fk_vp_tab_archimate_viewpoints",
        ),
        UniqueConstraint(
            "archimate_version",
            "viewpoint_key",
            "tab_key",
            "card_type_key",
            name="uq_archimate_viewpoint_tab_cards_viewpoint_tab_type",
        ),
    )

    viewpoint_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # One of "business" / "application" / "technology".
    tab_key: Mapped[str] = mapped_column(String(32), nullable=False)
    card_type_key: Mapped[str] = mapped_column(
        String(100), ForeignKey("card_types.key"), nullable=False
    )
