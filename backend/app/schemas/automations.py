"""Request and response contracts of the Automations API."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.services.automations import settings as automation_settings


class ProblemOut(BaseModel):
    """One thing wrong with a rule: the client words it from ``code`` and ``params``."""

    code: str
    path: str
    params: dict[str, Any] = Field(default_factory=dict)


class ProblemsBody(BaseModel):
    problems: list[ProblemOut]


class ProblemsDetail(BaseModel):
    """The 422 a refused rule answers with."""

    detail: ProblemsBody


class RuleIn(BaseModel):
    # The rule model words an empty or over-long name (``name_required``, ``name_too_long``) and
    # an empty card type; the schema bounds only what would cost the server to read.
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
    description: str = Field(default="", max_length=4000)
    subject_type: str = Field(max_length=100)
    trigger: dict[str, Any]
    conditions: dict[str, Any] | None = None
    actions: list[dict[str, Any]] = Field(default_factory=list)
    options: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = False


class RuleOut(BaseModel):
    id: str
    name: str
    description: str
    subject_type: str
    enabled: bool
    trigger: dict[str, Any]
    conditions: dict[str, Any]
    actions: list[dict[str, Any]]
    options: dict[str, Any]
    template_key: str | None = None
    last_run_at: str | None = None
    last_outcome: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    created_by: str | None = None
    updated_by: str | None = None
    problems: list[ProblemOut] = Field(default_factory=list)
    warnings: list[ProblemOut] = Field(default_factory=list)


class DraftIn(RuleIn):
    """An unsaved rule to test-run. ``rule_id`` names the saved rule it edits: the hidden-card
    tokens of its answer stand for cards that rule holds."""

    rule_id: uuid.UUID | None = None


class EnabledIn(BaseModel):
    enabled: bool


class RunNowIn(BaseModel):
    """``again`` runs the rule on cards it already acted on too."""

    again: bool = False


class HoldsCleared(BaseModel):
    cleared: int


class OverviewOut(BaseModel):
    rules: int
    enabled: int
    executions_30d: int
    failed_30d: int


class JobStarted(BaseModel):
    job_id: str
    rule_id: str
    kind: str
    state: str


class JobOut(JobStarted):
    progress: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


class JobBusyBody(BaseModel):
    error: Literal["job_busy"] = "job_busy"
    #: The running job's id when the caller started it; null for another person's job or a
    #: scheduled scan, which the caller cannot follow.
    job_id: str | None
    job_kind: str


class JobBusyDetail(BaseModel):
    """The 409 a rule that is already being scanned answers with."""

    detail: JobBusyBody


class RulePausedBody(BaseModel):
    error: Literal["rule_paused"] = "rule_paused"


class RulePausedDetail(BaseModel):
    """The 409 Run now answers with for a rule that is off."""

    detail: RulePausedBody


class RunOut(BaseModel):
    id: str
    rule_id: str
    rule_name: str | None = None
    subject_id: str | None = None
    subject_type: str | None = None
    subject_name: str | None = None
    trigger_kind: str
    state: str
    batch_id: str | None = None
    execution_id: str
    summary: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    started_at: str
    finished_at: str | None = None


class SettingsOut(BaseModel):
    fallback_user_id: uuid.UUID | None = None
    max_cards_per_scan: int


class SettingsIn(BaseModel):
    fallback_user_id: uuid.UUID | None = None
    max_cards_per_scan: int = Field(
        ge=automation_settings.MIN_MAX_CARDS_PER_SCAN, le=automation_settings.MAX_MAX_CARDS_PER_SCAN
    )
