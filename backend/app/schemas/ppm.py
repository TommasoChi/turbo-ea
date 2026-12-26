import uuid
from datetime import MAXYEAR, MINYEAR, datetime
from datetime import date as date_type
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.date_input import DateInput
from app.schemas.integer_limits import INT32_MAX, OutputCount, OutputInt32, output_range
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDString
from app.services.card_scope import MAX_PAGE
from app.services.fiscal_year import (
    FISCAL_YEAR_LOOKAHEAD,
    FISCAL_YEAR_LOOKBACK,
    MAX_FISCAL_YEAR,
    MIN_FISCAL_YEAR,
)
from app.services.ppm_external_ref import (
    MAX_EXTERNAL_REF_LENGTH,
    MAX_EXTERNAL_URL_LENGTH,
    check_reference_pair,
    normalise_external_ref,
    normalise_external_url,
)

PpmTitle = Annotated[str, Field(max_length=500)]
PpmTaskTag = Annotated[str, Field(max_length=200)]

# --- Status Reports ---

StatusText = Annotated[str | None, Field(max_length=250)]


class PpmStatusReportCreate(BaseModel):
    report_date: DateInput
    schedule_health: Literal["onTrack", "atRisk", "offTrack"] = "onTrack"
    cost_health: Literal["onTrack", "atRisk", "offTrack"] = "onTrack"
    scope_health: Literal["onTrack", "atRisk", "offTrack"] = "onTrack"
    summary: StatusText = None
    accomplishments: StatusText = None
    next_steps: StatusText = None


class PpmStatusReportUpdate(BaseModel):
    report_date: DateInput | None = None
    schedule_health: Literal["onTrack", "atRisk", "offTrack"] | None = None
    cost_health: Literal["onTrack", "atRisk", "offTrack"] | None = None
    scope_health: Literal["onTrack", "atRisk", "offTrack"] | None = None
    summary: StatusText = None
    accomplishments: StatusText = None
    next_steps: StatusText = None


class ReporterOut(BaseModel):
    id: SerializedUUID
    display_name: Annotated[str, documented_length(320)]


class PpmStatusReportOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    reporter_id: SerializedUUID | None = None
    reporter: ReporterOut | None = None
    report_date: date_type
    schedule_health: str
    cost_health: str | None
    scope_health: str
    summary: str | None
    accomplishments: str | None
    next_steps: str | None
    created_at: datetime
    updated_at: datetime


class PpmPortfolioReportOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    reporter_id: SerializedUUID | None = None
    reporter: ReporterOut | None = None
    report_date: date_type
    schedule_health: str
    cost_health: str | None = None
    scope_health: str
    summary: str | None
    accomplishments: str | None
    next_steps: str | None
    created_at: datetime
    updated_at: datetime


class PmlInitiativeScheduleOut(BaseModel):
    initiative_id: SerializedUUID
    start_date: date_type | None = None
    end_date: date_type | None = None
    actual_start_date: date_type | None = None
    actual_end_date: date_type | None = None
    start_label: str | None = None
    end_label: str | None = None
    actual_start_label: str | None = None
    actual_end_label: str | None = None
    plan_start_date: date_type | None = None
    plan_end_date: date_type | None = None
    plan_derived: bool = False
    schedule_health: str | None = None
    cost_health: str | None = None
    scope_health: str | None = None


# --- Cost Lines ---


class PmlProviderChoice(BaseModel):
    id: uuid.UUID
    name: str
    type: str
    parent_id: uuid.UUID
    alias: str | None = None


class PmlProviderChoicePage(BaseModel):
    items: list[PmlProviderChoice]
    total: OutputCount


class PpmCostLineCreate(BaseModel):
    provider_child_id: uuid.UUID | None = None
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    field_values: dict[str, Any] = Field(default_factory=dict)
    budget_line_id: uuid.UUID
    description: str
    category: Literal["capex", "opex"]
    planned: float = 0
    actual: float = 0
    erp: float = 0
    date: DateInput | None = None


class PpmCostLineUpdate(BaseModel):
    provider_child_id: uuid.UUID | None = None
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    field_values: dict[str, Any] | None = None
    budget_line_id: uuid.UUID | None = None
    description: str | None = None
    category: Literal["capex", "opex"] | None = None
    planned: float | None = None
    actual: float | None = None
    erp: float | None = None
    date: DateInput | None = None

    @field_validator("description", "category", "planned", "actual", "erp")
    @classmethod
    def _required_fields_cannot_be_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class PpmCostLineOut(BaseModel):
    provider_child_id: uuid.UUID | None = None
    provider: dict[str, Any] | None = None
    provider_child_enabled: bool = False
    reference_display: dict[str, Any] = Field(default_factory=dict)
    field_values: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    budget_line_id: uuid.UUID | None = None
    id: SerializedUUID
    initiative_id: SerializedUUID
    description: str
    category: str
    # Amounts are omitted (not zeroed) for a reader without cost access.
    planned: float | None = None
    actual: float | None = None
    erp: float | None = None
    date: date_type | None = None
    created_at: datetime
    updated_at: datetime


# --- Budget Lines ---


def blank_description_to_none(value: str | None) -> str | None:
    """A budget line's description is optional: a blank is "no description".

    The dialog already sends ``null`` for an empty box; this keeps an API or
    MCP caller from storing ``""`` as a second "nothing" state.
    """
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class PpmBudgetLineCreate(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    field_values: dict[str, Any] = Field(default_factory=dict)
    fiscal_year: int = Field(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)
    category: Literal["capex", "opex"]
    description: str | None = None
    amount: float = 0

    @field_validator("description")
    @classmethod
    def _normalise_description(cls, value: str | None) -> str | None:
        return blank_description_to_none(value)


class PpmBudgetLineUpdate(BaseModel):
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    field_values: dict[str, Any] | None = None
    fiscal_year: int | None = Field(default=None, ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)
    category: Literal["capex", "opex"] | None = None
    description: str | None = None
    amount: float | None = None

    @field_validator("fiscal_year", "category", "amount")
    @classmethod
    def _required_fields_cannot_be_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Field cannot be null")
        return value

    @field_validator("description")
    @classmethod
    def _normalise_description(cls, value: str | None) -> str | None:
        return blank_description_to_none(value)


class PpmBudgetLineOut(BaseModel):
    reference_display: dict[str, Any] = Field(default_factory=dict)
    field_values: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    id: SerializedUUID
    initiative_id: SerializedUUID
    fiscal_year: OutputInt32
    category: str
    description: str | None = None
    amount: float | None = None
    created_at: datetime
    updated_at: datetime


class PpmInvoiceCreate(BaseModel):
    field_values: dict[str, Any] = Field(default_factory=dict)
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    cost_item_id: uuid.UUID
    invoice_date: DateInput
    invoice_id: str = Field(min_length=1)
    amount: Decimal = Field(ge=0)

    @field_validator("invoice_id")
    @classmethod
    def _strip_reference(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Invoice ID is required")
        return value


class PpmInvoiceUpdate(BaseModel):
    field_values: dict[str, Any] | None = None
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    cost_item_id: uuid.UUID | None = None
    invoice_date: DateInput | None = None
    invoice_id: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)

    @field_validator("invoice_id")
    @classmethod
    def _strip_reference(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("Invoice ID is required")
        return value


class PpmInvoiceOut(BaseModel):
    reference_display: dict[str, Any] = Field(default_factory=dict)
    field_values: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    model_config = {"from_attributes": True}

    id: uuid.UUID
    initiative_id: uuid.UUID
    cost_item_id: uuid.UUID
    invoice_date: date_type
    invoice_id: str
    amount: Decimal


class PpmFinancialCostOut(BaseModel):
    provider_child_id: uuid.UUID | None = None
    provider: dict[str, Any] | None = None
    provider_child_enabled: bool = False
    reference_display: dict[str, Any] = Field(default_factory=dict)
    field_values: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    id: SerializedUUID
    budget_line_id: SerializedUUID | None
    description: str
    category: str
    planned: str | None = None
    actual: str | None = None
    erp: str | None = None
    date: date_type | None
    total_invoiced: str | None = None
    remaining_to_invoice: str | None = None


class PpmFinancialBudgetOut(BaseModel):
    provider: dict[str, Any] | None = None
    provider_child_enabled: bool = False
    reference_display: dict[str, Any] = Field(default_factory=dict)
    field_values: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    id: SerializedUUID
    fiscal_year: OutputInt32
    category: str
    description: str | None
    amount: str | None = None
    total_cost_items: str | None = None
    remaining_budget: str | None = None
    total_invoiced: str | None = None
    remaining_to_invoice: str | None = None


class PpmFinancialTotalsOut(BaseModel):
    amount: str | None = None
    total_cost_items: str | None = None
    remaining_budget: str | None = None
    total_invoiced: str | None = None
    remaining_to_invoice: str | None = None


class PpmFinancialSubtotalOut(PpmFinancialTotalsOut):
    fiscal_year: OutputInt32
    category: str


class PpmFinancialComparisonSide(BaseModel):
    capex: str
    opex: str
    total: str
    derived: bool


class PpmFinancialComparison(BaseModel):
    budget: PpmFinancialComparisonSide
    actual: PpmFinancialComparisonSide
    erp: PpmFinancialComparisonSide


class PpmFinancialsOut(BaseModel):
    field_definitions: dict[str, Any] = Field(default_factory=dict)
    initiative_id: SerializedUUID
    budget_lines: list[PpmFinancialBudgetOut]
    budget_subtotals: list[PpmFinancialSubtotalOut]
    budget_totals: PpmFinancialTotalsOut | None = None
    cost_items: list[PpmFinancialCostOut]
    invoice_access: bool
    invoices: list[PpmInvoiceOut] | None = None
    actual_invoiced: str | None = None
    card_comparison: PpmFinancialComparison | None = None


# --- Risks ---


class PpmRiskCreate(BaseModel):
    title: PpmTitle
    description: str | None = None
    probability: int = Field(3, ge=1, le=5)
    impact: int = Field(3, ge=1, le=5)
    mitigation: str | None = None
    owner_id: UUIDString | None = None
    status: Literal["open", "mitigating", "mitigated", "closed", "accepted"] = "open"


class PpmRiskUpdate(BaseModel):
    title: PpmTitle | None = None
    description: str | None = None
    probability: int | None = Field(None, ge=1, le=5)
    impact: int | None = Field(None, ge=1, le=5)
    mitigation: str | None = None
    owner_id: UUIDString | None = None
    status: Literal["open", "mitigating", "mitigated", "closed", "accepted"] | None = None


class PpmRiskOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    title: str
    description: str | None
    probability: OutputInt32
    impact: OutputInt32
    risk_score: OutputInt32
    mitigation: str | None
    owner_id: SerializedUUID | None
    owner_name: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


# --- External reference (work packages and tasks) ---


class _ExternalReferenceFields(BaseModel):
    """``external_url`` + ``external_ref`` on a work package or task.

    Both normalised by ``app.services.ppm_external_ref``; a create also checks
    the pair (a display name needs a URL). An update checks the pair in the
    route, against the row's resulting state.
    """

    external_url: Annotated[str, documented_length(MAX_EXTERNAL_URL_LENGTH)] | None = None
    external_ref: Annotated[str, documented_length(MAX_EXTERNAL_REF_LENGTH)] | None = None

    @field_validator("external_url")
    @classmethod
    def _normalise_external_url(cls, value: str | None) -> str | None:
        return normalise_external_url(value)

    @field_validator("external_ref")
    @classmethod
    def _normalise_external_ref(cls, value: str | None) -> str | None:
        return normalise_external_ref(value)


class _ExternalReferenceCreate(_ExternalReferenceFields):
    @model_validator(mode="after")
    def _check_reference_pair(self):
        check_reference_pair(self.external_url, self.external_ref)
        return self


# --- Tasks ---


class PpmTaskCreate(_ExternalReferenceCreate):
    title: PpmTitle
    description: str | None = None
    status: Literal["todo", "in_progress", "done", "blocked"] = "todo"
    priority: Literal["critical", "high", "medium", "low"] = "medium"
    assignee_id: UUIDString | None = None
    start_date: DateInput | None = None
    due_date: DateInput | None = None
    sort_order: int = Field(0, ge=-(2**31), le=2**31 - 1)
    tags: list[PpmTaskTag] = Field(default=[], max_length=200)
    wbs_id: UUIDString | None = None


class PpmTaskUpdate(_ExternalReferenceFields):
    title: PpmTitle | None = None
    description: str | None = None
    status: Literal["todo", "in_progress", "done", "blocked"] | None = None
    priority: Literal["critical", "high", "medium", "low"] | None = None
    assignee_id: UUIDString | None = None
    start_date: DateInput | None = None
    due_date: DateInput | None = None
    sort_order: int | None = Field(None, ge=-(2**31), le=2**31 - 1)
    tags: list[PpmTaskTag] | None = Field(default=None, max_length=200)
    wbs_id: UUIDString | None = None


class PpmTaskOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    title: str
    description: str | None
    status: str
    priority: str
    assignee_id: SerializedUUID | None
    assignee_name: str | None = None
    start_date: date_type | None = None
    due_date: date_type | None
    sort_order: OutputInt32
    tags: list[str]
    wbs_id: SerializedUUID | None = None
    comment_count: OutputCount = 0
    external_url: Annotated[str, documented_length(MAX_EXTERNAL_URL_LENGTH)] | None = None
    external_ref: Annotated[str, documented_length(MAX_EXTERNAL_REF_LENGTH)] | None = None
    created_at: datetime
    updated_at: datetime


# --- Task Comments ---


class PpmTaskCommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)


class PpmTaskCommentUpdate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)


class PpmTaskCommentOut(BaseModel):
    id: SerializedUUID
    task_id: SerializedUUID
    user_id: SerializedUUID
    user_display_name: Annotated[str, documented_length(200)]
    content: str
    created_at: datetime
    updated_at: datetime


# --- WBS (Work Breakdown Structure) ---


class PpmWbsCreate(_ExternalReferenceCreate):
    title: PpmTitle
    description: str | None = None
    parent_id: UUIDString | None = None
    start_date: DateInput | None = None
    end_date: DateInput | None = None
    sort_order: int = Field(0, ge=-(2**31), le=2**31 - 1)
    is_milestone: bool = False
    completion: float = Field(0, ge=0, le=100)
    assignee_id: UUIDString | None = None


class PpmWbsUpdate(_ExternalReferenceFields):
    title: PpmTitle | None = None
    description: str | None = None
    parent_id: UUIDString | None = None
    start_date: DateInput | None = None
    end_date: DateInput | None = None
    sort_order: int | None = Field(None, ge=-(2**31), le=2**31 - 1)
    is_milestone: bool | None = None
    completion: float | None = Field(None, ge=0, le=100)
    assignee_id: UUIDString | None = None


class PpmWbsOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    parent_id: SerializedUUID | None
    title: str
    description: str | None
    start_date: date_type | None
    end_date: date_type | None
    sort_order: OutputInt32
    is_milestone: bool = False
    completion: float = 0
    assignee_id: SerializedUUID | None = None
    assignee_name: str | None = None
    progress: float = 0
    task_count: OutputCount = 0
    external_url: Annotated[str, documented_length(MAX_EXTERNAL_URL_LENGTH)] | None = None
    external_ref: Annotated[str, documented_length(MAX_EXTERNAL_REF_LENGTH)] | None = None
    created_at: datetime
    updated_at: datetime


# --- Gantt row move (drag a row in the task list) ---


class PpmGanttMove(BaseModel):
    """Move one Gantt row: re-parent it and place it among its siblings.

    ``position`` is the index among the same-kind siblings under the new
    parent (work packages and tasks keep separate orders), counted with the
    moved row left out; a value past the end appends.
    """

    kind: Literal["task", "wbs"]
    id: uuid.UUID
    parent_wbs_id: uuid.UUID | None = None
    position: int = Field(..., ge=0, le=INT32_MAX)


# --- Gantt Dependencies (FS only for now) ---


class PpmDependencyCreate(BaseModel):
    pred_kind: Literal["task", "wbs"]
    pred_id: UUIDString
    succ_kind: Literal["task", "wbs"]
    succ_id: UUIDString
    kind: Literal["FS"] = "FS"


class PpmDependencyOut(BaseModel):
    id: SerializedUUID
    initiative_id: SerializedUUID
    pred_kind: Literal["task", "wbs"]
    pred_id: SerializedUUID
    succ_kind: Literal["task", "wbs"]
    succ_id: SerializedUUID
    kind: str
    created_at: datetime


# --- Gantt / Dashboard ---


class PpmGanttStakeholder(BaseModel):
    user_id: SerializedUUID
    display_name: Annotated[str, documented_length(320)]
    role_key: str


class PpmRollup(BaseModel):
    """What a parent row shows in place of costs or dates it has not got.

    The quartet is two pairs, each all set or all ``None`` on its own: the
    planned pair when the parent has no budget line of its own and some
    initiative beneath it has, the actual pair when it has no cost line of its
    own and some initiative beneath it has. The dates
    are set only when it has neither a start nor an end date. ``descendant_count``
    is the number of initiatives beneath it on the board
    (``app.services.ppm_rollup``).
    """

    descendant_count: OutputCount
    capex_planned: float | None = None
    capex_actual: float | None = None
    opex_planned: float | None = None
    opex_actual: float | None = None
    start_date: str | None = None
    end_date: str | None = None


class PpmRollupYear(BaseModel):
    """One fiscal year of the initiatives beneath one initiative.

    ``year`` is ``None`` for cost lines without a date, which belong to no year.
    Budget lines sit on their stored fiscal year, cost lines on the fiscal year
    their date falls in (the same rule as ``ppm.byYear``).
    """

    year: OutputInt32 | None
    capex_budget: float = 0
    opex_budget: float = 0
    capex_actual: float = 0
    opex_actual: float = 0


class PpmRollupProvider(BaseModel):
    """Cost of the initiatives beneath one initiative for one (parent, effective) Provider.

    Each side is ``{"id", "name", "status"}``, ``{"status": "UNAVAILABLE"}`` for a Provider the
    reader cannot see (every such Provider is one entry, no id, no name), or ``None`` when the
    cost has none. ``invoiced`` covers the counted cost lines only.
    """

    parent: dict[str, Any] | None = None
    provider: dict[str, Any] | None = None
    actual: float = 0
    invoiced: float = 0


class PpmRollupOut(BaseModel):
    """``GET /ppm/initiatives/{id}/rollup``: the initiatives beneath one initiative.

    Always summed over the descendants alone, never including the initiative's
    own lines or dates — the Overview and Budget & Costs tabs show it beside
    those, or in their place on a side the initiative has no lines of its own
    for. ``has_budget_lines`` / ``has_cost_lines`` describe the initiative
    itself; ``by_year`` is ascending with the undated entry last.
    """

    descendant_count: OutputCount
    capex_planned: float | None = None
    capex_actual: float | None = None
    opex_planned: float | None = None
    opex_actual: float | None = None
    total_planned: float | None = None
    total_actual: float | None = None
    start_date: str | None = None
    end_date: str | None = None
    has_budget_lines: bool = False
    has_cost_lines: bool = False
    by_year: list[PpmRollupYear] = []
    total_invoiced: float | None = None
    by_provider: list[PpmRollupProvider] | None = None


class PpmGroupRef(BaseModel):
    """A group a board row belongs to: the related card that names it."""

    id: SerializedUUID
    name: Annotated[str, documented_length(500)]


class PpmGanttItem(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]
    subtype: Annotated[str, documented_length(100)] | None
    status: str | None
    parent_id: SerializedUUID | None
    start_date: str | None = None
    end_date: str | None = None
    cost_budget: float | None
    cost_actual: float | None
    capex_planned: float | None = None
    capex_actual: float | None = None
    opex_planned: float | None = None
    opex_actual: float | None = None
    # Every group the row belongs to, in board order: under a related-card-type
    # grouping one per visible card of that type it is related to now, so an
    # initiative related to two Applications is listed under both. ``group_id`` /
    # ``group_name`` repeat the first entry for clients that read one group.
    groups: list[PpmGroupRef] = []
    group_id: SerializedUUID | None = None
    group_name: Annotated[str, documented_length(500)] | None = None
    # Under a ``subtype:<key>`` grouping, True on the initiative that names its
    # group (the board shows it as the group header, never as a row).
    group_anchor: bool = False
    actual_start_date: date_type | None = None
    actual_end_date: date_type | None = None
    latest_report: PpmPortfolioReportOut | None = None
    latest_report_id: SerializedUUID | None = None
    stakeholders: list[PpmGanttStakeholder] = []
    rollup: PpmRollup | None = None


class PpmGroupOption(BaseModel):
    type_key: str
    type_label: str
    # The metamodel entity, so callers can resolve the display name themselves.
    # `type_label` used to be the raw type key, which surfaced internal slugs in
    # the grouping dropdown whenever the caller had no metamodel to look up.
    translations: dict = {}
    icon: str | None = None
    color: str | None = None


# --- Build cost report ---

BuildCostKind = Literal["budget", "cost", "erp"]
# A fiscal year can end in the next calendar year. Only the picker spans the full window.
BuildCostYear = Annotated[int, output_range(MINYEAR, MAXYEAR + 1)]
OfferedBuildCostYear = Annotated[
    int, output_range(MINYEAR - FISCAL_YEAR_LOOKBACK, MAXYEAR + 1 + FISCAL_YEAR_LOOKAHEAD)
]


class PpmBuildCostRow(BaseModel):
    id: Annotated[str, documented_length(40)]
    kind: BuildCostKind
    initiative_id: SerializedUUID
    category: str
    amount: float
    fiscal_year: BuildCostYear | None = None
    date: date_type | None = None
    parent_provider_id: SerializedUUID | None = None
    parent_provider_name: Annotated[str, documented_length(500)] | None = None
    provider_id: SerializedUUID | None = None
    provider_name: Annotated[str, documented_length(500)] | None = None
    fields: dict[str, str | None] = {}


class PpmRadarOption(BaseModel):
    id: str
    label: str
    active: bool = True


class PpmRadarField(BaseModel):
    key: str
    label: str
    source: Literal["initiative", "provider", "organization", "budget", "cost_item", "category"]
    options: list[PpmRadarOption] = []


class PpmRadarCatalogue(BaseModel):
    spoke_fields: list[PpmRadarField]
    series_fields: list[PpmRadarField]


class PpmBuildCostInitiative(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]
    lifetime_budget: float
    lifetime_cost: float
    undated_cost: float
    undated_erp: float
    completion: float | None = None
    fields: dict[str, str | None] = {}
    organization_id: SerializedUUID | None = None
    organization_name: Annotated[str, documented_length(500)] | None = None


class PpmBuildCostOut(BaseModel):
    fiscal_year: BuildCostYear
    current_fiscal_year: BuildCostYear
    fiscal_year_start: Annotated[int, output_range(1, 12)]
    years: list[OfferedBuildCostYear]
    narrowed_by_child_provider: bool
    initiatives: list[PpmBuildCostInitiative] | None = None
    radar: PpmRadarCatalogue | None = None
    rows: list[PpmBuildCostRow]
    total: OutputCount
    page: Annotated[int, output_range(1, MAX_PAGE)]
    page_size: Annotated[int, output_range(1, 10_000)]
