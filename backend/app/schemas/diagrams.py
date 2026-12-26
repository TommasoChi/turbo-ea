"""Diagram creation and save contracts shared by native and DrawIO clients."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.archimate_version import ProfileVersion, VersionInput
from app.schemas.integer_limits import INT32_MAX, OutputNonNegativeInt32, output_range
from app.schemas.payload_sizes import MAX_XML_BYTES, XML_LIMITS, utf8_size
from app.schemas.string_limits import documented_length
from app.schemas.uuid_path import UUIDString

_DATA_DESCRIPTION = (
    "Canvas and view settings. Draw.io accepts optional data.notation 'standard' "
    "(default) or 'archimate' (ArchiMate 4.0). Omit notation for native diagrams."
)


_CanvasData = Annotated[
    dict,
    Field(json_schema_extra={"properties": {"xml": {"type": ["string", "null"], **XML_LIMITS}}}),
]


def drawio_xml_error(data: dict) -> str | None:
    xml = data.get("xml")
    if xml is not None and not isinstance(xml, str):
        return "Draw.io XML must be text"
    if xml and utf8_size(xml) > MAX_XML_BYTES:
        return f"Draw.io XML exceeds {MAX_XML_BYTES} bytes"
    return None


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
    data: _CanvasData | None = Field(default=None, description=_DATA_DESCRIPTION)
    card_ids: list[UUIDString] | None = Field(default=None, max_length=10_000)
    kind: Annotated[str, documented_length(20)] = "drawio"
    viewpoint_key: Annotated[str, documented_length(64)] | None = None
    dry_run: bool = False


class DiagramUpdate(VersionInput):
    name: Annotated[str, documented_length(500)] | None = None
    description: str | None = None
    data: _CanvasData | None = Field(default=None, description=_DATA_DESCRIPTION)
    card_ids: list[UUIDString] | None = Field(default=None, max_length=10_000)
    kind: Annotated[str, documented_length(20)] | None = None
    dry_run: bool = False
    expected_digest: Annotated[str, documented_length(64)] | None = None


class DiagramVersionAuthor(BaseModel):
    id: UUID
    display_name: Annotated[str, documented_length(200)] | None


class DiagramVersionSummary(BaseModel):
    id: UUID
    version_no: Annotated[int, output_range(1, INT32_MAX)]
    kind: Literal["save", "baseline", "restore"]
    restored_from: Annotated[int, output_range(1, INT32_MAX)] | None
    created_at: datetime
    saved_by: DiagramVersionAuthor | None
    saved_via: Annotated[str, documented_length(20)] | None
    page_count: OutputNonNegativeInt32
    xml_chars: OutputNonNegativeInt32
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
    version_no: Annotated[int, output_range(1, INT32_MAX)]
