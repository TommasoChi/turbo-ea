"""Request and response contracts of the Automations API."""

from __future__ import annotations

import re
import uuid
from typing import Annotated, Any, Literal

from fastapi import Path
from pydantic import BaseModel, Field, SecretStr, StringConstraints, model_validator

from app.schemas.integer_limits import OutputCount, output_range
from app.schemas.string_limits import SerializedTimestamp, SerializedUUID, documented_length
from app.services.automations import settings as automation_settings
from app.services.automations.model import MAX_ACTIONS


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


#: PostgreSQL stores no NUL, and neither it nor the response can encode an unpaired surrogate.
_UNSTORABLE = re.compile(r"[\x00\ud800-\udfff]")


class _StorableText(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def storable_text(cls, data: Any) -> Any:
        pending = [data]
        while pending:
            value = pending.pop()
            if isinstance(value, str) and _UNSTORABLE.search(value):
                raise ValueError("Text holds a NUL character or an unpaired surrogate")
            if isinstance(value, dict):
                pending += [*value.keys(), *value.values()]
            elif isinstance(value, list):
                pending += value
        return data


class RuleIn(_StorableText):
    # The rule model words an empty or over-long name (``name_required``, ``name_too_long``) and
    # an empty card type; the schema bounds only what would cost the server to read.
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
    description: str = Field(default="", max_length=4000)
    subject_type: str = Field(max_length=100)
    trigger: dict[str, Any]
    conditions: dict[str, Any] | None = None
    # The rule service reports too_many_actions for saved rules and test runs.
    actions: list[dict[str, Any]] = Field(
        default_factory=list, json_schema_extra={"maxItems": MAX_ACTIONS}
    )
    options: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = False


class RuleOut(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(200)]
    description: str
    subject_type: Annotated[str, documented_length(100)]
    enabled: bool
    trigger: dict[str, Any]
    conditions: dict[str, Any]
    actions: list[dict[str, Any]]
    options: dict[str, Any]
    template_key: Annotated[str, documented_length(100)] | None = None
    last_run_at: SerializedTimestamp | None = None
    last_outcome: Annotated[str, documented_length(20)] | None = None
    created_at: SerializedTimestamp | None = None
    updated_at: SerializedTimestamp | None = None
    created_by: SerializedUUID | None = None
    updated_by: SerializedUUID | None = None
    problems: list[ProblemOut] = Field(default_factory=list)
    warnings: list[ProblemOut] = Field(default_factory=list)


class TemplateOut(BaseModel):
    """A ready-made rule. ``texts`` maps each text slot (``actions.<i>.<param>``) to its English
    text; the client translates name, description and texts by ``key``."""

    key: str
    category: Literal["governance", "lifecycle", "data_quality", "delivery"]
    name: str
    description: str
    definition: dict[str, Any]
    subject_type: str
    texts: dict[str, str]
    usable: bool
    problems: list[ProblemOut] = Field(default_factory=list)


class UseTemplateIn(_StorableText):
    """The rule to make of a template: its name, description and texts, as the person wants them
    saved. A slot left out keeps the English text."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
    description: str = Field(default="", max_length=4000)
    texts: dict[str, Annotated[str, StringConstraints(max_length=10_000)]] = Field(
        default_factory=dict, max_length=50
    )


class CardRunsOut(BaseModel):
    """The runs about one card that are still kept; all but ``count`` null when there is none."""

    count: OutputCount
    last_state: str | None = None
    last_rule_name: str | None = None
    last_started_at: SerializedTimestamp | None = None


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
    cleared: OutputCount


class OverviewOut(BaseModel):
    rules: OutputCount
    enabled: OutputCount
    executions_30d: OutputCount
    failed_30d: OutputCount


class JobStarted(BaseModel):
    job_id: SerializedUUID
    rule_id: str
    kind: str
    state: str


class JobOut(JobStarted):
    progress: dict[str, Any]
    result: dict[str, Any] | None = None
    error: str | None = None
    started_at: SerializedTimestamp | None = None
    finished_at: SerializedTimestamp | None = None


class JobBusyBody(BaseModel):
    error: Literal["job_busy"] = "job_busy"
    #: The running job's id when the caller started it; null for another person's job or a
    #: scheduled scan, which the caller cannot follow.
    job_id: SerializedUUID | None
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
    id: SerializedUUID
    rule_id: SerializedUUID
    rule_name: Annotated[str, documented_length(200)] | None = None
    subject_id: SerializedUUID | None = None
    subject_type: Annotated[str, documented_length(100)] | None = None
    subject_name: Annotated[str, documented_length(500)] | None = None
    trigger_kind: Annotated[str, documented_length(40)]
    state: Annotated[str, documented_length(20)]
    batch_id: SerializedUUID | None = None
    execution_id: SerializedUUID
    summary: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    started_at: SerializedTimestamp
    finished_at: SerializedTimestamp | None = None


class SettingsOut(BaseModel):
    fallback_user_id: uuid.UUID | None = None
    max_cards_per_scan: Annotated[
        int,
        output_range(
            automation_settings.MIN_MAX_CARDS_PER_SCAN, automation_settings.MAX_MAX_CARDS_PER_SCAN
        ),
    ]
    notify_window_minutes: Annotated[
        int, output_range(0, automation_settings.MAX_NOTIFY_WINDOW_MINUTES)
    ]
    webhook_allow_hosts: list[Annotated[str, documented_length(253)]]


class SettingsIn(BaseModel):
    fallback_user_id: uuid.UUID | None = None
    max_cards_per_scan: int = Field(
        strict=True,
        ge=automation_settings.MIN_MAX_CARDS_PER_SCAN,
        le=automation_settings.MAX_MAX_CARDS_PER_SCAN,
    )
    #: Null keeps the stored window.
    notify_window_minutes: int | None = Field(
        default=None, strict=True, ge=0, le=automation_settings.MAX_NOTIFY_WINDOW_MINUTES
    )
    #: Null keeps the stored list.
    webhook_allow_hosts: list[Annotated[str, StringConstraints(max_length=1000)]] | None = Field(
        default=None, max_length=200
    )


_SECRET_NAME_MAX_CHARS = 50
WebhookSecretNamePath = Annotated[
    str, Path(json_schema_extra={"maxLength": _SECRET_NAME_MAX_CHARS})
]


class WebhookSecretIn(_StorableText):
    # The service words the real limits; this bounds only what would cost the server to read.
    value: SecretStr = Field(max_length=10_000)


class WebhookSecretsOut(BaseModel):
    names: list[Annotated[str, documented_length(_SECRET_NAME_MAX_CHARS)]]
