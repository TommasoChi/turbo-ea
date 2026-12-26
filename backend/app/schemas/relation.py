from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.date_input import DateText, check_date_length
from app.schemas.integer_limits import ImportInteger, OutputImportInteger, output_range
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDBulkItem, UUIDString
from app.services.lifecycle import normalize_relation_lifecycle


def _lifecycle_or_none(value: object) -> dict[str, str] | None:
    """``None`` stays ``None`` ("not provided" — the stored lifecycle is left
    alone); anything else is validated and normalised, ``{}`` clearing it."""
    if value is None:
        return None
    # Normalization discards the time suffix, so check the raw input first.
    if isinstance(value, dict):
        for raw in value.values():
            check_date_length(raw)
    return normalize_relation_lifecycle(value)


class _RelationLifecycleInput(BaseModel):
    #: The relation's own phase dates (``plan`` / ``phaseIn`` / ``active`` /
    #: ``phaseOut`` / ``endOfLife`` → ``YYYY-MM-DD``). Omitted or ``null``
    #: leaves a stored lifecycle untouched; a dict REPLACES it, ``{}`` clears
    #: it. Empty means the relation is always in effect.
    lifecycle: dict[str, DateText | None] | None = None

    @field_validator("lifecycle", mode="before")
    @classmethod
    def _validate_lifecycle(cls, value: object) -> dict[str, str] | None:
        return _lifecycle_or_none(value)


class RelationCreate(_RelationLifecycleInput):
    type: str
    source_id: UUIDString
    target_id: UUIDString
    attributes: dict | None = None
    description: str | None = None


class RelationUpdate(_RelationLifecycleInput):
    attributes: dict | None = None
    description: str | None = None


class CardRef(BaseModel):
    id: SerializedUUID
    type: Annotated[str, documented_length(100)]
    name: Annotated[str, documented_length(500)]
    subtype: Annotated[str, documented_length(100)] | None = None

    model_config = {"from_attributes": True}


class RelationResponse(BaseModel):
    id: SerializedUUID
    type: str
    source_id: SerializedUUID
    target_id: SerializedUUID
    source: CardRef | None = None
    target: CardRef | None = None
    attributes: dict | None = None
    description: str | None = None
    lifecycle: dict = Field(default_factory=dict)
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class RelationCreateResponse(RelationResponse):
    reused: bool


# ----------------------------------------------------------------------------
# Bulk-import schemas — see `backend/app/schemas/card.py` for the equivalent
# card-side schemas. Source/target refs accept either a resolved `id` (when
# the importer has just created the card) or a `(type, parent_path, name)`
# tuple resolved server-side via `CardResolver`.
# ----------------------------------------------------------------------------


class RelationRefInput(BaseModel):
    """Either a resolved UUID or a name+path tuple. Exactly one of `id` or
    (`type` + `name`) must be supplied."""

    id: UUIDBulkItem | None = None
    type: str | None = None
    parent_path: list[str] | None = None
    name: str | None = None


class RelationBulkOperation(_RelationLifecycleInput):
    """One row of a bulk-relation request."""

    row_index: ImportInteger
    action: Literal["upsert", "delete"] = "upsert"
    type: str  # relation type key
    source: RelationRefInput
    target: RelationRefInput
    attributes: dict | None = None
    description: str | None = None


class RelationBulkRequest(BaseModel):
    operations: list[RelationBulkOperation] = Field(..., min_length=1, max_length=5000)
    # When true, run every validator and resolver, then roll back instead of
    # committing — used by the MCP server's `upsert_relations_bulk` tool to
    # surface a preview before the agent confirms the write.
    dry_run: bool = False


class RelationBulkResult(BaseModel):
    row_index: OutputImportInteger
    status: Literal["upserted", "deleted", "noop", "failed"]
    relation_id: SerializedUUID | None = None
    error: str | None = None


class RelationBulkResponse(BaseModel):
    results: list[RelationBulkResult]
    upserted: Annotated[int, output_range(0, 5000)]
    deleted: Annotated[int, output_range(0, 5000)]
    failed: Annotated[int, output_range(0, 5000)]
    dry_run: bool = False
