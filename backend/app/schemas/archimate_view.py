"""Closed presentation-only contract for restricted native diagrams."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.services.archimate.appearance import Rgb

Pixel = Annotated[int, Field(strict=True)]


class _Projection(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NativeFullDetailAccess(_Projection):
    native_access: Literal["full"] = "full"
    native_can_write: bool
    content_digest: str


class FilteredTextStyle(_Projection):
    font: Literal["Arial", "Georgia", "Verdana", "Courier New"] | None = None
    size: Annotated[int, Field(strict=True, ge=8, le=48)] | None = None
    color: Rgb | None = None
    horizontal: Literal["left", "center", "right"] | None = None
    vertical: Literal["top", "middle", "bottom"] | None = None


class FilteredArchimateNode(_Projection):
    id: str
    parent_id: str | None = None
    element_type: str
    label: str
    x: Pixel
    y: Pixel
    width: Annotated[int, Field(strict=True, gt=0)]
    height: Annotated[int, Field(strict=True, gt=0)]
    fill: Rgb | None = None
    border: Rgb | None = None
    text: FilteredTextStyle | None = None


class FilteredBendpoint(_Projection):
    x: Pixel
    y: Pixel


class FilteredArchimateConnection(_Projection):
    id: str
    source_id: str
    target_id: str
    relationship_type: Literal[
        "Composition",
        "Aggregation",
        "Assignment",
        "Realization",
        "Serving",
        "Access",
        "Influence",
        "Triggering",
        "Flow",
        "Specialization",
        "Association",
    ]
    access_type: Literal["Access", "Read", "Write", "ReadWrite"] | None = None
    is_directed: bool | None = None
    label: str
    bendpoints: list[FilteredBendpoint] = Field(default_factory=list)
    line_color: Rgb | None = None
    label_dx: Annotated[float, Field(ge=-100000, le=100000, allow_inf_nan=False)] | None = None
    label_dy: Annotated[float, Field(ge=-100000, le=100000, allow_inf_nan=False)] | None = None
    label_orientation: Literal["horizontal", "vertical"] | None = None


class FilteredArchimateView(_Projection):
    nodes: list[FilteredArchimateNode] = Field(default_factory=list)
    connections: list[FilteredArchimateConnection] = Field(default_factory=list)
