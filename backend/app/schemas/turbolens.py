"""Pydantic schemas for TurboLens native integration."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, field_validator

from app.schemas.date_input import DateText
from app.schemas.integer_limits import (
    INT32_MAX,
    INT32_MIN,
    OutputCount,
    OutputNonNegativeInt32,
    output_range,
)
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDString

# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class TurboLensAnalyseRequest(BaseModel):
    """Empty body — triggers vendor or duplicate analysis."""

    pass


# Use the LDV graph creation limits for architecture selections and commits.
_MAX_ARCHITECT_CARDS = 1000
_MAX_ARCHITECT_RELATIONS = 3000


class TurboLensArchitectRequest(BaseModel):
    model_config = {"populate_by_name": True}

    # The route selects the phase. Older clients also send a numeric hint.
    phase: int | None = Field(default=None, ge=INT32_MIN, le=INT32_MAX)
    requirement: str | None = None
    phase1_qa: dict | Annotated[list, Field(max_length=100)] | None = Field(
        default=None, alias="phase1QA"
    )
    all_qa: dict | Annotated[list, Field(max_length=200)] | None = Field(
        default=None, alias="allQA"
    )
    selected_option: dict | None = Field(None, alias="selectedOption")
    selected_recommendations: list[dict] | None = Field(
        default=None, alias="selectedRecommendations", max_length=_MAX_ARCHITECT_CARDS
    )
    selected_products: list[dict] | None = Field(
        default=None, alias="selectedProducts", max_length=_MAX_ARCHITECT_CARDS
    )
    objective_ids: list[UUIDString] | None = Field(
        default=None, alias="objectiveIds", max_length=_MAX_ARCHITECT_CARDS
    )
    selected_capabilities: list[dict] | None = Field(
        default=None, alias="selectedCapabilities", max_length=_MAX_ARCHITECT_CARDS
    )


class TurboLensDuplicateStatusUpdate(BaseModel):
    status: Annotated[str, documented_length(50)]  # pending | confirmed | investigating | dismissed


class TurboLensModernizeRequest(BaseModel):
    target_type: Annotated[str, documented_length(100)] = "Application"
    modernization_type: str = "general"


class TurboLensAssessmentCreate(BaseModel):
    """Save an architecture assessment session."""

    model_config = {"populate_by_name": True}

    title: Annotated[str, documented_length(500)]
    requirement: str
    session_data: dict = Field(..., alias="sessionData")


class TurboLensAssessmentUpdate(BaseModel):
    """Update an existing architecture assessment session."""

    model_config = {"populate_by_name": True}

    title: Annotated[str, documented_length(500)] | None = None
    requirement: str | None = None
    session_data: dict | None = Field(default=None, alias="sessionData")


class TurboLensCommitRequest(BaseModel):
    """Commit an assessment: create initiative, cards, relations, ADR."""

    model_config = {"populate_by_name": True}

    assessment_id: UUIDString = Field(..., alias="assessmentId")
    initiative_name: str = Field(..., alias="initiativeName", max_length=500)
    start_date: DateText = Field(..., alias="startDate")
    end_date: DateText = Field(..., alias="endDate")
    # Newly proposed cards use provisional keys such as new_app_1.
    selected_card_ids: list[Annotated[str, Field(max_length=500)]] = Field(
        ..., alias="selectedCardIds", max_length=_MAX_ARCHITECT_CARDS
    )
    selected_relation_indices: list[Annotated[int, Field(ge=0, le=INT32_MAX)]] = Field(
        ..., alias="selectedRelationIndices", max_length=_MAX_ARCHITECT_RELATIONS
    )
    objective_ids: list[UUIDString] = Field(
        default_factory=list, alias="objectiveIds", max_length=_MAX_ARCHITECT_CARDS
    )
    renamed_cards: dict[str, Annotated[str, Field(max_length=500)]] = Field(
        default_factory=dict,
        alias="renamedCards",
        description="Map of card ID → new name for cards renamed by the user",
    )


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------


class TurboLensStatusOut(BaseModel):
    ai_configured: bool
    ready: bool
    enabled: bool = True


class TurboLensOverviewOut(BaseModel):
    total_cards: OutputCount = 0
    cards_by_type: dict[str, OutputCount] = {}
    quality_avg: float = 0
    quality_bronze: OutputCount = 0
    quality_silver: OutputCount = 0
    quality_gold: OutputCount = 0
    total_cost: float = 0
    vendor_count: OutputCount = 0
    duplicate_clusters: OutputCount = 0
    modernization_count: OutputCount = 0
    top_issues: list[dict] = []


class VendorAnalysisOut(BaseModel):
    id: SerializedUUID
    vendor_name: Annotated[str, documented_length(500)]
    category: Annotated[str, documented_length(200)]
    sub_category: Annotated[str, documented_length(200)] = ""
    reasoning: str = ""
    app_count: OutputNonNegativeInt32 = 0
    total_cost: float = 0
    app_list: list[str] | None = None
    analysed_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: str | uuid.UUID) -> str:
        return str(v)


class VendorHierarchyOut(BaseModel):
    id: SerializedUUID
    canonical_name: Annotated[str, documented_length(500)]
    vendor_type: Annotated[str, documented_length(50)] = "vendor"
    parent_id: SerializedUUID | None = None
    aliases: list[str] | None = None
    category: Annotated[str, documented_length(200)] | None = None
    sub_category: Annotated[str, documented_length(200)] | None = None
    app_count: OutputNonNegativeInt32 = 0
    itc_count: OutputNonNegativeInt32 = 0
    total_cost: float = 0
    confidence: float | None = None
    analysed_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", "parent_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v: str | uuid.UUID | None) -> str | None:
        return str(v) if v is not None else None


class DuplicateClusterOut(BaseModel):
    id: SerializedUUID
    cluster_name: Annotated[str, documented_length(500)]
    card_type: Annotated[str, documented_length(100)]
    functional_domain: Annotated[str, documented_length(500)] | None = None
    card_ids: list[str] | None = None
    card_names: list[str] | None = None
    evidence: str = ""
    recommendation: str = ""
    status: Annotated[str, documented_length(50)] = "pending"
    analysed_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: str | uuid.UUID) -> str:
        return str(v)


class ModernizationOut(BaseModel):
    id: SerializedUUID
    target_type: Annotated[str, documented_length(100)]
    cluster_id: SerializedUUID | None = None
    card_id: SerializedUUID | None = None
    card_name: Annotated[str, documented_length(500)] | None = None
    current_tech: str = ""
    modernization_type: Annotated[str, documented_length(200)] = ""
    recommendation: str = ""
    effort: Annotated[str, documented_length(50)] = "medium"
    priority: Annotated[str, documented_length(50)] = "medium"
    status: Annotated[str, documented_length(50)] = "pending"
    analysed_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", "cluster_id", "card_id", mode="before")
    @classmethod
    def coerce_uuid(cls, v: str | uuid.UUID | None) -> str | None:
        return str(v) if v is not None else None


class TurboLensAnalysisRunOut(BaseModel):
    id: SerializedUUID
    analysis_type: Annotated[str, documented_length(50)]
    status: Annotated[str, documented_length(20)]
    started_at: datetime | None = None
    completed_at: datetime | None = None
    results: dict | None = None
    error_message: str | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", mode="before")
    @classmethod
    def coerce_id(cls, v: str | uuid.UUID) -> str:
        return str(v)


class TurboLensAssessmentOut(BaseModel):
    id: str
    title: str
    requirement: str
    status: str = "saved"
    session_data: dict | None = None
    initiative_id: str | None = None
    initiative_name: str | None = None
    created_by: str | None = None
    created_by_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("id", "initiative_id", "created_by", mode="before")
    @classmethod
    def coerce_uuid(cls, v: str | uuid.UUID | None) -> str | None:
        return str(v) if v is not None else None


# ---------------------------------------------------------------------------
# Security & Compliance
# ---------------------------------------------------------------------------


class SecurityScanRequest(BaseModel):
    """Options for an on-demand compliance scan."""

    regulations: list[Annotated[str, Field(max_length=100)]] | None = Field(
        default=None, max_length=500
    )


class ComplianceFindingOut(BaseModel):
    id: SerializedUUID
    run_id: SerializedUUID
    regulation: Annotated[str, documented_length(32)]
    regulation_article: Annotated[str, documented_length(128)] | None = None
    card_id: SerializedUUID | None = None
    card_name: Annotated[str, documented_length(500)] | None = None
    card_type: Annotated[str, documented_length(100)] | None = None
    card_has_ai_features: bool | None = None
    scope_type: Annotated[str, documented_length(16)] = "landscape"
    category: Annotated[str, documented_length(64)] = ""
    requirement: str = ""
    status: Annotated[str, documented_length(24)] = "review_needed"
    severity: Annotated[str, documented_length(16)] = "info"
    gap_description: str = ""
    evidence: str | None = None
    remediation: str | None = None
    ai_detected: bool = False
    risk_id: SerializedUUID | None = None
    risk_reference: Annotated[str, documented_length(16)] | None = None
    decision: Annotated[str, documented_length(24)] = "new"
    reviewed_by: SerializedUUID | None = None
    reviewer_name: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    auto_resolved: bool = False
    last_seen_run_id: SerializedUUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator(
        "id",
        "run_id",
        "card_id",
        "risk_id",
        "reviewed_by",
        "last_seen_run_id",
        mode="before",
    )
    @classmethod
    def coerce_uuid(cls, v: str | uuid.UUID | None) -> str | None:
        return str(v) if v is not None else None


class ComplianceFindingCreate(BaseModel):
    """Body for ``POST /security/compliance-findings`` — manual finding entry.

    Used by auditors / GRC analysts who want to record a finding the
    scanner didn't pick up. The endpoint creates a synthetic "manual"
    :class:`TurboLensAnalysisRun` to satisfy the FK and persists a row
    with ``decision='new'`` so the lifecycle starts at the same place
    as scanner-emitted findings.
    """

    regulation: Annotated[str, documented_length(32)]
    regulation_article: Annotated[str, documented_length(128)] | None = None
    card_id: UUIDString | None = None
    category: Annotated[str, documented_length(64)] = ""
    requirement: str
    status: Annotated[str, documented_length(24)]
    severity: Annotated[str, documented_length(16)]
    gap_description: str = ""
    evidence: str | None = None
    remediation: str | None = None


class ComplianceFindingDecisionUpdate(BaseModel):
    """Body for ``PATCH /security/compliance-findings/{id}``.

    Users transition the decision through the compliance lifecycle
    states ``new``, ``in_review``, ``mitigated``, ``verified``,
    ``accepted`` and ``not_applicable``. Allowed transitions are
    enforced server-side by ``compliance_lifecycle_allowed``.
    ``risk_tracked`` is set automatically when a finding is promoted to
    a Risk (``POST /risks/promote/compliance/{id}``); ``auto_resolved``
    is set by the scanner when a re-scan no longer reports the finding.
    Neither is user-settable.
    """

    decision: Annotated[str, documented_length(24)]
    review_note: str | None = None


class ComplianceFindingDetailUpdate(BaseModel):
    """Body for ``PATCH /compliance-findings/{id}/details``.

    Edits the human-authored content of a finding — compliance
    ``status``, ``severity``, ``requirement``, gap/evidence/remediation,
    category, article, regulation, and linked card — **without** touching
    the lifecycle ``decision`` (that has its own endpoint). All fields are
    optional so callers can send a partial update.
    """

    regulation: Annotated[str, documented_length(32)] | None = None
    regulation_article: Annotated[str, documented_length(128)] | None = None
    card_id: UUIDString | None = None
    category: Annotated[str, documented_length(64)] | None = None
    requirement: str | None = None
    status: Annotated[str, documented_length(24)] | None = None
    severity: Annotated[str, documented_length(16)] | None = None
    gap_description: str | None = None
    evidence: str | None = None
    remediation: str | None = None


class ComplianceFindingBulkDelete(BaseModel):
    """Body for ``DELETE /security/compliance-findings/bulk``.

    Accepts a list of finding ids; rows the caller can't see (or that
    don't exist) are reported in the response's ``skipped`` list.
    """

    ids: list[UUIDString] = Field(max_length=10_000)


class ComplianceFindingBulkDecisionUpdate(BaseModel):
    """Body for ``PATCH /security/compliance-findings/bulk``.

    Bulk transition of multiple findings to a single new ``decision``.
    Per-row lifecycle validation still runs; rows where the transition
    isn't allowed (or that are tracked by an active Risk) are reported
    in the response's ``skipped`` list with a reason — the rest succeed.
    """

    ids: list[UUIDString] = Field(max_length=10_000)
    decision: Annotated[str, documented_length(24)]
    review_note: str | None = None


class ComplianceFindingBulkResult(BaseModel):
    """Outcome of a bulk delete or bulk decision update.

    ``updated`` is the count of rows the call actually changed.
    ``skipped`` lists rows that were left untouched, each with a
    ``reason`` ("not_found", "illegal_transition", "risk_tracked", …).
    """

    updated: Annotated[int, output_range(0, 10_000)]
    skipped: list[dict[str, str]] = []


class ComplianceFindingAiVerdict(BaseModel):
    """Body for ``POST /security/compliance-findings/{id}/ai-verdict``.

    Captures the user's verdict on the scanner's AI-detection claim and
    persists it on the impacted card's ``hasAiFeatures`` attribute.
    """

    verdict: str  # "confirmed" | "rejected"


class SecurityScanRunOut(BaseModel):
    """Summary of the latest compliance scan run."""

    run_id: str | None = None
    status: Annotated[str, documented_length(20)] | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error: str | None = None
    progress: dict[str, object] | None = None
    summary: dict[str, object] | None = None


ComplianceScore = Annotated[int, output_range(0, 100)]


class SecurityOverviewOut(BaseModel):
    compliance_run: SecurityScanRunOut = Field(default_factory=SecurityScanRunOut)
    compliance_scores: dict[str, ComplianceScore] = Field(default_factory=dict)
    compliance_by_status: dict[str, dict[str, OutputCount]] = Field(default_factory=dict)


class ComplianceBundleOut(BaseModel):
    regulation: str
    label: str | None = None
    is_enabled: bool = True
    is_known: bool = True
    score: ComplianceScore = 0
    findings: list[ComplianceFindingOut] = Field(default_factory=list)
