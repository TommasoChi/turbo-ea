"""Commands for the existing 3.2 catalogue, with deferred carrier validation."""

from json import JSONDecodeError

from fastapi import Request

from app.schemas.archimate_version import VersionInput


async def has_body_version(request: Request) -> bool:
    """Inspect optional JSON without requiring a body on reads or deletes."""
    try:
        body = await request.json()
    except (JSONDecodeError, UnicodeDecodeError):
        return False
    return isinstance(body, dict) and "archimate_version" in body


class EnterpriseObjectPatch(VersionInput):
    name: str | None = None
    description: str | None = None
    icon: str | None = None
    color: str | None = None
    layer: str | None = None
    aspect: object = None
    is_hidden: bool | None = None
    sort_order: int | None = None


class EnterpriseObjectCreate(EnterpriseObjectPatch):
    key: str
    name: str


class CardMappingCreate(VersionInput):
    card_type_key: str | None = None
    card_subtype_key: object = None


class ViewpointPatch(VersionInput):
    name: str | None = None
    icon: str | None = None
    description: str | None = None
    layer: str | None = None
    is_hidden: bool | None = None
    sort_order: int | None = None
    domains: object = None


class ViewpointCreate(ViewpointPatch):
    key: str
    name: str
    layer: str


class ViewpointObjectCreate(VersionInput):
    enterprise_object_key: str | None = None


class ViewpointExampleCreate(VersionInput):
    name: str | None = None
    xml: object = None
