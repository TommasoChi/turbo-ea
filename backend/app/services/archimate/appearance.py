"""Closed version-one per-view appearance codec for native Exchange XML."""

import json
from typing import Annotated, Literal
from xml.etree.ElementTree import Element

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from app.services.archimate.exchange_properties import (
    NS,
    VIEW_APPEARANCE_DEFINITION,
    XSI,
    property_values,
    reserved_property_errors,
)

Channel = Annotated[StrictInt, Field(ge=0, le=255)]
Rgb = Annotated[list[Channel], Field(min_length=3, max_length=3)]
Offset = Annotated[float, Field(strict=True, ge=-100000, le=100000, allow_inf_nan=False)]


class _AppearanceFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="before")
    @classmethod
    def reject_nulls(cls, value: object) -> object:
        if isinstance(value, dict) and any(item is None for item in value.values()):
            raise ValueError("Unset appearance fields must be omitted")
        return value


class NodeAppearance(_AppearanceFields):
    font: Literal["Arial", "Georgia", "Verdana", "Courier New"] | None = None
    size: Annotated[StrictInt, Field(ge=8, le=48)] | None = None
    color: Rgb | None = None
    horizontal: Literal["left", "center", "right"] | None = None
    vertical: Literal["top", "middle", "bottom"] | None = None
    local_name: StrictStr | None = Field(default=None, alias="localName")
    border: Rgb | None = None
    fill: Rgb | None = None

    @field_validator("local_name")
    @classmethod
    def xml_text(cls, value: str | None) -> str | None:
        if value is not None and any(
            not (
                char in "\t\n\r"
                or 0x20 <= ord(char) <= 0xD7FF
                or 0xE000 <= ord(char) <= 0xFFFD
                or 0x10000 <= ord(char) <= 0x10FFFF
            )
            for char in value
        ):
            raise ValueError("Local name must be valid XML text")
        return value


class ConnectionAppearance(_AppearanceFields):
    dx: Offset | None = None
    dy: Offset | None = None
    orientation: Literal["horizontal", "vertical"] | None = None


class ViewAppearance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    nodes: dict[str, NodeAppearance] = Field(default_factory=dict)
    connections: dict[str, ConnectionAppearance] = Field(default_factory=dict)


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    v: StrictInt
    views: dict[str, ViewAppearance]


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate appearance key")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("Non-finite appearance number")


def read_appearance(root: Element) -> Appearance:
    errors = reserved_property_errors(
        root, {VIEW_APPEARANCE_DEFINITION: "turboea:viewAppearance"}, [root]
    )
    if next(errors, None) is not None:
        raise ValueError("Invalid appearance property")
    values = property_values(root, VIEW_APPEARANCE_DEFINITION)
    if not values:
        return Appearance(v=1, views={})
    try:
        payload = json.loads(
            values[0], object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant
        )
        appearance = Appearance.model_validate(payload)
    except RecursionError as exc:
        raise ValueError("Appearance nesting is too deep") from exc
    if appearance.v != 1:
        raise ValueError("Unsupported appearance version")
    _check_membership(root, appearance)
    return appearance


def _check_membership(root: Element, appearance: Appearance) -> None:
    views = {
        view.get("identifier"): view for view in root.findall(f"{NS}views/{NS}diagrams/{NS}view")
    }
    for view_id, value in appearance.views.items():
        view = views.get(view_id)
        if view is None:
            raise ValueError("Appearance references an unknown view")
        nodes = {
            node.get("identifier"): node
            for node in view.iter(f"{NS}node")
            if node.get("elementRef") is not None or node.get(XSI) == "Label"
        }
        connections = {
            item.get("identifier")
            for item in view.iter(f"{NS}connection")
            if item.get("relationshipRef") is not None
        }
        for ident, style in value.nodes.items():
            node = nodes.get(ident)
            if node is None:
                raise ValueError("Appearance references an unknown occurrence")
            is_label = node.get(XSI) == "Label" and node.get("elementRef") is None
            if style.local_name is not None and (is_label or node.get("elementRef") is None):
                raise ValueError("Only element occurrences accept local names")
            if not is_label and (style.border is not None or style.fill is not None):
                raise ValueError("Only Label occurrences accept appearance fill and border")
        if not value.connections.keys() <= connections:
            raise ValueError("Appearance references an unknown connection")


def appearance_dict(appearance: Appearance) -> dict:
    """Omit empty groups and unset fields, retaining independent occurrence overrides."""
    views = {}
    for ident, view in appearance.views.items():
        groups = {}
        for key in ("nodes", "connections"):
            entries = {
                item_id: item.model_dump(exclude_none=True, by_alias=True)
                for item_id, item in getattr(view, key).items()
            }
            entries = {item_id: value for item_id, value in entries.items() if value}
            if entries:
                groups[key] = entries
        if groups:
            views[ident] = groups
    return {"v": 1, "views": views}
