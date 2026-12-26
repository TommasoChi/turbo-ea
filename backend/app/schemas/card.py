from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool, field_validator, model_validator

from app.schemas.integer_limits import ImportInteger, OutputCount, OutputImportInteger, output_range
from app.schemas.string_limits import SerializedUUID, documented_length
from app.schemas.uuid_path import UUIDBulkItem, UUIDString
from app.services.card_query_matches import MAX_IDS, MAX_KEY_CHARS, MAX_NODES
from app.services.card_scope import MAX_PAGE

# M-1: Limits for JSONB dict fields to prevent memory exhaustion
_MAX_DICT_KEYS = 200
_MAX_DICT_DEPTH = 5
_MAX_DICT_STR_LEN = 50_000  # max total serialised size in characters


def _check_depth(obj: Any, current: int = 0) -> int:
    """Return the maximum nesting depth of a dict/list structure."""
    if current > _MAX_DICT_DEPTH:
        return current
    if isinstance(obj, dict):
        if not obj:
            return current
        return max(_check_depth(v, current + 1) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return current
        return max(_check_depth(v, current + 1) for v in obj)
    return current


def _validate_jsonb_dict(v: dict | None, field_name: str) -> dict | None:
    if v is None:
        return v
    if len(v) > _MAX_DICT_KEYS:
        msg = f"{field_name} exceeds maximum of {_MAX_DICT_KEYS} keys"
        raise ValueError(msg)
    if _check_depth(v) > _MAX_DICT_DEPTH:
        msg = f"{field_name} exceeds maximum nesting depth of {_MAX_DICT_DEPTH}"
        raise ValueError(msg)
    # Rough size check via repr length
    if len(repr(v)) > _MAX_DICT_STR_LEN:
        msg = f"{field_name} exceeds maximum serialised size"
        raise ValueError(msg)
    return v


def normalize_parent_id(value: str | None) -> str | None:
    """A card's parent as the API takes it: empty means none, anything else a UUID.

    The edit guards already read ``""`` as "no parent", and every handler then
    fed the value to ``uuid.UUID`` unguarded, so ``""`` on an edit and any
    malformed id answered 500 (fixed in 2.157.3). Returns the canonical
    spelling, which every handler can parse.
    """
    if not value:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ValueError("parent_id must be a UUID") from None


class CardStakeholderInput(BaseModel):
    role: str = Field(min_length=1, max_length=50)
    user_id: uuid.UUID


class CardCreate(BaseModel):
    position_responsible_user_id: uuid.UUID | None = None
    stakeholders: list[CardStakeholderInput] = Field(default_factory=list, max_length=2000)
    type: Annotated[str, documented_length(100)]
    subtype: Annotated[str, documented_length(100)] | None = None
    name: Annotated[str, documented_length(500)]
    description: str | None = None
    parent_id: UUIDString | None = None
    # Label for this card's link to its parent, from the type's
    # ``hierarchy_labels`` vocabulary (#1100). Refused when no parent is set.
    parent_label: Annotated[str, documented_length(100)] | None = None
    lifecycle: dict | None = None
    attributes: dict | None = None
    external_id: Annotated[str, documented_length(500)] | None = None
    alias: Annotated[str, documented_length(500)] | None = None
    # When ``True``, the card-create handler validates ``attributes`` keys
    # against the card type's ``fields_schema`` and rejects unknown keys
    # with a 422 listing the valid keys for that type. Defaults to
    # ``False`` for backwards compatibility with importers that legitimately
    # store side-channel metadata on the JSONB column. Recommended for AI
    # agent writes (S5).
    strict_attributes: bool = False

    @field_validator("parent_id")
    @classmethod
    def validate_parent_id(cls, v: str | None) -> str | None:
        return normalize_parent_id(v)

    @field_validator("lifecycle")
    @classmethod
    def validate_lifecycle(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "lifecycle")

    @field_validator("attributes")
    @classmethod
    def validate_attributes(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "attributes")


class CardUpdateFields(BaseModel):
    name: Annotated[str, documented_length(500)] | None = None
    subtype: Annotated[str, documented_length(100)] | None = None
    description: str | None = None
    parent_id: UUIDString | None = None
    # Omitted leaves the stored label alone (``exclude_unset``); an explicit
    # ``null`` clears it. Clearing ``parent_id`` clears it either way.
    parent_label: Annotated[str, documented_length(100)] | None = None
    lifecycle: dict | None = None
    attributes: dict | None = None
    status: Annotated[str, documented_length(20)] | None = None
    external_id: Annotated[str, documented_length(500)] | None = None
    alias: Annotated[str, documented_length(500)] | None = None
    # Same semantics as ``CardCreate.strict_attributes``.
    strict_attributes: bool = False

    @field_validator("parent_id")
    @classmethod
    def validate_parent_id(cls, v: str | None) -> str | None:
        return normalize_parent_id(v)

    @field_validator("lifecycle")
    @classmethod
    def validate_lifecycle(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "lifecycle")

    @field_validator("attributes")
    @classmethod
    def validate_attributes(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "attributes")


class CardUpdate(CardUpdateFields):
    confirm_organization_root: StrictBool = False
    reattach_organization_branch: bool = False
    lifecycle_stage: str | None = Field(None, max_length=50)


class CardBulkFields(CardUpdateFields):
    @model_validator(mode="before")
    @classmethod
    def reject_lifecycle_stage(cls, value: Any) -> Any:
        if isinstance(value, dict) and "lifecycle_stage" in value:
            raise HTTPException(400, "Lifecycle stages cannot be edited in bulk")
        return value


class CardBulkUpdate(BaseModel):
    ids: list[UUIDString] = Field(max_length=10_000)
    updates: CardBulkFields
    # Mirror the dry-run support already on `CardBulkCreateRequest`. When
    # true, the handler runs every validator and rolls the transaction
    # back instead of committing — used by the MCP `update_cards_bulk`
    # tool to preview field-level diffs before persisting.
    dry_run: bool = False


class TagRef(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(200)]
    color: Annotated[str, documented_length(20)] | None = None
    group_name: Annotated[str, documented_length(200)] | None = None
    # Group names are not unique, so a caller replacing a group's tag needs the id.
    tag_group_id: SerializedUUID | None = None

    model_config = {"from_attributes": True}


class StakeholderRef(BaseModel):
    id: SerializedUUID
    user_id: SerializedUUID
    user_display_name: Annotated[str, documented_length(200)] | None = None
    user_email: Annotated[str, documented_length(320)] | None = None
    role: Annotated[str, documented_length(50)]

    model_config = {"from_attributes": True}


class LifecycleMaintainedRef(BaseModel):
    """Lifecycle phases a licensed extension keeps up to date on a card (SDK
    1.22). Sent only while the claim is in force; those phases cannot be
    edited by hand."""

    ext: str
    name: str
    phases: list[str]


class CardResponse(BaseModel):
    id: SerializedUUID
    type: Annotated[str, documented_length(100)]
    subtype: Annotated[str, documented_length(100)] | None = None
    name: Annotated[str, documented_length(500)]
    description: str | None = None
    parent_id: SerializedUUID | None = None
    parent_label: Annotated[str, documented_length(100)] | None = None
    lifecycle: dict | None = None
    lifecycle_stage: Annotated[str, documented_length(50)] | None = None
    attributes: dict | None = None
    status: Annotated[str, documented_length(20)]
    approval_status: Annotated[str, documented_length(20)]
    approval_actions: list[str] = Field(default_factory=list)
    data_quality: float
    external_id: Annotated[str, documented_length(500)] | None = None
    reference: Annotated[str, documented_length(64)] | None = None
    alias: Annotated[str, documented_length(500)] | None = None
    archived_at: datetime | None = None
    created_by: SerializedUUID | None = None
    updated_by: SerializedUUID | None = None
    # The channel behind the create / the last change (``web``, ``mcp``,
    # ``api``, ``ext``, ``system``); None for cards made before migration 170.
    created_via: Annotated[str, documented_length(20)] | None = None
    updated_via: Annotated[str, documented_length(20)] | None = None
    # Display names of ``created_by`` / ``updated_by``. Filled only by
    # ``GET /cards/{id}``; list rows resolve names through the client's user map.
    created_by_name: Annotated[str, documented_length(200)] | None = None
    updated_by_name: Annotated[str, documented_length(200)] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # When the card's custom logo was last written, or None when it has none —
    # or when its type has logos switched off, so the client needs no rule of
    # its own to fall back to the type icon. Doubles as the image URL's
    # cache-buster.
    logo_updated_at: datetime | None = None
    tags: list[TagRef] = []
    stakeholders: list[StakeholderRef] = []
    # The phases an installed, licensed extension maintains — ``None`` unless
    # that claim is in force (``lifecycle_gate.lock_payload``).
    lifecycle_maintained: LifecycleMaintainedRef | None = None

    model_config = {"from_attributes": True}


class CardListResponse(BaseModel):
    items: list[CardResponse]
    total: OutputCount
    page: Annotated[int, output_range(1, MAX_PAGE)]
    page_size: Annotated[int, output_range(1, 10_000)]
    # Only in `ids=` mode: requested ids that exist but are hidden from the
    # caller by a card-type View deny. Lets a caller that already holds the id
    # (a diagram cell) tell "hidden from me" from "deleted" — without it the
    # diagram editor would offer to remove every hidden card from the canvas.
    withheld_ids: list[SerializedUUID] = []


class CardRelationSummaryEntry(BaseModel):
    """One row of the relation-summary endpoint — counts neighbours per
    relation-type / direction so the diagram editor can render LeanIX-style
    Show Dependency / Drill-Down / Roll-Up submenus with live counts."""

    relation_type_key: str
    label: str
    direction: str  # "outgoing" or "incoming"
    peer_type_key: Annotated[str, documented_length(100)] | None = None
    count: OutputCount


class CardRelationSummaryHierarchy(BaseModel):
    """Hierarchy snapshot returned alongside relation counts so the diagram
    editor can enable/disable the Drill-Down + Roll-Up menu sections without
    a second fetch."""

    children_count: OutputCount
    parent_id: SerializedUUID | None = None
    parent_name: Annotated[str, documented_length(500)] | None = None
    parent_type: Annotated[str, documented_length(100)] | None = None
    # This card's own label for its link to that parent (#1100).
    parent_label: Annotated[str, documented_length(100)] | None = None


class CardRelationSummaryResponse(BaseModel):
    by_type: list[CardRelationSummaryEntry]
    hierarchy: CardRelationSummaryHierarchy


class DescendantRelationSummaryEntry(BaseModel):
    """One row of the descendant-relation summary — how many *additional*
    distinct cards are reachable through this card's descendants for a given
    relation type.

    Powers the "+N in sub-items" chip on the Relations section. The count
    excludes peers the card is already directly related to, so the chip only
    ever advertises rows the user cannot already see in the list above it.
    """

    relation_type_key: str
    # The card's side of the type. A self-referencing type yields two entries,
    # one per side — the Relations section renders it as two groups.
    direction: Literal["outgoing", "incoming"]
    count: OutputCount


class DescendantRelationVia(BaseModel):
    """The descendant that actually owns the relation — the provenance chip."""

    id: SerializedUUID
    name: Annotated[str, documented_length(500)]
    type: Annotated[str, documented_length(100)]


class DescendantRelationRow(BaseModel):
    """One rolled-up peer card, deduped across every descendant that links it."""

    id: SerializedUUID
    name: Annotated[str, documented_length(500)]
    type: Annotated[str, documented_length(100)]
    subtype: Annotated[str, documented_length(100)] | None = None
    lifecycle: dict[str, str] = Field(default_factory=dict)
    via: list[DescendantRelationVia]


class DescendantRelationsResponse(BaseModel):
    rows: list[DescendantRelationRow]
    total: OutputCount
    # Distinct sub-items contributing across the WHOLE result set, not just the
    # current page — it powers the "N cards · via M sub-items" header, which
    # would be misleading if it only counted the visible rows.
    via_total: OutputCount = 0


class MissingStakeholderRole(BaseModel):
    key: str
    label: str
    translations: dict = Field(default_factory=dict)


class DataQualityFactor(BaseModel):
    """One slot of a card's data-quality score (#1334).

    Metamodel only: a relation factor names its relation type and the other
    end's card *type*, never another card.
    """

    kind: Literal[
        "field", "description", "lifecycle", "subtype", "relation", "tag_group", "stakeholders"
    ]
    # Field key, relation type key, tag group id, or the bucket name.
    key: str
    weight: float
    filled: bool
    # The score the card would reach with this slot filled too (unmet only).
    score_if_filled: float | None = None
    # How many points filling this slot adds to the score (unmet only).
    gain: float | None = None
    section: str | None = None
    side: Literal["source", "target"] | None = None
    other_type_key: str | None = None
    label: str | None = None
    name: str | None = None
    missing_stakeholder_roles: list[MissingStakeholderRole] | None = None


class DataQualityBreakdown(BaseModel):
    """Why a card scores what it scores, factor by factor (#1334)."""

    score: float
    # The weighted ratio before the mandatory-field gate pins it to 0.
    ungated_score: float
    total_weight: float
    filled_weight: float
    # Keys of the empty required fields that hold the score at 0.
    blocked_by_required: list[str]
    factors: list[DataQualityFactor]
    # Approval requirements independent of the weighted score.
    blocked_by_required_builtins: list[str] = Field(default_factory=list)
    blocked_by_required_roles: list[MissingStakeholderRole] = Field(default_factory=list)


class ApprovalMissingRelation(BaseModel):
    """A mandatory relation side the card does not hold (metamodel keys only)."""

    key: str
    label: str
    side: Literal["source", "target"]
    other_type_key: Annotated[str, documented_length(100)]


class ApprovalMissingTagGroup(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(200)]


class ApprovalMissingField(BaseModel):
    """Something a card must have that it lacks (the scorer's definition), by
    ``kind`` (#1527): a visible required field that is empty (``field``), an
    empty mandatory built-in attribute (``builtin``: key ``description``,
    ``lifecycle`` or ``subtype``, English label), or a required stakeholder
    role nobody holds (``stakeholder_role``: the role key, its English label
    and its stored metamodel ``translations``, ``{"label": {locale: text},
    ...}``, so a client names it without the role list)."""

    key: str
    label: str
    section: str | None = None
    kind: Literal["field", "builtin", "stakeholder_role"] = "field"
    translations: dict | None = None


class ApprovalScoreShortfall(BaseModel):
    """The card's displayed score is below its type's approval minimum."""

    score: Annotated[int, output_range(0, 100)]
    minimum: Annotated[int, output_range(1, 100)]


class ApprovalBlockers(BaseModel):
    """What stops a card being approved (discussion #1494). All four keys are
    always present; nothing blocks when every list is empty and
    ``data_quality`` is null."""

    missing_relations: list[ApprovalMissingRelation] = Field(default_factory=list)
    missing_tag_groups: list[ApprovalMissingTagGroup] = Field(default_factory=list)
    missing_required_fields: list[ApprovalMissingField] = Field(default_factory=list)
    data_quality: ApprovalScoreShortfall | None = None


class ApprovalReadiness(BaseModel):
    """``GET /cards/{id}/approval-readiness``: whether the gate would let the
    card be approved now. Says nothing about the caller's permission."""

    can_approve: bool
    # ``approval_blocked_mandatory_missing`` / ``approval_blocked_policy``; null
    # when nothing blocks.
    code: str | None = None
    blockers: ApprovalBlockers


class CardTypeCount(BaseModel):
    type: Annotated[str, documented_length(100)]
    count: OutputCount


class CardCountsResponse(BaseModel):
    by_type: list[CardTypeCount]
    total: OutputCount


ChildStrategy = Literal["cascade", "disconnect", "reparent"]


class CardArchiveRequest(BaseModel):
    child_strategy: ChildStrategy | None = None
    related_card_ids: list[UUIDString] = Field(default_factory=list, max_length=200)
    cascade_all_related: bool = False


class CardDeleteRequest(CardArchiveRequest):
    pass


class ArchiveImpactCardRef(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]
    type: Annotated[str, documented_length(100)]
    subtype: Annotated[str, documented_length(100)] | None = None


class ArchiveImpactChild(ArchiveImpactCardRef):
    descendants_count: OutputCount = 0
    approval_status: Annotated[str, documented_length(20)] = "DRAFT"


class ArchiveImpactRelatedCard(ArchiveImpactCardRef):
    relation_id: SerializedUUID
    relation_type_key: str
    relation_label: str
    direction: Literal["outgoing", "incoming"]


class ArchiveImpactResponse(BaseModel):
    child_count: OutputCount
    descendant_count: OutputCount
    approved_descendant_count: OutputCount
    grandparent: ArchiveImpactCardRef | None = None
    children: list[ArchiveImpactChild]
    related_cards: list[ArchiveImpactRelatedCard]


class CardArchiveResponse(BaseModel):
    primary: CardResponse
    affected_children_ids: list[SerializedUUID]
    affected_related_card_ids: list[SerializedUUID]


class CardDeleteResponse(BaseModel):
    deleted_card_ids: list[SerializedUUID]
    affected_children_ids: list[SerializedUUID]
    affected_related_card_ids: list[SerializedUUID]


class CardBulkArchiveRequest(BaseModel):
    card_ids: list[UUIDString] = Field(..., min_length=1, max_length=10000)
    child_strategy: ChildStrategy | None = None
    cascade_all_related: bool = False
    # Free-text audit note recorded on each card.archived event (used by the
    # MCP archive_cards tool; previously accepted-and-dropped — see #802 audit).
    reason: str | None = Field(default=None, max_length=2000)


CardBulkSkipReason = Literal["already_archived", "not_found"]


class CardBulkSkippedEntry(BaseModel):
    card_id: SerializedUUID
    reason: CardBulkSkipReason


class CardBulkArchiveResponse(BaseModel):
    requested: Annotated[int, output_range(1, 10_000)]
    archived_card_ids: list[SerializedUUID]
    cascaded_card_ids: list[SerializedUUID]
    skipped: list[CardBulkSkippedEntry]


CardBulkDeleteSkipReason = Literal["not_found"]


class CardBulkDeleteSkippedEntry(BaseModel):
    card_id: SerializedUUID
    reason: CardBulkDeleteSkipReason


class CardBulkDeleteRequest(BaseModel):
    card_ids: list[UUIDString] = Field(..., min_length=1, max_length=10000)
    child_strategy: ChildStrategy | None = None
    cascade_all_related: bool = False


class CardBulkDeleteResponse(BaseModel):
    requested: Annotated[int, output_range(1, 10_000)]
    deleted_card_ids: list[SerializedUUID]
    cascaded_card_ids: list[SerializedUUID]
    skipped: list[CardBulkDeleteSkippedEntry]


CardBulkRestoreSkipReason = Literal["already_active", "not_found"]


class CardBulkRestoreSkippedEntry(BaseModel):
    card_id: SerializedUUID
    reason: CardBulkRestoreSkipReason


class CardBulkRestoreRequest(BaseModel):
    card_ids: list[UUIDString] = Field(..., min_length=1, max_length=10000)


class CardBulkRestoreResponse(BaseModel):
    requested: Annotated[int, output_range(1, 10_000)]
    restored_card_ids: list[SerializedUUID]
    skipped: list[CardBulkRestoreSkippedEntry]


class RestoreImpactPassenger(ArchiveImpactCardRef):
    role: Literal["child", "related"]


class RestoreImpactResponse(BaseModel):
    passengers: list[RestoreImpactPassenger]


class CardRestoreRequest(BaseModel):
    also_restore_card_ids: list[UUIDString] = Field(default_factory=list, max_length=200)


class CardRestoreResponse(BaseModel):
    primary: CardResponse
    restored_passenger_ids: list[SerializedUUID]


# ----------------------------------------------------------------------------
# Spreadsheet bulk-import schemas.
#
# Used by `POST /cards/bulk-create` and `POST /cards/resolve-refs`. Parents
# can be expressed either by UUID (legacy / same-instance round-trips) or
# by `(parent_path[], parent_name)` so the server resolves names → ids in
# one transaction. The same `(parent_path[], parent_name)` shape is reused
# for relation source/target refs.
# ----------------------------------------------------------------------------


BulkApprovalStatus = Literal["DRAFT", "APPROVED", "BROKEN", "REJECTED"]


class CardBulkCreateItem(BaseModel):
    """One row of a bulk-create request. Mirrors `CardCreate` plus an
    optional parent reference + a stable `row_index` so the caller can
    pair the response back to its spreadsheet row.

    Either `parent_id` (UUID) or `parent_ref` may be supplied — never both.
    Server-side topological sort handles parents that are themselves rows
    in the same request (referenced by `parent_ref` and the row's own
    `(parent_path, name)` identity).
    """

    row_index: ImportInteger
    type: Annotated[str, documented_length(100)]
    subtype: Annotated[str, documented_length(100)] | None = None
    name: Annotated[str, documented_length(500)]
    description: str | None = None
    parent_id: UUIDBulkItem | None = None
    parent_path: list[str] | None = None
    parent_name: str | None = None
    parent_label: Annotated[str, documented_length(100)] | None = None
    lifecycle: dict | None = None
    attributes: dict | None = None
    external_id: Annotated[str, documented_length(500)] | None = None
    alias: Annotated[str, documented_length(500)] | None = None
    # Any non-draft status needs approval rights for the type and subtype.
    # APPROVED must also pass the approval gate; otherwise the card is created
    # as DRAFT and its result says why (`approval_blocked`).
    approval_status: BulkApprovalStatus | None = None

    @field_validator("approval_status", mode="before")
    @classmethod
    def normalise_approval_status(cls, v: object) -> object:
        """Case-insensitive; an empty cell means no status asked for."""
        if isinstance(v, str):
            v = v.strip().upper()
            return v or None
        return v

    @field_validator("lifecycle")
    @classmethod
    def validate_lifecycle(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "lifecycle")

    @field_validator("attributes")
    @classmethod
    def validate_attributes(cls, v: dict | None) -> dict | None:
        return _validate_jsonb_dict(v, "attributes")


class CardBulkCreateRequest(BaseModel):
    cards: list[CardBulkCreateItem] = Field(..., min_length=1, max_length=2000)
    # When true, run every validator and resolver exactly as a real create,
    # then roll the transaction back instead of committing. Side-effect
    # emitters (event_bus, downstream sync) are also skipped. Used by the
    # MCP server's `create_cards_bulk` tool to surface a preview before the
    # agent confirms the write.
    dry_run: bool = False


class CardBulkApprovalBlocked(ApprovalBlockers):
    """Why a created card was stored as DRAFT instead of the status asked for:
    ``approval_permission_missing`` (no approval permission for this row, the
    four blocker keys empty) or an approval-gate code with its blockers."""

    requested: BulkApprovalStatus
    code: str


class CardBulkCreateResult(BaseModel):
    """Per-row outcome. `id` is set on success, `error` on failure.

    On a created row `approval_status` is the status the card was stored with
    and `approval_blocked` is set when that is not the one requested."""

    row_index: OutputImportInteger
    status: Literal["created", "failed"]
    id: SerializedUUID | None = None
    error: str | None = None
    approval_status: Annotated[str, documented_length(20)] | None = None
    approval_blocked: CardBulkApprovalBlocked | None = None


class CardBulkCreateResponse(BaseModel):
    results: list[CardBulkCreateResult]
    created: Annotated[int, output_range(0, 2_000)]
    failed: Annotated[int, output_range(0, 2_000)]
    dry_run: bool = False
    # Created rows stored as DRAFT although another status was requested.
    approval_downgraded: Annotated[int, output_range(0, 2_000)] = 0


class CardRefInput(BaseModel):
    """One ref to resolve, with `row` / `column` echoed back so the caller
    can pin the result to the originating spreadsheet cell.

    `ref` is the user-typed string (`"NexaCore ERP"` or
    `"Sales / Customer Mgmt / CRM"`, using the same escape rules as
    `parent_path`). `type` is the expected card type for the lookup —
    inferred by the importer from the relation type's `target_type_key`
    (for relation cells) or from the row's own `type` column (for parent
    refs).
    """

    row: ImportInteger
    column: str
    type: str
    ref: str


class CardRefCandidate(BaseModel):
    id: SerializedUUID
    path: str  # human-readable `parent_path / name` for the disambig hint


class CardRefResolveResult(BaseModel):
    row: OutputImportInteger
    column: str
    status: Literal["resolved", "ambiguous", "missing"]
    id: SerializedUUID | None = None
    candidates: list[CardRefCandidate] | None = None


class CardRefResolveRequest(BaseModel):
    refs: list[CardRefInput] = Field(..., max_length=5000)


class CardRefResolveResponse(BaseModel):
    results: list[CardRefResolveResult]


class CardQueryMatchesRequest(BaseModel):
    """``POST /cards/query/matches``: the cards behind a match, per row."""

    query: dict[str, Any] = Field(
        ...,
        description=(
            "The card query, in the grammar of `GET /cards?query=` (a plain query, "
            "`all_of` or `any_of`)."
        ),
    )
    nodes: list[Annotated[str, Field(max_length=MAX_KEY_CHARS)]] = Field(
        ...,
        min_length=1,
        max_length=MAX_NODES,
        description=(
            "Node keys `<line>:<hop path>`: the zero-based line among every line of "
            "the query in document order, then the dot-joined zero-based indices into "
            "`related` from the line's first card down to the node (`0:0`, `0:0.1`, "
            "`2:0`). The first card of a line, a negated hop and a hop below one "
            "have no key (400 `unknown_node`)."
        ),
    )
    ids: list[uuid.UUID] = Field(
        ...,
        min_length=1,
        max_length=MAX_IDS,
        description="The rows (cards the query lists) to answer for.",
    )


class CardQueryMatchCard(BaseModel):
    id: SerializedUUID
    name: Annotated[str, documented_length(500)]


class CardQueryMatchCell(BaseModel):
    cards: list[CardQueryMatchCard]
    more: bool = Field(description="True when cards past the first 100 exist.")


class CardQueryMatchesResponse(BaseModel):
    rows: dict[str, dict[str, CardQueryMatchCell]] = Field(
        description=(
            "`{row card id: {node key: cell}}`; only non-empty cells, and a row "
            "with none is absent."
        )
    )


class EffectiveCardPermissions(BaseModel):
    can_view: bool
    can_edit: bool
    can_archive: bool
    can_delete: bool
    can_approval_status: bool
    can_manage_stakeholders: bool
    can_manage_relations: bool
    can_manage_documents: bool
    can_manage_comments: bool
    can_create_comments: bool
    can_bpm_edit: bool
    can_bpm_manage_drafts: bool
    can_bpm_approve: bool
    can_bpm_withdraw: bool
    can_manage_adr_links: bool
    can_manage_diagram_links: bool
    can_view_costs: bool
    can_view_licenses: bool
    can_edit_costs: bool
    can_self_observe: bool


class InheritedPermissionHolder(BaseModel):
    id: uuid.UUID
    display_name: Annotated[str, documented_length(200)]


class InheritedPermissionPosition(BaseModel):
    id: uuid.UUID
    name: Annotated[str, documented_length(500)]


class InheritedStakeholderRole(BaseModel):
    role_key: Annotated[str, documented_length(50)]
    source_kind: Literal["visible", "generic"]
    holder: InheritedPermissionHolder | None = None
    path: list[InheritedPermissionPosition] | None = None


class CardPermissionsResponse(BaseModel):
    app_level: dict[str, bool]
    stakeholder_roles: list[str]
    card_level: dict[str, bool]
    type_overrides: dict[str, Any]
    effective: EffectiveCardPermissions
    inherited_stakeholder_roles: list[InheritedStakeholderRole] | None = None
