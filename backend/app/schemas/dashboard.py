"""Request bodies of ``/dashboards``, the bubble chart's points and the
Data quality leaderboard's parameters and response.

The validators only call the plain rule functions in
``services/dashboard_service.py`` (decorated validators are invisible to
mutmut, the rules are not).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.integer_limits import OutputCount, output_range
from app.schemas.string_limits import SerializedUUID, documented_length
from app.services.dashboard_service import (
    MAX_WIDGETS,
    duplicate_widget_id,
    layout_problem,
    widget_config_problem,
)

_ICON_PATTERN = r"^[a-z0-9_]+$"
_ROLE_KEY = Field(min_length=1, max_length=50)


class WidgetLayout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: int = Field(ge=0, le=11)
    y: int = Field(ge=0, le=10_000)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=100)
    minW: int | None = Field(None, ge=1, le=12)  # noqa: N815 — react-grid-layout's name
    minH: int | None = Field(None, ge=1, le=100)  # noqa: N815 — react-grid-layout's name

    @model_validator(mode="after")
    def _fits_the_grid(self) -> WidgetLayout:
        problem = layout_problem(self.x, self.w)
        if problem:
            raise ValueError(problem)
        return self


class DashboardWidgetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    type: str = Field(min_length=1, max_length=40)
    title: str | None = Field(None, max_length=120)
    config: dict[str, Any] = Field(
        default_factory=dict,
        description="PATCH keeps an omitted map branch. Set beneath to null to clear it.",
    )
    layout: WidgetLayout
    # Projection only. A layout save may echo it, but the server rechecks access.
    map_unavailable: bool | None = Field(None, exclude=True)

    @model_validator(mode="after")
    def _config_fits_the_type(self) -> DashboardWidgetIn:
        problem = widget_config_problem(self.type, self.config)
        if problem:
            raise ValueError(problem)
        return self


def _check_widgets(widgets: list[DashboardWidgetIn] | None) -> list[DashboardWidgetIn] | None:
    if widgets is not None:
        dup = duplicate_widget_id(w.id for w in widgets)
        if dup is not None:
            raise ValueError(f"duplicate widget id {dup!r}")
    return widgets


class DashboardCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    icon: str | None = Field(None, max_length=80, pattern=_ICON_PATTERN)
    allowed_roles: list[Annotated[str, documented_length(50)]] = Field(
        default_factory=list, max_length=50
    )
    widgets: list[DashboardWidgetIn] = Field(default_factory=list, max_length=MAX_WIDGETS)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()

    @field_validator("allowed_roles")
    @classmethod
    def _role_keys(cls, value: list[str]) -> list[str]:
        if any(not k or len(k) > 50 for k in value):
            raise ValueError("invalid role key")
        return value

    _widgets = field_validator("widgets")(_check_widgets)


class DashboardUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    icon: str | None = Field(None, max_length=80, pattern=_ICON_PATTERN)
    is_hidden: bool | None = None
    sort_order: int | None = Field(None, ge=0, le=10_000)
    allowed_roles: list[Annotated[str, documented_length(50)]] | None = Field(None, max_length=50)
    widgets: list[DashboardWidgetIn] | None = Field(None, max_length=MAX_WIDGETS)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("name must not be blank")
        return value.strip() if value is not None else None

    @field_validator("allowed_roles")
    @classmethod
    def _role_keys(cls, value: list[str] | None) -> list[str] | None:
        if value is not None and any(not k or len(k) > 50 for k in value):
            raise ValueError("invalid role key")
        return value

    _widgets = field_validator("widgets")(_check_widgets)


class DashboardDuplicate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, max_length=200)


# ── Data quality leaderboard (``GET /dashboards/leaderboard``) ──────────────


class LeaderboardParams(BaseModel):
    """What the board ranks. The endpoint's query parameters bound each value
    (``LEADERBOARD_*`` in ``dashboard_defaults``); this is their typed bundle,
    echoed back in the response."""

    model_config = ConfigDict(frozen=True)

    rank_by: Literal["average_quality", "card_count"] = "average_quality"
    min_cards: Annotated[int, output_range(1, 100)] = 3
    card_types: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    counting_roles_only: bool = True
    top: Annotated[int, output_range(1, 50)] = 10


class LeaderboardUser(BaseModel):
    """A person on the board — the least-privilege user payload, never more."""

    id: SerializedUUID
    display_name: Annotated[str, documented_length(200)]


class LeaderboardRow(BaseModel):
    rank: Annotated[int, output_range(1, 50)]
    user: LeaderboardUser
    cards: Annotated[int, output_range(1, 2**63 - 1)]
    average_quality: float


class LeaderboardResponse(LeaderboardParams):
    """The ``top`` ranked people; ``total_people`` is how many reach
    ``min_cards`` before ``top`` cuts the list."""

    rows: list[LeaderboardRow]
    total_people: OutputCount


class DashboardPoint(BaseModel):
    card: SerializedUUID
    x: int | float
    y: int | float
    size: int | float | None
    color: str | None


class FoldedPoints(BaseModel):
    top: Annotated[int, output_range(1, 500)]
    cards: Annotated[int, output_range(1, 2**63 - 1)]


class DashboardPointsResponse(BaseModel):
    dimension_2: str | None
    points: list[DashboardPoint]
    labels: dict[str, Annotated[str, documented_length(500)]]
    total: OutputCount
    folded: FoldedPoints | None = None
    fiscal_year: Annotated[int, output_range(1, 10_000)] | None = None
    fiscal_year_start: Annotated[int, output_range(1, 12)] | None = None


class DashboardCalendarRow(BaseModel):
    key: Annotated[str, documented_length(10)]
    value: OutputCount


class DashboardCalendarResponse(BaseModel):
    dimension: Literal["date"]
    dimension_2: None = None
    rows: list[DashboardCalendarRow]
    total: OutputCount
    days: Annotated[int, output_range(7, 366)]


class PlaceCard(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]


class DashboardBranch(PlaceCard):
    type: Annotated[str, documented_length(100)]
    path: str


class DashboardPlace(BaseModel):
    key: str
    name: str
    country: str
    lat: float
    lng: float
    precision: Literal["city", "country"]
    value: int | float
    count: OutputCount
    cards: list[PlaceCard]


class UnplacedCards(BaseModel):
    count: OutputCount
    samples: list[str]


class DashboardPlacesResponse(BaseModel):
    places: list[DashboardPlace]
    unplaced: UnplacedCards
    no_location: OutputCount
    total: OutputCount
    fiscal_year: Annotated[int, output_range(1, 10_000)] | None = None
    fiscal_year_start: Annotated[int, output_range(1, 12)] | None = None
