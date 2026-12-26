"""Bulk LDV mapping and source-relation contracts."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from app.schemas.archimate_version import ProfileVersion, VersionInput
from app.schemas.date_input import DateInput


class LdvCandidate(BaseModel):
    mapping_id: str
    element_type: str


class LdvScope(BaseModel):
    card_type_key: str
    card_subtype_key: str | None
    candidates: list[LdvCandidate]
    default_mapping_id: str | None


class LdvDefaultUpdate(VersionInput):
    model_config = ConfigDict(extra="forbid")
    card_type_key: str = Field(min_length=1, max_length=100)
    card_subtype_key: str | None = Field(max_length=100)
    mapping_id: UUID | None
    expected_mapping_id: UUID | None


class LdvResolution(BaseModel):
    candidates: list[LdvCandidate]
    element_type: str | None
    reason: Literal["unmapped", "no_eligible_shape", "ambiguous"] | None


class DependencyRelationRecord(BaseModel):
    id: str
    source: str
    target: str
    type: str
    description: str | None
    attributes: dict | None
    lifecycle: dict[str, str | None]
    crud_create: bool = Field(False, alias="crudCreate")
    crud_read: bool = Field(False, alias="crudRead")
    crud_update: bool = Field(False, alias="crudUpdate")
    crud_delete: bool = Field(False, alias="crudDelete")


class DependencyEdge(BaseModel):
    source: str
    target: str
    type: str
    label: str
    reverse_label: str | None
    description: str | None
    attributes: dict | None
    lifecycle: dict | None = None
    records: list[DependencyRelationRecord] | None = None


class DependencyGraphResponse(BaseModel):
    nodes: list[dict]
    edges: list[DependencyEdge]


class LdvStrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LdvPoint(LdvStrictModel):
    x: FiniteFloat = Field(ge=-1000000, le=1000000)
    y: FiniteFloat = Field(ge=-1000000, le=1000000)


class LdvBounds(LdvPoint):
    width: FiniteFloat = Field(gt=0, le=100000)
    height: FiniteFloat = Field(gt=0, le=100000)


class LdvTimelineSpan(LdvStrictModel):
    start: DateInput
    end: DateInput

    @model_validator(mode="after")
    def ordered(self):
        if self.end < self.start:
            raise ValueError("Timeline span must be ordered")
        return self


class LdvHostContext(LdvStrictModel):
    host: Literal["report", "card"]
    effective_date: DateInput
    preview_planned: bool
    persist_retired: bool
    timeline_span: LdvTimelineSpan | None = None

    @model_validator(mode="after")
    def card_context(self):
        if self.host == "card" and (
            self.preview_planned or self.persist_retired or self.timeline_span is not None
        ):
            raise ValueError("Card snapshots have no timeline preview")
        return self


class LdvCreationCard(LdvStrictModel):
    id: UUID
    label: str = Field(min_length=1, max_length=500)
    element_type: str | None = Field(default=None, max_length=64)
    decision: Literal["auto", "explicit", "exclude"]
    bounds: LdvBounds


class LdvCreationRelation(LdvStrictModel):
    id: UUID
    source: UUID
    target: UUID
    native_source: UUID | None = None
    native_target: UUID | None = None
    relationship_type: str | None = Field(default=None, max_length=64)
    access_type: Literal["Access", "Read", "Write", "ReadWrite"] | None = None
    decision: Literal["include", "exclude"]
    reason: (
        Literal[
            "excluded_endpoint",
            "unmapped_relationship",
            "unresolved_endpoint",
            "invalid_relationship",
        ]
        | None
    ) = None
    acknowledged: bool = False
    bendpoints: list[LdvPoint] = Field(default_factory=list, max_length=100)


class LdvDiagramCreate(VersionInput, LdvStrictModel):
    archimate_version: ProfileVersion = "3.2"
    name: str = Field(min_length=1, max_length=200)
    viewpoint_key: str = Field(min_length=1, max_length=64)
    submission_uuid: UUID
    host_context: LdvHostContext
    cards: list[LdvCreationCard] = Field(min_length=1, max_length=1000)
    relations: list[LdvCreationRelation] = Field(default_factory=list, max_length=3000)

    @model_validator(mode="after")
    def unique_ids_and_endpoints(self):
        card_ids = {c.id for c in self.cards}
        if len(card_ids) != len(self.cards) or len({r.id for r in self.relations}) != len(
            self.relations
        ):
            raise ValueError("Duplicate inventory IDs")
        if not any(c.decision != "exclude" for c in self.cards):
            raise ValueError("Include at least one card")
        for r in self.relations:
            if r.source not in card_ids or r.target not in card_ids:
                raise ValueError("Every relation endpoint must be reviewed")
        return self


class LdvCreationViewpoint(BaseModel):
    key: str
    name: str
    allowed_object_keys: list[str]


class LdvDiagramCreated(BaseModel):
    archimate_version: Literal["3.2"] = "3.2"
    id: UUID
    kind: Literal["archimate"] = "archimate"
