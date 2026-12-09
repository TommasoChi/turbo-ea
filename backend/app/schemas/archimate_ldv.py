"""Bulk LDV mapping and source-relation contracts."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LdvCandidate(BaseModel):
    mapping_id: str
    element_type: str


class LdvScope(BaseModel):
    card_type_key: str
    card_subtype_key: str | None
    candidates: list[LdvCandidate]
    default_mapping_id: str | None


class LdvDefaultUpdate(BaseModel):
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
