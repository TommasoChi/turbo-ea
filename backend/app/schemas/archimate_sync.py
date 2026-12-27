"""Explicit selection and review contracts for native diagram synchronization."""

import json
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.card import _validate_jsonb_dict
from app.schemas.integer_limits import OutputCount
from app.schemas.payload_sizes import XmlInput

SyncAction = Literal[
    "refresh_name",
    "remap_element",
    "remap_relationship",
    "link_existing",
    "create_relation",
    "detach_reference",
    "keep_diagram_only",
]


class SyncChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: str = Field(min_length=1, max_length=500)
    action: SyncAction
    element_type: str | None = Field(default=None, max_length=64)
    relation_type_key: str | None = None
    attributes: dict | None = None

    @field_validator("attributes")
    @classmethod
    def bounded_attributes(cls, value: dict | None) -> dict | None:
        value = _validate_jsonb_dict(value, "attributes")
        if value is not None:
            json.dumps(value, allow_nan=False)
        return value

    @model_validator(mode="after")
    def action_fields(self) -> Self:
        if self.element_type is not None and self.action != "remap_element":
            raise ValueError("Only remap_element accepts element_type")
        if self.relation_type_key is not None and self.action not in (
            "create_relation",
            "link_existing",
        ):
            raise ValueError("Only relationship creation or linkage accepts relation_type_key")
        if self.attributes is not None and self.action != "create_relation":
            raise ValueError("Existing relationship attributes are read-only")
        return self


class ArchimateSyncPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_digest: str = Field(min_length=64, max_length=64, pattern="^[0-9a-f]{64}$")
    snapshot_xml: XmlInput
    choices: list[SyncChoice] = Field(default_factory=list, max_length=10000)


class SyncRelationshipMeaning(BaseModel):
    relationship_type: str
    source: str
    target: str
    access_type: str | None = None
    is_directed: bool = False


class SyncRelationCandidate(BaseModel):
    relation_type_key: str
    label: str
    source_id: UUID
    target_id: UUID
    source_name: str
    target_name: str
    attributes_schema: list[dict]
    relation_id: UUID | None = None
    attributes: dict = Field(default_factory=dict)
    meaning: SyncRelationshipMeaning


class SyncOperation(BaseModel):
    operation_id: str
    subject_id: str
    action: SyncAction
    before: dict = Field(default_factory=dict)
    proposed: dict = Field(default_factory=dict)
    selected: bool = False
    blocked_reason: str | None = None
    eligible_element_types: list[str] = Field(default_factory=list)
    requires_choice: bool = False
    relation_candidates: list[SyncRelationCandidate] = Field(default_factory=list)


class SyncIssue(BaseModel):
    code: str
    subject_ids: list[str] = Field(default_factory=list)


class SyncSummary(BaseModel):
    selected: OutputCount = 0
    blocked: OutputCount = 0
    creations: OutputCount = 0
    links: OutputCount = 0
    diagram_changes: OutputCount = 0


class ArchimateSyncPreviewResponse(BaseModel):
    diagram_id: UUID
    expected_digest: str
    review_fingerprint: str
    operations: list[SyncOperation]
    issues: list[SyncIssue]
    summary: SyncSummary


class ArchimateSyncApplyRequest(ArchimateSyncPreviewRequest):
    review_fingerprint: str = Field(min_length=64, max_length=64, pattern="^[0-9a-f]{64}$")
    selected_operation_ids: list[Annotated[str, Field(max_length=64)]] = Field(
        min_length=1, max_length=10000
    )
    submission_uuid: UUID

    @model_validator(mode="after")
    def selected_once(self) -> Self:
        if not self.choices or len(set(self.selected_operation_ids)) != len(
            self.selected_operation_ids
        ):
            raise ValueError("sync_invalid_operation")
        return self


class SyncOperationResult(SyncOperation):
    relation_id: UUID | None = None
    created: bool = False
    reused: bool = False


class ArchimateSyncApplyResponse(BaseModel):
    diagram_id: UUID
    submission_uuid: UUID
    replayed: bool
    data: dict
    content_digest: str
    operations: list[SyncOperationResult]
    summary: SyncSummary
