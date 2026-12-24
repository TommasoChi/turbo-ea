"""Diagram creation and save contracts shared by native and DrawIO clients."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.archimate_version import ProfileVersion, VersionInput
from app.schemas.string_limits import documented_length
from app.schemas.uuid_path import UUIDString

_DATA_DESCRIPTION = (
    "Canvas and view settings. Draw.io accepts optional data.notation 'standard' "
    "(default) or 'archimate' (ArchiMate 4.0). Omit notation for native diagrams."
)


def _native_version_schema(schema: dict) -> None:
    schema.pop("default", None)


class DiagramCreate(VersionInput):
    archimate_version: ProfileVersion = Field(
        default="3.2",
        description="Native ArchiMate creation only. Omit for all other diagram kinds. "
        "Omission on native creation uses the compatible 3.2 profile.",
        json_schema_extra=_native_version_schema,
    )
    name: Annotated[str, documented_length(500)]
    description: str | None = None
    data: dict | None = Field(default=None, description=_DATA_DESCRIPTION)
    card_ids: list[UUIDString] | None = None
    kind: Annotated[str, documented_length(20)] = "drawio"
    viewpoint_key: Annotated[str, documented_length(64)] | None = None
    dry_run: bool = False


class DiagramUpdate(VersionInput):
    name: Annotated[str, documented_length(500)] | None = None
    description: str | None = None
    data: dict | None = Field(default=None, description=_DATA_DESCRIPTION)
    card_ids: list[UUIDString] | None = None
    kind: Annotated[str, documented_length(20)] | None = None
    dry_run: bool = False
    expected_digest: str | None = None


class DiagramVersionAuthor(BaseModel):
    id: UUID
    display_name: Annotated[str, documented_length(200)] | None


class DiagramVersionSummary(BaseModel):
    id: UUID
    version_no: int
    kind: Literal["save", "baseline", "restore"]
    restored_from: int | None
    created_at: datetime
    saved_by: DiagramVersionAuthor | None
    saved_via: Annotated[str, documented_length(20)] | None
    page_count: int
    xml_chars: int
    notation: Literal["standard", "archimate"] = Field(
        description="Draw.io notation for this revision. 'archimate' means ArchiMate 4.0."
    )
    is_current: bool


class DiagramVersionDetail(DiagramVersionSummary):
    data: dict = Field(description=_DATA_DESCRIPTION)


class DiagramRestoreResult(BaseModel):
    id: UUID
    name: Annotated[str, documented_length(500)]
    card_ids: list[UUID]
    created_via: Annotated[str, documented_length(20)] | None
    updated_via: Annotated[str, documented_length(20)] | None
    version_no: int
