from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, Field

from app.schemas.uuid_path import UUIDString

# ProcessElement and ProcessMessageFlow both store bpmn_element_id in VARCHAR(200).
BPMN_ELEMENT_ID_MAX_CHARS = 200
BpmnElementIdPath = Annotated[str, Path(json_schema_extra={"maxLength": BPMN_ELEMENT_ID_MAX_CHARS})]


class DiagramSave(BaseModel):
    bpmn_xml: str
    svg_thumbnail: str | None = None
    # When true, parse + validate the BPMN and report the would-be element
    # count, then roll back. Used by the MCP `import_bpmn` tool's dry-run.
    dry_run: bool = False


class ElementUpdate(BaseModel):
    """Update EA cross-references on an extracted BPMN element."""

    application_id: UUIDString | None = None
    data_object_id: UUIDString | None = None
    it_component_id: UUIDString | None = None
    # The BusinessProcess the step links to. Refused on a data artefact, and
    # never the process itself.
    business_process_id: UUIDString | None = None
    # Full replacement set for the step's M:N Organization links.
    organization_ids: list[UUIDString] | None = None
    custom_fields: dict | None = None


class MessageFlowUpdate(BaseModel):
    """Set (or clear, with ``null``) the Interface card a message flow realises."""

    interface_id: UUIDString | None = None


class ProcessAssessmentCreate(BaseModel):
    assessment_date: date
    overall_score: int  # 1-5
    efficiency: int
    effectiveness: int
    compliance: int
    automation: int
    notes: str | None = None
    action_items: list[dict] | None = None


class ProcessAssessmentUpdate(BaseModel):
    overall_score: int | None = None
    efficiency: int | None = None
    effectiveness: int | None = None
    compliance: int | None = None
    automation: int | None = None
    notes: str | None = None
    action_items: list[dict] | None = None


# ── Process flow version (draft/published/archived workflow) ──────


class ProcessFlowVersionCreate(BaseModel):
    """Create a new draft process flow."""

    bpmn_xml: str
    svg_thumbnail: str | None = None
    based_on_id: UUIDString | None = None  # UUID of version to clone from


class ProcessFlowVersionUpdate(BaseModel):
    """Update an existing draft process flow."""

    bpmn_xml: str | None = None
    svg_thumbnail: str | None = None


class ProcessFlowVersionWithdraw(BaseModel):
    """Withdraw (unpublish) a published process flow.

    The reason is mandatory and is stored verbatim on the version: a withdrawal
    without a recorded justification is not auditable. ``min_length`` only stops
    an empty submission — the endpoint additionally rejects whitespace-only
    input, mirroring the risk-acceptance rationale check in ``risks.py``.
    """

    reason: str = Field(min_length=10, max_length=2000)
