from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.date_input import DateText
from app.schemas.integer_limits import ImportInteger, OutputImportInteger, output_range
from app.schemas.payload_sizes import MAX_REPORT_THUMBNAIL_BYTES, optional_preview
from app.schemas.risk_mitigation_task import MAX_LEAD_TIME_DAYS, RecurrenceUnitLiteral
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDBulkItem, UUIDString
from app.services.card_query import valid_lifecycle_stages

CatalogueId = Annotated[str, Field(max_length=100)]


class StakeholderCreate(BaseModel):
    user_id: UUIDString
    role: Annotated[str, documented_length(50)]  # responsible/accountable/observer


class StakeholderReplaceRequest(BaseModel):
    user_id: UUID


class StakeholderReplaceResponse(BaseModel):
    id: SerializedUUID
    user_id: SerializedUUID
    user_display_name: Annotated[str, documented_length(200)] | None
    role: Annotated[str, documented_length(50)]
    role_label: str


class StakeholderBulkOperation(BaseModel):
    """One add/remove of a (card, user, role) stakeholder assignment.

    The user may be referenced by ``user_id`` or by ``user_email`` (resolved
    case-insensitively server-side) — the spreadsheet importer round-trips
    emails, the grid editor already holds ids.
    """

    row_index: ImportInteger | None = None
    action: Literal["add", "remove"] = "add"
    card_id: UUIDBulkItem | None = None
    stakeholder_id: UUIDBulkItem | None = None
    user_id: UUIDBulkItem | None = None
    user_email: str | None = None
    role: Annotated[str, documented_length(50)] | None = None

    @model_validator(mode="after")
    def _require_user_ref(self) -> StakeholderBulkOperation:
        if self.stakeholder_id is not None:
            if self.action != "remove" or any(
                value is not None
                for value in (self.card_id, self.user_id, self.user_email, self.role)
            ):
                raise ValueError("A stakeholder_id removal cannot include assignment fields")
        elif not self.card_id or not self.role or not (self.user_id or self.user_email):
            raise ValueError("card_id, role and either user_id or user_email are required")
        return self


class StakeholderBulkRequest(BaseModel):
    operations: list[StakeholderBulkOperation] = Field(..., min_length=1, max_length=1000)
    dry_run: bool = False


class StakeholderBulkResult(BaseModel):
    row_index: OutputImportInteger | None = None
    status: Literal["added", "removed", "noop", "error"]
    error: str | None = None
    error_code: str | None = None
    http_status: Annotated[int, output_range(400, 599)] | None = None
    stakeholder_id: SerializedUUID | None = None


class StakeholderBulkResponse(BaseModel):
    results: list[StakeholderBulkResult]
    added: Annotated[int, output_range(0, 1_000)]
    removed: Annotated[int, output_range(0, 1_000)]
    failed: Annotated[int, output_range(0, 1_000)]
    dry_run: bool


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    parent_id: UUIDString | None = None


class CommentUpdate(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)


class CommentResponse(BaseModel):
    id: str
    card_id: str
    user_id: str
    user_display_name: str | None = None
    content: str
    parent_id: str | None = None
    # The channel behind the create / the last edit (``web``, ``mcp``, ``api``,
    # ``ext``, ``system``); None for comments made before migration 170.
    created_via: str | None = None
    updated_via: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    replies: list[CommentResponse] = []

    model_config = {"from_attributes": True}


class TodoCreate(BaseModel):
    description: str
    assigned_to: UUIDString | None = None
    due_date: DateText | None = None
    # Optional in-app deep link rendered on the todo (e.g. an ADR page).
    # Relative paths only ("/…") — validated in the route so a todo can
    # never carry an external URL.
    link: str | None = Field(default=None, max_length=500)
    # Recurrence (card todos only). ``recurrence_unit == "none"`` (the
    # default) creates an ordinary one-shot todo. ``lead_time_days`` is
    # optional — when omitted on a recurring todo the server picks a smart
    # per-unit default (see ``recurrence.default_lead_time_days``).
    recurrence_unit: RecurrenceUnitLiteral = "none"
    recurrence_interval: int = Field(default=1, ge=1, le=365)
    lead_time_days: int | None = Field(default=None, ge=0, le=MAX_LEAD_TIME_DAYS)


class TodoUpdate(BaseModel):
    description: str | None = None
    status: Annotated[str, documented_length(20)] | None = None
    assigned_to: UUIDString | None = None
    due_date: DateText | None = None
    recurrence_unit: RecurrenceUnitLiteral | None = None
    recurrence_interval: int | None = Field(default=None, ge=1, le=365)
    lead_time_days: int | None = Field(default=None, ge=0, le=MAX_LEAD_TIME_DAYS)


class TodoResponse(BaseModel):
    id: str
    card_id: str | None = None
    description: str
    status: str
    assigned_to: str | None = None
    assignee_name: str | None = None
    created_by: str | None = None
    due_date: str | None = None
    created_at: datetime | None = None
    series_id: str | None = None
    recurrence_unit: str = "none"
    recurrence_interval: int = 1
    lead_time_days: int = 0
    # External-tracker mirror (extension todos bridge). Read-only over REST —
    # deliberately absent from TodoCreate/TodoUpdate.
    external_ref: str | None = None
    external_url: str | None = None
    external_source: str | None = None

    model_config = {"from_attributes": True}


_ALLOWED_DOCUMENT_URL_SCHEMES = ("http://", "https://", "mailto:")


def _normalise_document_url(v: str | None) -> str | None:
    """Strip a document link's URL and require an allowed scheme.

    An empty or whitespace-only value means *no URL* and is stored as
    ``None`` — the Resources tab already sends ``null`` for an empty field,
    and on an update ``""`` is how a caller clears the URL. Anything else
    must start with ``http://``, ``https://`` or ``mailto:``; the check is
    shared by create and update so the two can never disagree (#1166).
    """
    if v is None:
        return None
    v = v.strip()
    if not v:
        return None
    if not v.startswith(_ALLOWED_DOCUMENT_URL_SCHEMES):
        raise ValueError("URL must use http://, https://, or mailto: scheme")
    return v


class DocumentCreate(BaseModel):
    name: Annotated[str, documented_length(500)]
    url: str | None = Field(default=None, max_length=8192)
    type: Annotated[str, documented_length(50)] = "link"

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str | None) -> str | None:
        return _normalise_document_url(v)


class DocumentUpdate(BaseModel):
    """Partial update of a document link — omitted fields stay unchanged.

    ``url`` may be set to ``null`` (or ``""``) to clear it; ``name`` and
    ``type`` cannot be blanked.
    """

    name: Annotated[str, documented_length(500)] | None = None
    url: str | None = Field(default=None, max_length=8192)
    type: Annotated[str, documented_length(50)] | None = None

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str | None) -> str | None:
        return _normalise_document_url(v)

    @field_validator("name", "type")
    @classmethod
    def validate_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
        return v


class FileAttachmentUpdate(BaseModel):
    """Rename or re-categorise a file attachment — omitted fields stay as is.

    The bytes are untouched (that is what ``PUT …/content`` is for), so a new
    ``name`` must keep an extension that maps to the stored format; the route
    checks that against the row. ``category`` set to ``""`` or ``null`` clears.
    """

    name: Annotated[str, documented_length(500)] | None = None
    category: Annotated[str, documented_length(50)] | None = None

    @field_validator("name")
    @classmethod
    def validate_not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("must not be empty")
        return v

    @field_validator("category")
    @classmethod
    def normalise_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None


class DocumentResponse(BaseModel):
    id: str
    card_id: str
    name: str
    url: str | None = None
    type: str
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


TagGroupMode = Literal["single", "multi"]


class TagGroupCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    mode: TagGroupMode = "multi"
    mandatory: bool = False
    restrict_to_types: list[Annotated[str, Field(max_length=100)]] | None = Field(
        default=None, max_length=100
    )
    # Validate and roll back: nothing is stored and no audit row is written.
    dry_run: bool = False


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    color: str | None = Field(default=None, max_length=20)
    # Validate and roll back: nothing is stored and no audit row is written.
    dry_run: bool = False


class TagGroupUpdate(BaseModel):
    name: Annotated[str, documented_length(200)] | None = None
    description: str | None = None
    mode: TagGroupMode | None = None
    mandatory: bool | None = None
    restrict_to_types: list[Annotated[str, Field(max_length=100)]] | None = Field(
        default=None, max_length=100
    )


class TagUpdate(BaseModel):
    name: Annotated[str, documented_length(200)] | None = None
    description: str | None = None
    color: Annotated[str, documented_length(20)] | None = None


# The cap matches the bulk card create's: the MCP wrapper sends far fewer
# (``MCP_MAX_CARDS_PER_CALL``), and the importer-sized ceiling bounds the rest.
MAX_CARD_TAG_OPERATIONS = 2000
MAX_TAGS_PER_OPERATION = 200


class CardTagOperation(BaseModel):
    """Add, remove or replace tags on one card."""

    card_id: UUIDBulkItem
    tag_ids: list[UUIDBulkItem] = Field(default_factory=list, max_length=MAX_TAGS_PER_OPERATION)
    mode: Literal["add", "remove", "replace"]


class CardTagBulkRequest(BaseModel):
    operations: list[CardTagOperation] = Field(
        ..., min_length=1, max_length=MAX_CARD_TAG_OPERATIONS
    )
    dry_run: bool = False


class CardTagBulkResult(BaseModel):
    """One row's outcome. ``status`` is ``updated`` (or ``unchanged`` when the
    card already had that set), ``not_found`` for a card that does not exist
    or that the caller may not read, ``failed`` for an archived card, a bad id
    or a group rule. ``tag_ids`` is the card's resulting set (empty unless the
    row succeeded)."""

    index: Annotated[int, output_range(0, MAX_CARD_TAG_OPERATIONS - 1)]
    card_id: str
    status: Literal["updated", "unchanged", "not_found", "failed"]
    added: list[SerializedUUID] = []
    removed: list[SerializedUUID] = []
    tag_ids: list[SerializedUUID] = []
    error: str | None = None


class CardTagBulkResponse(BaseModel):
    results: list[CardTagBulkResult]
    updated: Annotated[int, output_range(0, MAX_CARD_TAG_OPERATIONS)]
    unchanged: Annotated[int, output_range(0, MAX_CARD_TAG_OPERATIONS)]
    failed: Annotated[int, output_range(0, MAX_CARD_TAG_OPERATIONS)]
    dry_run: bool


class TagGroupResponse(BaseModel):
    id: str
    name: str
    description: str | None = None
    mode: str
    mandatory: bool
    tags: list[TagResponse] = []

    model_config = {"from_attributes": True}


class TagResponse(BaseModel):
    id: str
    name: str
    color: str | None = None
    tag_group_id: str

    model_config = {"from_attributes": True}


class BookmarkShareEntry(BaseModel):
    user_id: UUIDString
    can_edit: bool = False


class BookmarkFilters(BaseModel):
    filters: dict | None = None

    @field_validator("filters")
    @classmethod
    def validate_lifecycle_stages(cls, filters: dict | None) -> dict | None:
        if filters is not None and "lifecycleStages" in filters:
            stages = filters["lifecycleStages"]
            if not isinstance(stages, list) or not all(isinstance(s, str) for s in stages):
                raise ValueError("lifecycleStages must be a list of strings")
            if not valid_lifecycle_stages(stages):
                raise ValueError("lifecycleStages exceeds the stage limits")
        return filters


class BookmarkCreate(BookmarkFilters):
    name: Annotated[str, documented_length(200)]
    card_type: Annotated[str, documented_length(100)] | None = None
    columns: list | None = Field(default=None, max_length=1024)
    column_state: list | None = Field(default=None, max_length=1024)
    column_filter_model: dict | None = None
    sort: dict | None = None
    is_default: bool = False
    visibility: Annotated[str, documented_length(20)] = "private"
    odata_enabled: bool = False
    shared_with: list[BookmarkShareEntry] | None = Field(default=None, max_length=500)
    # A multi-hop card query or an ``all_of`` / ``any_of`` stack of them
    # (``app/services/card_query.py``); the view's ``card_type`` and
    # ``filters.types`` are pinned to its start types (``card_type`` only when
    # there is one).
    query: dict | None = None


class BookmarkUpdate(BookmarkFilters):
    name: Annotated[str, documented_length(200)] | None = None
    card_type: Annotated[str, documented_length(100)] | None = None
    columns: list | None = Field(default=None, max_length=1024)
    column_state: list | None = Field(default=None, max_length=1024)
    column_filter_model: dict | None = None
    sort: dict | None = None
    is_default: bool | None = None
    visibility: Annotated[str, documented_length(20)] | None = None
    odata_enabled: bool | None = None
    shared_with: list[BookmarkShareEntry] | None = Field(default=None, max_length=500)
    # ``null`` clears the view's query; absent leaves it as it is.
    query: dict | None = None


class BookmarkResponse(BaseModel):
    id: str
    name: str
    card_type: str | None = None
    filters: dict | None = None
    columns: list | None = None
    column_state: list | None = None
    column_filter_model: dict | None = None
    sort: dict | None = None
    is_default: bool
    visibility: str = "private"
    odata_enabled: bool = False
    owner_id: str | None = None
    owner_name: str | None = None
    is_owner: bool = True
    can_edit: bool = True
    shared_with: list[dict] | None = None
    odata_url: str | None = None
    created_at: datetime | None = None
    query: dict | None = None
    created_via: str | None = None
    updated_via: str | None = None

    model_config = {"from_attributes": True}


class EventResponse(BaseModel):
    id: str
    card_id: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    user_id: str | None = None
    user_display_name: str | None = None
    event_type: str
    data: dict | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


MAX_ALLOWED_EMAIL_DOMAINS = 200


class WebPortalCreate(BaseModel):
    name: Annotated[str, documented_length(200)]
    slug: Annotated[str, documented_length(200)]
    description: str | None = None
    card_type: Annotated[str, documented_length(100)]
    filters: dict | None = None
    display_fields: list | None = Field(default=None, max_length=150)
    card_config: dict | None = None
    is_published: bool = False
    view: Annotated[str, documented_length(32)] | None = (
        None  # "cards" | "ppm_portfolio"; None → "cards"
    )
    access_mode: Annotated[str, documented_length(20)] | None = (
        None  # "public" | "sso"; None → "public"
    )
    allowed_email_domains: list[Annotated[str, Field(max_length=512)]] | None = Field(
        default=None, max_length=MAX_ALLOWED_EMAIL_DOMAINS
    )


class WebPortalUpdate(BaseModel):
    name: Annotated[str, documented_length(200)] | None = None
    slug: Annotated[str, documented_length(200)] | None = None
    description: str | None = None
    card_type: Annotated[str, documented_length(100)] | None = None
    filters: dict | None = None
    display_fields: list | None = Field(default=None, max_length=150)
    card_config: dict | None = None
    is_published: bool | None = None
    view: Annotated[str, documented_length(32)] | None = None
    access_mode: Annotated[str, documented_length(20)] | None = None
    allowed_email_domains: list[Annotated[str, Field(max_length=512)]] | None = Field(
        default=None, max_length=MAX_ALLOWED_EMAIL_DOMAINS
    )


ReportThumbnail = Annotated[
    str,
    Field(
        json_schema_extra={
            "maxLength": MAX_REPORT_THUMBNAIL_BYTES,
            "x-maxBytes": MAX_REPORT_THUMBNAIL_BYTES,
        }
    ),
    optional_preview(MAX_REPORT_THUMBNAIL_BYTES),
]


class SavedReportCreate(BaseModel):
    name: Annotated[str, documented_length(200)]
    description: str | None = None
    report_type: Annotated[str, documented_length(50)]
    config: dict
    thumbnail: ReportThumbnail | None = None
    visibility: Annotated[str, documented_length(20)] = "private"
    shared_with: list[UUIDBulkItem] | None = Field(default=None, max_length=500)


class SavedReportUpdate(BaseModel):
    name: Annotated[str, documented_length(200)] | None = None
    description: str | None = None
    config: dict | None = None
    thumbnail: ReportThumbnail | None = None
    visibility: Annotated[str, documented_length(20)] | None = None
    shared_with: list[UUIDBulkItem] | None = Field(default=None, max_length=500)


# Fix forward refs
TagGroupResponse.model_rebuild()
CommentResponse.model_rebuild()
