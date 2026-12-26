from __future__ import annotations

from typing import Annotated

from fastapi import HTTPException, Path
from pydantic import BaseModel, Field

from app.schemas.date_input import DateInput
from app.schemas.integer_limits import INT32_MAX, INT32_MIN
from app.schemas.payload_sizes import MAX_XML_BYTES, XML_LIMITS, XmlInput, optional_preview
from app.schemas.uuid_path import UUIDString

# ProcessElement and ProcessMessageFlow both store bpmn_element_id in VARCHAR(200).
BPMN_ELEMENT_ID_MAX_CHARS = 200
BpmnElementIdPath = Annotated[str, Path(json_schema_extra={"maxLength": BPMN_ELEMENT_ID_MAX_CHARS})]


BPMN_TOO_LARGE = "BPMN XML exceeds 10 MiB."
SvgThumbnail = Annotated[str, Field(json_schema_extra=XML_LIMITS), optional_preview(MAX_XML_BYTES)]


def require_bpmn_size(size: int) -> None:
    if size > MAX_XML_BYTES:
        raise HTTPException(413, BPMN_TOO_LARGE)


class DiagramSave(BaseModel):
    bpmn_xml: XmlInput
    svg_thumbnail: SvgThumbnail | None = None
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
    organization_ids: list[UUIDString] | None = Field(default=None, max_length=500)
    custom_fields: dict | None = None


class MessageFlowUpdate(BaseModel):
    """Set (or clear, with ``null``) the Interface card a message flow realises."""

    interface_id: UUIDString | None = None


# The handlers still clamp scores to 1..5 after access checks.
_AssessmentScore = Annotated[int, Field(ge=INT32_MIN, le=INT32_MAX)]


class ProcessAssessmentCreate(BaseModel):
    assessment_date: DateInput
    overall_score: _AssessmentScore
    efficiency: _AssessmentScore
    effectiveness: _AssessmentScore
    compliance: _AssessmentScore
    automation: _AssessmentScore
    notes: str | None = None
    action_items: list[dict] | None = Field(default=None, max_length=500)


class ProcessAssessmentUpdate(BaseModel):
    overall_score: _AssessmentScore | None = None
    efficiency: _AssessmentScore | None = None
    effectiveness: _AssessmentScore | None = None
    compliance: _AssessmentScore | None = None
    automation: _AssessmentScore | None = None
    notes: str | None = None
    action_items: list[dict] | None = Field(default=None, max_length=500)


# ── Process flow version (draft/published/archived workflow) ──────


class ProcessFlowVersionCreate(BaseModel):
    """Create a new draft process flow."""

    bpmn_xml: XmlInput
    svg_thumbnail: SvgThumbnail | None = None
    based_on_id: UUIDString | None = None  # UUID of version to clone from


class ProcessFlowVersionUpdate(BaseModel):
    """Update an existing draft process flow."""

    bpmn_xml: XmlInput | None = None
    svg_thumbnail: SvgThumbnail | None = None


class ProcessFlowVersionWithdraw(BaseModel):
    """Withdraw (unpublish) a published process flow.

    The reason is mandatory and is stored verbatim on the version: a withdrawal
    without a recorded justification is not auditable. ``min_length`` only stops
    an empty submission — the endpoint additionally rejects whitespace-only
    input, mirroring the risk-acceptance rationale check in ``risks.py``.
    """

    reason: str = Field(min_length=10, max_length=2000)
