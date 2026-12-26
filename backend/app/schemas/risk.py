"""Pydantic schemas for the Risk register API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.date_input import DateInput
from app.schemas.integer_limits import ImportInteger, OutputCount, OutputImportInteger, output_range
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDBulkItem, UUIDString
from app.services.card_scope import MAX_PAGE
from app.services.risk_service import (
    IMPACT_VALUES,
    LEVEL_VALUES,
    PROBABILITY_VALUES,
    STATUS_VALUES,
)

ProbabilityLiteral = Literal["very_high", "high", "medium", "low"]
ImpactLiteral = Literal["critical", "high", "medium", "low"]
LevelLiteral = Literal["critical", "high", "medium", "low"]
StatusLiteral = Literal[
    "identified",
    "analysed",
    "mitigation_planned",
    "in_progress",
    "mitigated",
    "monitoring",
    "accepted",
    "closed",
]
CategoryLiteral = Literal[
    "security",
    "compliance",
    "operational",
    "technology",
    "financial",
    "reputational",
    "strategic",
]
SourceLiteral = Literal["manual", "compliance", "extension", "automation"]
RoleLiteral = Literal["affected", "contributing", "owner_of_control"]


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


class RiskCreate(BaseModel):
    """Manual risk creation payload."""

    title: str = Field(..., min_length=1, max_length=500)
    description: str = ""
    category: CategoryLiteral = "operational"
    initial_probability: ProbabilityLiteral = "medium"
    initial_impact: ImpactLiteral = "medium"
    owner_id: UUIDString | None = None
    target_resolution_date: DateInput | None = None
    card_ids: list[UUIDBulkItem] = Field(default_factory=list, max_length=500)


class RiskUpdate(BaseModel):
    """Partial risk update. Derived ``initial_level`` / ``residual_level``
    are re-computed server-side and ignored here.
    """

    title: str | None = Field(default=None, max_length=500)
    description: str | None = None
    category: CategoryLiteral | None = None

    initial_probability: ProbabilityLiteral | None = None
    initial_impact: ImpactLiteral | None = None

    residual_probability: ProbabilityLiteral | None = None
    residual_impact: ImpactLiteral | None = None

    owner_id: UUIDString | None = None
    target_resolution_date: DateInput | None = None
    status: StatusLiteral | None = None
    acceptance_rationale: str | None = None


class RiskPromoteRequest(BaseModel):
    """Overrides for the promote-from-finding endpoints. All optional."""

    title: str | None = Field(default=None, max_length=500)
    description: str | None = None
    category: CategoryLiteral | None = None
    initial_probability: ProbabilityLiteral | None = None
    initial_impact: ImpactLiteral | None = None
    owner_id: UUIDString | None = None
    target_resolution_date: DateInput | None = None


class RiskCardLinkRequest(BaseModel):
    card_ids: list[UUIDBulkItem] = Field(max_length=500)
    role: RoleLiteral = "affected"


# ---------------------------------------------------------------------------
# Bulk import (spreadsheet)
# ---------------------------------------------------------------------------


class RiskImportItem(BaseModel):
    """One spreadsheet row for the risk importer.

    Enum-ish fields are typed as ``str`` (not ``Literal``) on purpose: a bad
    value should produce a clean per-row error in the response rather than a
    422 that fails the entire batch. The handler validates them against the
    ``*_VALUES`` tuples in ``risk_service``.
    """

    row_index: ImportInteger
    title: str = Field(..., min_length=1, max_length=500)
    description: str = ""
    category: str = "operational"
    initial_probability: str = "medium"
    initial_impact: str = "medium"
    residual_probability: str | None = None
    residual_impact: str | None = None
    status: str = "identified"
    owner_email: str | None = None
    owner_name: str | None = None
    target_resolution_date: DateInput | None = None
    card_names: list[str] = Field(default_factory=list)
    # When set and it matches an existing risk's reference, the row is
    # skipped (the importer never updates existing risks). Blank → a new
    # reference is generated.
    reference: str | None = None


class RiskImportRequest(BaseModel):
    items: list[RiskImportItem] = Field(..., min_length=1, max_length=2000)
    dry_run: bool = False


class RiskImportResult(BaseModel):
    row_index: OutputImportInteger
    status: Literal["created", "skipped", "failed"]
    id: SerializedUUID | None = None
    reference: str | None = None
    error: str | None = None
    warnings: list[str] = Field(default_factory=list)


class RiskImportResponse(BaseModel):
    results: list[RiskImportResult]
    created: Annotated[int, output_range(0, 2000)]
    skipped: Annotated[int, output_range(0, 2000)] = 0
    failed: Annotated[int, output_range(0, 2000)]
    dry_run: bool = False


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------


class RiskCardLinkOut(BaseModel):
    card_id: SerializedUUID
    card_name: Annotated[str, documented_length(500)]
    card_type: Annotated[str, documented_length(100)]
    role: RoleLiteral


class RiskOut(BaseModel):
    id: SerializedUUID
    reference: Annotated[str, documented_length(16)]
    title: Annotated[str, documented_length(500)]
    description: str
    category: CategoryLiteral
    source_type: SourceLiteral
    source_ref: Annotated[str, documented_length(64)] | None

    initial_probability: ProbabilityLiteral
    initial_impact: ImpactLiteral
    initial_level: LevelLiteral

    residual_probability: ProbabilityLiteral | None = None
    residual_impact: ImpactLiteral | None = None
    residual_level: LevelLiteral | None = None

    owner_id: SerializedUUID | None = None
    owner_name: str | None = None
    target_resolution_date: date | None = None

    status: StatusLiteral
    acceptance_rationale: str | None = None
    accepted_by: SerializedUUID | None = None
    accepted_at: datetime | None = None

    created_by: SerializedUUID | None = None
    # The channel behind the create / the last change (``web``, ``mcp``,
    # ``api``, ``ext``, ``system``); None for risks made before migration 170.
    created_via: Annotated[str, documented_length(20)] | None = None
    updated_via: Annotated[str, documented_length(20)] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    cards: list[RiskCardLinkOut] = Field(default_factory=list)


class RiskListPage(BaseModel):
    items: list[RiskOut]
    total: OutputCount
    page: Annotated[int, output_range(1, MAX_PAGE)]
    page_size: Annotated[int, output_range(1, 1000)]


class RiskMetricsOut(BaseModel):
    total: OutputCount = 0
    by_status: dict[str, OutputCount] = Field(default_factory=dict)
    by_level: dict[str, OutputCount] = Field(default_factory=dict)
    by_category: dict[str, OutputCount] = Field(default_factory=dict)
    overdue: OutputCount = 0
    created_this_month: OutputCount = 0
    initial_matrix: list[list[OutputCount]] = Field(default_factory=list)
    residual_matrix: list[list[OutputCount]] = Field(default_factory=list)


# Public vocabularies so the frontend can keep label keys aligned.
RiskVocabularies = {
    "probability": list(PROBABILITY_VALUES),
    "impact": list(IMPACT_VALUES),
    "level": list(LEVEL_VALUES),
    "status": list(STATUS_VALUES),
}
