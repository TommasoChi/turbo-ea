"""Diagram creation and save contracts shared by native and DrawIO clients."""

from pydantic import Field

from app.schemas.archimate_version import VersionInput


def _native_version_schema(schema: dict) -> None:
    schema.pop("default", None)


class DiagramCreate(VersionInput):
    archimate_version: str = Field(
        default="3.2",
        description="Native ArchiMate creation only. Omit for all other diagram kinds. "
        "Omission on native creation uses the compatible 3.2 profile.",
        json_schema_extra=_native_version_schema,
    )
    name: str
    description: str | None = None
    data: dict | None = None
    card_ids: list[str] | None = None
    kind: str = "drawio"
    viewpoint_key: str | None = None
    dry_run: bool = False


class DiagramUpdate(VersionInput):
    name: str | None = None
    description: str | None = None
    data: dict | None = None
    card_ids: list[str] | None = None
    kind: str | None = None
    dry_run: bool = False
    expected_digest: str | None = None
