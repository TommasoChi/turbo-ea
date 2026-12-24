"""The gateway: the one path through which the rules engine reads and writes
cards, relations, stakeholders, to-dos, risks and decisions.

* **Reads** each open a short session and close it before returning. The
  gateway is a system reader, not a person: it sees every active card of a
  visible type, and ``search_cards(scope=...)`` narrows that to what a person
  may read (a test run for someone).
* **Writes** run inside :func:`batch`, each in its own short session, through
  the same services the REST routes use, so validation and side effects are the
  ones a person gets. A rule writes as ``WriteActor(user_id=None,
  display_name="Automation: <rule>")`` with origin ``automation``; its events
  carry the rule, and one run is one row in the Audit Log.
* A refusal by the write path is raised as :class:`Refused`.
* Notifications are collected during the write and delivered once its session
  has committed and closed, one batch per type: no session is held across an
  SMTP round-trip.
* The fire key holds a card id, and a to-do, a risk or a decision is shown to
  people who may not read that card. Only ``episodes.short_ref(key)`` is stored.

``dry_run`` runs the real path's checks and rolls back: a dry run is refused wherever
the real run is, with the same ``Refused.code``, and writes, publishes and notifies nothing.
Card, relation, tag and decision writes run their service in a savepoint that is rolled
back (the decision with ``publish=False``, as its event would reach live subscribers). The
stakeholder, to-do and risk writes publish an event of their own, so they run only the
read-only checks and return a preview: no id and no reference (empty), and for
``update_risk`` the risk as it would then read. A dry run never needs an open batch.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Collection, Sequence
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.database import async_session
from app.models.architecture_decision import ArchitectureDecision
from app.models.architecture_decision_card import ArchitectureDecisionCard
from app.models.card import Card
from app.models.card_type import CardType
from app.models.mutation_batch import MutationBatch
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.models.risk import Risk
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.models.tag import Tag, TagGroup
from app.models.todo import Todo
from app.models.user import User
from app.services import (
    adr_service,
    card_lifecycle,
    card_write_service,
    mutation_batch_service,
    notification_service,
    risk_service,
    stakeholder_service,
    survey_service,
    tag_service,
    todo_service,
)
from app.services.automations import episodes
from app.services.bo_relationship_constants import APPLICATION_RELATION, OWNERSHIP_KEY
from app.services.card_costs import DERIVED_KEY
from app.services.card_flags import eol_type_keys
from app.services.card_read_scope import CardReadScope, card_detail_readable_ids
from app.services.card_write_service import WriteActor
from app.services.cost_field_filter import cost_field_keys_for_card_type
from app.services.eol_custom_service import load_custom_cycles
from app.services.eol_service import resolve_eol_statuses
from app.services.event_bus import request_automation, request_batch_id, request_origin
from app.services.lifecycle import lifecycle_in_effect_sql, normalize_relation_lifecycle
from app.services.organization_chart import require_organization_admin_role
from app.services.permission_service import PermissionService

logger = logging.getLogger("app.services.automations")

ORIGIN = "automation"

MAX_PAGE_SIZE = 100
MAX_TODO_LINK_LENGTH = 500  # Todo.link is String(500)

UPDATABLE_CARD_FIELDS = frozenset(
    {
        "name",
        "description",
        "subtype",
        "parent_id",
        "parent_label",
        "lifecycle",
        "attributes",
        "alias",
    }
)


class Refused(Exception):  # noqa: N818 - the name the engine and its actions use
    """The write path refused a change: ``code`` is for the program, ``message``
    for the person reading the activity."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ── Wire shapes ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CardData:
    id: str
    type: str
    subtype: str | None
    name: str
    description: str | None
    parent_id: str | None
    parent_label: str | None
    status: str
    approval_status: str
    reference: str | None
    alias: str | None
    lifecycle: dict[str, Any]
    attributes: dict[str, Any]
    data_quality: float
    created_at: str | None
    updated_at: str | None
    lifecycle_maintained: dict[str, Any] | None = None


@dataclass(frozen=True)
class CardPage:
    items: tuple[CardData, ...]
    total: int
    page: int
    page_size: int


@dataclass(frozen=True)
class RelationData:
    id: str
    type: str
    source_id: str
    target_id: str
    attributes: dict[str, Any]
    description: str | None
    created_at: str | None
    lifecycle: dict[str, Any]


@dataclass(frozen=True)
class StakeholderData:
    card_id: str
    user_id: str
    role: str


@dataclass(frozen=True)
class EolData:
    card_id: str
    status: str
    source: str
    eol_product: str | None
    eol_cycle: str | None
    eol_date: str | None
    support_date: str | None
    latest: str | None


@dataclass(frozen=True)
class SurveyData:
    id: str
    name: str
    target_type: str
    sent_at: datetime
    requests: int
    answered: int
    people: int


@dataclass(frozen=True)
class SurveySent:
    #: ``None`` when nothing was sent, and for a test run.
    survey_id: str | None
    cards: int
    people: int
    requests: int


@dataclass(frozen=True)
class UserData:
    id: str
    display_name: str
    email: str
    is_active: bool


@dataclass(frozen=True)
class TodoData:
    id: str
    card_id: str | None
    description: str
    status: str
    assigned_to: str | None
    due_date: str | None
    link: str | None
    external_ref: str | None


@dataclass(frozen=True)
class RiskData:
    id: str
    reference: str
    title: str
    description: str
    category: str
    status: str
    source_type: str
    source_ref: str | None
    initial_probability: str
    initial_impact: str
    initial_level: str
    owner_id: str | None
    target_resolution_date: str | None
    linked_card_ids: tuple[str, ...]


@dataclass(frozen=True)
class DecisionData:
    id: str
    reference_number: str
    title: str
    status: str
    revision_number: int
    linked_card_ids: tuple[str, ...]
    attributes: dict[str, Any]


@dataclass(frozen=True)
class BatchHandle:
    id: str
    label: str


@dataclass
class _ActiveBatch:
    rule_id: str
    rule_name: str
    writes: int = 0


_active_batch: ContextVar[_ActiveBatch | None] = ContextVar("automation_batch", default=None)


def _card_data(card: Card) -> CardData:
    return CardData(
        id=str(card.id),
        type=card.type,
        subtype=card.subtype,
        name=card.name,
        description=card.description,
        parent_id=str(card.parent_id) if card.parent_id else None,
        parent_label=card.parent_label,
        status=card.status,
        approval_status=card.approval_status,
        reference=card.reference,
        alias=card.alias,
        lifecycle=dict(card.lifecycle or {}),
        attributes=dict(card.attributes or {}),
        data_quality=card.data_quality,
        created_at=card.created_at.isoformat() if card.created_at else None,
        updated_at=card.updated_at.isoformat() if card.updated_at else None,
        lifecycle_maintained=(
            dict(card.lifecycle_maintained) if card.lifecycle_maintained else None
        ),
    )


def _relation_data(rel: Relation) -> RelationData:
    attributes = dict(rel.attributes or {})
    if rel.type == APPLICATION_RELATION:
        attributes.pop(OWNERSHIP_KEY, None)
    return RelationData(
        id=str(rel.id),
        type=rel.type,
        source_id=str(rel.source_id),
        target_id=str(rel.target_id),
        attributes=attributes,
        description=rel.description,
        created_at=rel.created_at.isoformat() if rel.created_at else None,
        lifecycle=dict(rel.lifecycle or {}),
    )


def _todo_data(todo: Todo) -> TodoData:
    return TodoData(
        id=str(todo.id),
        card_id=str(todo.card_id) if todo.card_id else None,
        description=todo.description,
        status=todo.status,
        assigned_to=str(todo.assigned_to) if todo.assigned_to else None,
        due_date=todo.due_date.isoformat() if todo.due_date else None,
        link=todo.link,
        external_ref=todo.external_ref,
    )


def _risk_data(risk: Risk, linked: Sequence[uuid.UUID]) -> RiskData:
    return RiskData(
        id=str(risk.id),
        reference=risk.reference,
        title=risk.title,
        description=risk.description or "",
        category=risk.category,
        status=risk.status,
        source_type=risk.source_type,
        source_ref=risk.source_ref,
        initial_probability=risk.initial_probability,
        initial_impact=risk.initial_impact,
        initial_level=risk.initial_level,
        owner_id=str(risk.owner_id) if risk.owner_id else None,
        target_resolution_date=(
            risk.target_resolution_date.isoformat() if risk.target_resolution_date else None
        ),
        linked_card_ids=tuple(str(c) for c in linked),
    )


def _decision_data(adr: ArchitectureDecision, linked: Sequence[uuid.UUID]) -> DecisionData:
    return DecisionData(
        id=str(adr.id),
        reference_number=adr.reference_number,
        title=adr.title,
        status=adr.status,
        revision_number=int(adr.revision_number or 1),
        linked_card_ids=tuple(str(c) for c in linked),
        attributes=dict(adr.attributes or {}),
    )


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError):
        return None


def _required_uuid(value: Any, what: str) -> uuid.UUID:
    parsed = _uuid(value)
    if parsed is None:
        raise Refused("invalid_id", f"Invalid {what}: {value!r}")
    return parsed


def _hidden_types():
    return select(CardType.key).where(CardType.is_hidden.is_(True))


# ── Reads ────────────────────────────────────────────────────────────────


async def card_types_in(db: AsyncSession) -> list[dict]:
    """The card types a rule may name, read in the caller's session (the demo seeder's)."""
    rows = (
        (
            await db.execute(
                select(CardType)
                .where(CardType.is_hidden.is_(False))
                .order_by(CardType.sort_order.asc(), CardType.key.asc())
            )
        )
        .scalars()
        .all()
    )
    roles = await stakeholder_service.roles_by_type(db)
    return [
        {
            "key": ct.key,
            "label": ct.label,
            "category": ct.category,
            "has_hierarchy": ct.has_hierarchy,
            "built_in": ct.built_in,
            "subtypes": list(ct.subtypes or []),
            "fields_schema": list(ct.fields_schema or []),
            "cost_fields": sorted(cost_field_keys_for_card_type(ct) | {DERIVED_KEY}),
            "stakeholder_roles": [
                {"key": r["key"], "label": r["label"]} for r in roles.get(ct.key, [])
            ],
        }
        for ct in rows
    ]


async def card_types() -> list[dict]:
    async with async_session() as db:
        return await card_types_in(db)


async def relation_types_in(db: AsyncSession) -> list[dict]:
    rows = (
        (
            await db.execute(
                select(RelationType)
                .where(RelationType.is_hidden.is_(False))
                .order_by(RelationType.sort_order.asc(), RelationType.key.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "key": rt.key,
            "label": rt.label,
            "reverse_label": rt.reverse_label,
            "source_type_key": rt.source_type_key,
            "target_type_key": rt.target_type_key,
            "cardinality": rt.cardinality,
            "attributes_schema": list(rt.attributes_schema or []),
            "lifecycle_enabled": bool(rt.lifecycle_enabled),
        }
        for rt in rows
    ]


async def relation_types() -> list[dict]:
    async with async_session() as db:
        return await relation_types_in(db)


async def tag_groups() -> list[dict]:
    async with async_session() as db:
        groups = (await db.execute(select(TagGroup).order_by(TagGroup.name.asc()))).scalars().all()
        tags = (
            (
                await db.execute(
                    select(Tag).order_by(Tag.tag_group_id, Tag.sort_order.asc(), Tag.name)
                )
            )
            .scalars()
            .all()
        )
        by_group: dict[uuid.UUID, list[dict]] = {}
        for tag in tags:
            by_group.setdefault(tag.tag_group_id, []).append(
                {"id": str(tag.id), "name": tag.name, "color": tag.color}
            )
        return [
            {
                "id": str(g.id),
                "name": g.name,
                "mode": g.mode,
                "mandatory": bool(g.mandatory),
                "restrict_to_types": list(g.restrict_to_types or []),
                "tags": by_group.get(g.id, []),
            }
            for g in groups
        ]


async def get_card(card_id: str) -> CardData | None:
    cid = _uuid(card_id)
    if cid is None:
        return None
    async with async_session() as db:
        card = (await db.execute(select(Card).where(Card.id == cid))).scalar_one_or_none()
        return _card_data(card) if card else None


async def get_cards(
    ids: Sequence[str], *, include_archived: bool = False, scope: CardReadScope | None = None
) -> list[CardData]:
    """The cards among ``ids`` a rule may see; ``scope`` narrows them to what a person may read."""
    wanted = [c for c in (_uuid(i) for i in ids) if c is not None]
    if not wanted:
        return []
    q = select(Card).where(Card.id.in_(wanted), Card.type.not_in(_hidden_types()))
    if not include_archived:
        q = q.where(Card.status == "ACTIVE")
    if scope is not None:
        q = q.where(*scope.where(Card, mode="module"))
    async with async_session() as db:
        rows = (await db.execute(q.order_by(Card.name.asc(), Card.id.asc()))).scalars().all()
        return [_card_data(c) for c in rows]


async def search_cards(
    card_type: str,
    *,
    page: int,
    page_size: int,
    scope: CardReadScope | None = None,
    after: tuple[str, str] | None = None,
) -> CardPage:
    """Active cards of ``card_type``, by name then id. A hidden type has none.
    ``scope`` narrows the page and the total to what a person may read. ``after`` is the
    ``(name, id)`` of the last card of the previous page: the page then starts behind it
    (``page`` is ignored), so a caller whose own writes archive or rename cards never skips
    one, as an offset would. ``total`` still counts every match."""
    page = max(1, int(page))
    page_size = min(MAX_PAGE_SIZE, max(1, int(page_size)))
    where = [Card.type == card_type, Card.status == "ACTIVE", Card.type.not_in(_hidden_types())]
    if scope is not None:
        where.extend(scope.where(Card, mode="module"))
    page_query = select(Card).where(*where).order_by(Card.name.asc(), Card.id.asc())
    after_id = _uuid(after[1]) if after else None
    if after and after_id is not None:
        page_query = page_query.where(tuple_(Card.name, Card.id) > (after[0], after_id))
    else:
        page_query = page_query.offset((page - 1) * page_size)
    async with async_session() as db:
        total = (await db.execute(select(func.count(Card.id)).where(*where))).scalar() or 0
        rows = (await db.execute(page_query.limit(page_size))).scalars().all()
        return CardPage(
            items=tuple(_card_data(c) for c in rows),
            total=int(total),
            page=page,
            page_size=page_size,
        )


async def get_relations(card_id: str) -> list[RelationData]:
    """Relations touching the card that are in effect today; a relation to an
    archived card is left out, as in ``GET /relations``."""
    cid = _uuid(card_id)
    if cid is None:
        return []
    src, tgt = aliased(Card), aliased(Card)
    q = (
        select(Relation)
        .join(src, Relation.source_id == src.id)
        .join(tgt, Relation.target_id == tgt.id)
        .where(or_(Relation.source_id == cid, Relation.target_id == cid))
        .where(src.status != "ARCHIVED", tgt.status != "ARCHIVED")
        .where(lifecycle_in_effect_sql(Relation))
        .order_by(Relation.type.asc(), Relation.id.asc())
    )
    async with async_session() as db:
        return [_relation_data(r) for r in (await db.execute(q)).scalars().all()]


async def get_stakeholders_for(card_ids: Sequence[str]) -> list[StakeholderData]:
    wanted = [c for c in (_uuid(i) for i in card_ids) if c is not None]
    if not wanted:
        return []
    q = (
        select(Stakeholder)
        .join(Card, Stakeholder.card_id == Card.id)
        .where(Stakeholder.card_id.in_(wanted))
        .where(Card.type.not_in(_hidden_types()), Card.status != "ARCHIVED")
        .order_by(Stakeholder.card_id.asc(), Stakeholder.created_at.asc(), Stakeholder.id.asc())
    )
    async with async_session() as db:
        return [
            StakeholderData(str(r.card_id), str(r.user_id), r.role)
            for r in (await db.execute(q)).scalars().all()
        ]


@dataclass(frozen=True)
class _EolSnapshot:
    """What ``resolve_eol_statuses`` reads off a card, copied out of the session
    so the outbound fetch runs with no connection checked out."""

    id: uuid.UUID
    attributes: dict
    lifecycle: dict


async def get_eol_status(card_ids: Sequence[str]) -> dict[str, EolData]:
    wanted = [c for c in (_uuid(i) for i in card_ids) if c is not None]
    if not wanted:
        return {}
    async with async_session() as db:
        rows = (
            await db.execute(
                select(Card.id, Card.attributes, Card.lifecycle)
                .where(Card.id.in_(wanted), Card.type.not_in(_hidden_types()))
                .where(Card.status == "ACTIVE", Card.type.in_(await eol_type_keys(db)))
            )
        ).all()
        custom = await load_custom_cycles(
            db, {(r.attributes or {}).get("eol_product") for r in rows}
        )
    snapshots = [_EolSnapshot(r.id, r.attributes or {}, r.lifecycle or {}) for r in rows]
    resolved = await resolve_eol_statuses(snapshots, custom)
    return {
        cid: EolData(
            card_id=cid,
            status=str(entry.get("status") or "unknown"),
            source=str(entry.get("source") or "manual"),
            eol_product=entry.get("eol_product"),
            eol_cycle=entry.get("eol_cycle"),
            eol_date=entry.get("eol_date"),
            support_date=entry.get("support_date"),
            latest=entry.get("latest"),
        )
        for cid, entry in resolved.items()
    }


async def get_card_tags(card_id: str) -> list[str]:
    cid = _uuid(card_id)
    if cid is None:
        return []
    async with async_session() as db:
        return [str(t) for t in await tag_service.card_tag_ids(db, cid)]


async def get_user(user_id: str) -> UserData | None:
    uid = _uuid(user_id)
    if uid is None:
        return None
    async with async_session() as db:
        user = (await db.execute(select(User).where(User.id == uid))).scalar_one_or_none()
        if user is None:
            return None
        return UserData(str(user.id), user.display_name, user.email, bool(user.is_active))


async def existing_ids(
    db: AsyncSession, *, cards: Collection[str], users: Collection[str]
) -> tuple[set[str], set[str]]:
    """Which of the ids name a card or a user that exists, archived and inactive ones included."""

    async def present(column: Any, ids: Collection[str]) -> set[str]:
        parsed = [u for u in map(_uuid, ids) if u is not None]
        if not parsed:
            return set()
        return {str(i) for i in await db.scalars(select(column).where(column.in_(parsed)))}

    return await present(Card.id, cards), await present(User.id, users)


async def find_todo(fire_key: str) -> TodoData | None:
    ref = episodes.short_ref(fire_key)
    async with async_session() as db:
        todo = (
            await db.execute(
                select(Todo)
                .where(Todo.external_source == todo_service.AUTOMATION_SOURCE)
                .where(Todo.external_ref == ref)
                .order_by(Todo.created_at.asc(), Todo.id.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        return _todo_data(todo) if todo else None


async def find_risk_by_source_ref(fire_key: str) -> RiskData | None:
    ref = episodes.short_ref(fire_key)
    async with async_session() as db:
        risk = (
            await db.execute(
                select(Risk)
                .where(Risk.source_type == "automation", Risk.source_ref == ref)
                .order_by(Risk.created_at.asc(), Risk.id.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if risk is None:
            return None
        return _risk_data(risk, await risk_service.linked_card_ids(db, risk.id))


async def find_decision(fire_key: str) -> DecisionData | None:
    """The decision filed for this key. A revision or a duplicate of it is not
    the decision the rule filed."""
    ref = episodes.short_ref(fire_key)
    async with async_session() as db:
        adr = (
            await db.execute(
                select(ArchitectureDecision)
                .where(ArchitectureDecision.attributes["automation"]["ref"].as_string() == ref)
                .where(ArchitectureDecision.parent_id.is_(None))
                .order_by(ArchitectureDecision.created_at.asc(), ArchitectureDecision.id.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if adr is None:
            return None
        return _decision_data(adr, await _decision_cards(db, adr.id))


async def _decision_cards(db: AsyncSession, adr_id: uuid.UUID) -> list[uuid.UUID]:
    rows = await db.execute(
        select(ArchitectureDecisionCard.card_id)
        .where(ArchitectureDecisionCard.architecture_decision_id == adr_id)
        .order_by(ArchitectureDecisionCard.card_id.asc())
    )
    return list(rows.scalars().all())


# ── Batch and write plumbing ─────────────────────────────────────────────


@asynccontextmanager
async def batch(rule: dict, *, label: str) -> AsyncIterator[BatchHandle]:
    """One audited mutation batch for the writes made inside.

    The batch row is dropped on exit when nothing was written, so a run that
    found nothing to change leaves no Audit Log entry with a Rollback that
    would reverse nothing.
    """
    if _active_batch.get() is not None:
        raise RuntimeError("Automation batches cannot nest")
    state = _ActiveBatch(rule_id=str(rule["id"]), rule_name=str(rule["name"]))
    async with async_session() as db:
        row = await mutation_batch_service.create_batch(
            db, tool_name="automation", actor=None, origin=ORIGIN, dry_run=False
        )
        await db.commit()
        batch_id = row.id
    active_token = _active_batch.set(state)
    origin_token = request_origin.set(ORIGIN)
    batch_token = request_batch_id.set(batch_id)
    automation_token = request_automation.set(
        {"rule_id": state.rule_id, "rule_name": state.rule_name}
    )
    try:
        yield BatchHandle(id=str(batch_id), label=label)
    finally:
        request_automation.reset(automation_token)
        request_batch_id.reset(batch_token)
        request_origin.reset(origin_token)
        _active_batch.reset(active_token)
        await _close_batch(batch_id, state, label)


async def _close_batch(batch_id: uuid.UUID, state: _ActiveBatch, label: str) -> None:
    try:
        async with async_session() as db:
            row = await db.get(MutationBatch, batch_id)
            if row is None:
                return
            if state.writes == 0:
                await db.delete(row)
            else:
                await mutation_batch_service.commit_batch(
                    db,
                    row,
                    summary={
                        "rule_id": state.rule_id,
                        "rule_name": state.rule_name,
                        "label": label,
                        "writes": state.writes,
                    },
                )
            await db.commit()
    except Exception:  # noqa: BLE001 - closing the audit row must never mask the run's own error
        logger.exception("Could not close automation batch %s", batch_id)


def batch_writes() -> int:
    """How many writes the active batch really made so far; 0 outside a batch."""
    state = _active_batch.get()
    return state.writes if state else 0


#: What a test run's gateway calls found they would write: a dry run writes nothing and
#: opens no batch, so the count lives here.
_dry_writes: ContextVar[int] = ContextVar("automation_dry_writes", default=0)


def write_count(*, dry_run: bool) -> int:
    """Writes made so far: in the open batch for a real run, or the ones a test run
    found it would make. Callers compare two readings."""
    return _dry_writes.get() if dry_run else batch_writes()


def _wrote() -> None:
    state = _active_batch.get()
    if state is not None:
        state.writes += 1


def _record_write(dry_run: bool) -> None:
    if dry_run:
        _dry_writes.set(_dry_writes.get() + 1)
    else:
        _wrote()


def _actor() -> WriteActor:
    state = _active_batch.get()
    name = state.rule_name if state else ""
    return WriteActor(user_id=None, display_name=f"Automation: {name}")


def _todo_actor() -> todo_service.TodoActor:
    return todo_service.TodoActor(user_id=None, display_name=_actor().display_name)


def _check_card_type(card_type: str) -> None:
    require_organization_admin_role(None, card_type)


def _refusal(error: Exception) -> Refused:
    if isinstance(error, HTTPException):
        detail = error.detail
        if isinstance(detail, dict):
            code = str(detail.get("code") or detail.get("error") or f"http_{error.status_code}")
            return Refused(code, str(detail.get("message") or code))
        return Refused(f"http_{error.status_code}", str(detail))
    if isinstance(error, stakeholder_service.StakeholderWriteError):
        return Refused(error.code, str(error))
    if isinstance(error, todo_service.TodoError):
        return Refused("invalid", error.message)
    return Refused("invalid", str(error))


_REFUSALS = (
    HTTPException,
    todo_service.TodoError,
    stakeholder_service.StakeholderWriteError,
    tag_service.TagWriteError,
)


async def _deliver(pending: list[dict]) -> None:
    """Deliver the collected notifications, one batch per type. Called with no
    session open. A rule has no user: no actor."""
    by_type: dict[str, list[dict]] = {}
    for row in pending:
        recipient = dict(row)
        by_type.setdefault(recipient.pop("notif_type"), []).append(recipient)
    for notif_type, recipients in by_type.items():
        await notification_service.deliver_notification_batch(
            recipients, notif_type=notif_type, actor_id=None, require_card_read=True
        )


async def _write[T](
    op: Callable[[AsyncSession, list[dict]], Awaitable[T]], *, dry_run: bool = False
) -> T:
    """Run ``op`` in a fresh short session. A dry run is rolled back inside a
    savepoint; a real write needs an open :func:`batch` and commits."""
    pending: list[dict] = []
    if dry_run:
        async with async_session() as db:
            savepoint = await db.begin_nested()
            try:
                return await op(db, pending)
            except _REFUSALS as e:
                raise _refusal(e) from e
            finally:
                if savepoint.is_active:
                    await savepoint.rollback()
                db.expire_all()
    if _active_batch.get() is None:
        raise RuntimeError("An automation write needs an open batch")
    async with async_session() as db:
        try:
            result = await op(db, pending)
        except _REFUSALS as e:
            raise _refusal(e) from e
        await db.commit()
    await _deliver(pending)
    return result


async def _card(db: AsyncSession, card_id: uuid.UUID, *, for_update: bool = False) -> Card:
    """The card row, locked only when the caller merges into it; the shared write
    services take their own locks."""
    q = select(Card).where(Card.id == card_id)
    card = (await db.execute(q.with_for_update() if for_update else q)).scalar_one_or_none()
    if card is None:
        raise Refused("not_found", f"Card {card_id} not found")
    return card


# ── Rule notifications ───────────────────────────────────────────────────


async def _usable_account(db: AsyncSession, user_id: str) -> User | None:
    """The person as stored now; ``None`` when they are missing, inactive or expired."""
    user = await db.get(User, uuid.UUID(user_id), populate_existing=True)
    if user is None or not user.is_active:
        return None
    if user.access_expires_at is not None and user.access_expires_at < datetime.now(UTC):
        return None
    return user


async def readable_for(db: AsyncSession, user_id: str, card_ids: Sequence[str]) -> set[str] | None:
    """The cards among ``card_ids`` the person can open; ``None`` when they are missing,
    inactive or expired. Reads through ``db``, the delivery's own transaction."""
    user = await _usable_account(db, user_id)
    if user is None:
        return None
    ids = await card_detail_readable_ids(db, user, [uuid.UUID(i) for i in card_ids])
    return {str(i) for i in ids}


async def can_see_automations(db: AsyncSession, user_id: str) -> bool:
    user = await db.get(User, uuid.UUID(user_id))  # loaded by readable_for
    return user is not None and await PermissionService.check_permission(
        db, user, "automations.view"
    )


async def send_notices(recipients: list[dict], *, notif_type: str = "automation_notice") -> int:
    """Deliver rule notifications, with no session open. No ``require_card_read``: a summary
    names no card and would be dropped; the caller has checked with :func:`readable_for`."""
    rows = [
        {
            **r,
            "user_id": uuid.UUID(str(r["user_id"])),
            "card_id": uuid.UUID(str(r["card_id"])) if r.get("card_id") else None,
        }
        for r in recipients
    ]
    return await notification_service.deliver_notification_batch(
        rows, notif_type=notif_type, actor_id=None
    )


# ── Surveys ──────────────────────────────────────────────────────────────


async def active_surveys(limit: int) -> list[SurveyData]:
    """The active surveys, newest send first, with what each is still waiting for."""
    async with async_session() as db:
        surveys = list(
            await db.scalars(
                select(Survey)
                .where(Survey.status == "active", Survey.sent_at.is_not(None))
                .order_by(Survey.sent_at.desc(), Survey.id)
                .limit(limit)
            )
        )
        rows = await db.execute(
            select(
                SurveyResponse.survey_id,
                func.count(),
                func.count().filter(SurveyResponse.status != "pending"),
                func.count(SurveyResponse.user_id.distinct()),
            )
            .where(SurveyResponse.survey_id.in_([s.id for s in surveys]))
            .group_by(SurveyResponse.survey_id)
        )
        counts = {row[0]: (row[1], row[2], row[3]) for row in rows}
    return [
        SurveyData(str(s.id), s.name, s.target_type_key, s.sent_at, *counts.get(s.id, (0, 0, 0)))
        for s in surveys
        if s.sent_at is not None  # the query filters it; this narrows the type
    ]


async def open_requests(db: AsyncSession, response_ids: Sequence[str]) -> set[str]:
    """The requests among ``response_ids`` still waiting for an answer on an active survey."""
    ids = await db.scalars(
        select(SurveyResponse.id)
        .join(Survey)
        .where(
            SurveyResponse.id.in_([uuid.UUID(i) for i in response_ids]),
            SurveyResponse.status == "pending",
            Survey.status == "active",
        )
    )
    return {str(i) for i in ids}


async def can_manage_surveys(db: AsyncSession, user_id: str) -> bool:
    user = await _usable_account(db, user_id)
    return user is not None and await PermissionService.check_permission(db, user, "surveys.manage")


async def _check_survey(
    db: AsyncSession, card_type: str, roles: list[str], fields: list[dict]
) -> list[dict]:
    """The stored ``Survey.fields``; the metamodel may have changed since the rule was saved."""
    known = {r["key"] for r in await stakeholder_service.roles_for_type(db, card_type)}
    if set(roles) - known:
        raise Refused("role_unknown", "A role of the survey no longer exists")
    ct = await db.scalar(select(CardType).where(CardType.key == card_type))
    if {f["key"] for f in fields} & {*cost_field_keys_for_card_type(ct), DERIVED_KEY}:
        raise Refused("survey_field_is_cost", "A rule's survey cannot ask for a cost")
    try:
        return await survey_service.expand_fields(db, card_type, fields)
    except ValueError as e:
        raise Refused("survey_field_unknown", str(e)) from e


async def _readable_targets(db: AsyncSession, targets: list[dict]) -> list[dict]:
    """``targets`` with only the people who can open the card they are asked about."""
    asked: dict[str, list[str]] = {}
    for target in targets:
        for user in target["users"]:
            asked.setdefault(user["user_id"], []).append(target["card_id"])
    readable = {uid: await readable_for(db, uid, ids) or set() for uid, ids in asked.items()}
    kept = [
        {**t, "users": [u for u in t["users"] if t["card_id"] in readable[u["user_id"]]]}
        for t in targets
    ]
    return [t for t in kept if t["users"]]


async def send_survey(
    *,
    name: str,
    message: str,
    description: str,
    card_type: str,
    card_ids: Sequence[str],
    roles: list[str],
    fields: list[dict],
    settle: Callable[[AsyncSession, list[str]], Awaitable[None]] | None,
    dry_run: bool,
) -> SurveySent:
    """Survey the holders of ``roles`` on the cards. ``settle`` gets the cards considered,
    in the transaction that stores the survey."""
    recipients: list[dict] = []

    async def op(db: AsyncSession, pending: list[dict]) -> SurveySent:
        ids = [uuid.UUID(i) for i in card_ids]
        active = [
            str(i)
            for i in await db.scalars(
                select(Card.id).where(
                    Card.id.in_(ids),
                    Card.type == card_type,
                    Card.status == "ACTIVE",
                    Card.type.not_in(_hidden_types()),
                )
            )
        ]
        # The survey service reads an empty card list as every card of the type.
        if not active:
            return SurveySent(None, 0, 0, 0)
        survey = Survey(
            name=name,
            message=message,
            description=description,
            target_type_key=card_type,
            target_filters={"card_ids": active},
            target_roles=roles,
            fields=await _check_survey(db, card_type, roles, fields),
        )
        found, _ = await survey_service.resolve_targets(db, survey)
        targets = await _readable_targets(db, found)
        people = len({u["user_id"] for t in targets for u in t["users"]})
        requests = sum(len(t["users"]) for t in targets)
        cards = len(targets) if people else len(active)
        # Before activation, which publishes live events.
        if dry_run:
            return SurveySent(None, cards, people, requests)
        survey_id = None
        if people:
            db.add(survey)
            await db.flush()
            result = await survey_service.activate_survey(db, survey, targets, actor_id=None)
            recipients.extend(result.recipients)
            survey_id = str(survey.id)
            _wrote()
        if settle is not None:
            await settle(db, active)
        return SurveySent(survey_id, cards, people, requests)

    sent = await _write(op, dry_run=dry_run)
    if recipients:
        try:
            await send_notices(recipients, notif_type="survey_request")
        except Exception:  # noqa: BLE001 - the survey is committed; the requests are in My Surveys
            logger.exception("Survey %s: requests not notified", sent.survey_id)
    return sent


# ── Card writes ──────────────────────────────────────────────────────────


async def create_card(
    *,
    type: str,  # noqa: A002 - mirrors POST /cards
    name: str,
    subtype: str | None = None,
    description: str | None = None,
    parent_id: str | None = None,
    lifecycle: dict[str, Any] | None = None,
    attributes: dict[str, Any] | None = None,
    alias: str | None = None,
    dry_run: bool,
) -> CardData:
    parent = _required_uuid(parent_id, "parent_id") if parent_id else None

    async def op(db: AsyncSession, pending: list[dict]) -> CardData:
        card = await card_write_service.create_card(
            db,
            _actor(),
            type_key=type,
            name=name,
            subtype=subtype,
            description=description,
            parent_id=parent,
            lifecycle=lifecycle,
            attributes=attributes,
            alias=alias,
            dry_run=dry_run,
        )
        await db.refresh(card)
        if not dry_run:
            _wrote()
        return _card_data(card)

    return await _write(op, dry_run=dry_run)


async def update_card(card_id: str, patch: dict[str, Any], *, dry_run: bool) -> CardData:
    """Apply ``patch``. ``attributes`` is MERGED onto the stored dict, read
    under the row lock; a key set to ``None`` is removed."""
    cid = _required_uuid(card_id, "card id")
    refused = sorted(set(patch) - UPDATABLE_CARD_FIELDS)
    if refused:
        raise Refused("field_not_writable", f"Not writable by a rule: {', '.join(refused)}")
    updates = dict(patch)
    if updates.get("parent_id"):
        updates["parent_id"] = str(_required_uuid(updates["parent_id"], "parent_id"))
    elif "parent_id" in updates:
        updates["parent_id"] = None

    async def op(db: AsyncSession, pending: list[dict]) -> CardData:
        card = await _card(db, cid, for_update=True)
        if "attributes" in updates:
            incoming = updates["attributes"] or {}
            if not isinstance(incoming, dict):
                raise Refused("invalid", "attributes patch must be an object")
            merged = dict(card.attributes or {})
            for key, value in incoming.items():
                if value is None:
                    merged.pop(key, None)
                else:
                    merged[key] = value
            updates["attributes"] = merged
        changed = await card_write_service.update_card(
            db, _actor(), card, updates, dry_run=dry_run, deferred_notifications=pending
        )
        await db.flush()
        await db.refresh(card)
        if changed:
            _record_write(dry_run)
        return _card_data(card)

    return await _write(op, dry_run=dry_run)


async def archive_card(card_id: str, *, cascade_children: bool, dry_run: bool) -> None:
    """Archive a card. A card with active children needs ``cascade_children``.
    A dry run checks everything and archives nothing."""
    cid = _required_uuid(card_id, "card id")

    async def op(db: AsyncSession, pending: list[dict]) -> None:
        card = await _card(db, cid)
        _check_card_type(card.type)
        if card.status == "ARCHIVED":
            raise Refused("already_archived", f"Card {card_id} is already archived")
        direct_children = await card_lifecycle.direct_children(db, card.id)
        active_children = card_lifecycle.active_children(direct_children)
        if active_children and not cascade_children:
            raise Refused(
                "has_children",
                f"The card has {len(active_children)} child card(s); archive them with it "
                "or leave it",
            )
        strategy: card_lifecycle.ChildStrategy | None = (
            "cascade" if (direct_children and cascade_children) else None
        )
        descendants, related, full = await card_write_service.resolve_archive_delete_set(
            db, card, child_strategy=strategy, related_card_ids=[], cascade_all_related=False
        )
        if full:
            for card_type in await db.scalars(select(Card.type).where(Card.id.in_(full))):
                _check_card_type(card_type)
        if dry_run:
            return
        await card_write_service.archive_card_set(
            db,
            _actor(),
            card,
            child_strategy=strategy,
            descendants=descendants,
            related_card_ids=related,
            full_affected=full,
            direct_children=direct_children,
        )
        _wrote()

    await _write(op, dry_run=dry_run)


async def _check_relation_ends(db: AsyncSession, type_key: str, a: Card, b: Card) -> None:
    rt = (
        await db.execute(select(RelationType).where(RelationType.key == type_key))
    ).scalar_one_or_none()
    if rt is None or rt.is_hidden:
        raise Refused("unknown_relation_type", f"Unknown relation type {type_key!r}")
    if {a.type, b.type} != {rt.source_type_key, rt.target_type_key}:
        raise Refused(
            "invalid_relation_endpoints",
            f"{type_key} links {rt.source_type_key} to {rt.target_type_key}, "
            f"not {a.type} to {b.type}",
        )


async def create_related_card(
    *,
    subject_id: str,
    subject_is_source: bool,
    relation_type: str,
    type: str,  # noqa: A002 - mirrors POST /cards
    name: str,
    subtype: str | None = None,
    description: str | None = None,
    dry_run: bool,
    scope: CardReadScope | None = None,
) -> tuple[CardData, bool]:
    """A card of ``type`` related to the subject, as ``(card, created)`` — in ONE transaction, so
    a refused relation takes the new card with it. When the subject already has ``relation_type``
    to an active card of ``type`` named ``name`` (one ``scope`` may read, when given), that card
    is returned and nothing is written."""
    subject = _required_uuid(subject_id, "subject_id")

    async def op(db: AsyncSession, pending: list[dict]) -> tuple[CardData, bool]:
        mine, theirs = (Relation.source_id, Relation.target_id)
        if not subject_is_source:
            mine, theirs = theirs, mine
        other = aliased(Card)
        found = (
            await db.execute(
                select(other)
                .join(Relation, theirs == other.id)
                .where(
                    mine == subject,
                    Relation.type == relation_type,
                    lifecycle_in_effect_sql(Relation),
                    other.type == type,
                    other.status == "ACTIVE",
                    other.name == name,
                    *(scope.where(other, mode="module") if scope is not None else ()),
                )
                .order_by(other.created_at.asc(), other.id.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if found is not None:
            return _card_data(found), False
        # A savepoint: a refused relation takes the new card with it, whoever owns the session.
        async with db.begin_nested():
            card = await card_write_service.create_card(
                db,
                _actor(),
                type_key=type,
                name=name,
                subtype=subtype,
                description=description,
                dry_run=dry_run,
            )
            await _check_relation_ends(db, relation_type, await _card(db, subject), card)
            src, tgt = (subject, card.id) if subject_is_source else (card.id, subject)
            await card_write_service.upsert_relation(
                db,
                _actor(),
                type_key=relation_type,
                source_id=src,
                target_id=tgt,
                dry_run=dry_run,
            )
        await db.refresh(card)
        if not dry_run:
            _wrote()
            _wrote()
        return _card_data(card), True

    return await _write(op, dry_run=dry_run)


async def upsert_relation(
    *,
    type: str,  # noqa: A002 - mirrors POST /relations
    source_id: str,
    target_id: str,
    attributes: dict[str, Any] | None = None,
    description: str | None = None,
    lifecycle: dict[str, str] | None = None,
    dry_run: bool,
) -> RelationData:
    """Idempotent on ``(type, source, target)``: the route's own service."""
    src = _required_uuid(source_id, "source_id")
    tgt = _required_uuid(target_id, "target_id")
    try:
        checked = None if lifecycle is None else normalize_relation_lifecycle(lifecycle)
    except ValueError as e:
        raise Refused("invalid_lifecycle", str(e)) from e

    async def op(db: AsyncSession, pending: list[dict]) -> RelationData:
        await _check_relation_ends(db, type, await _card(db, src), await _card(db, tgt))
        rel, reused, changed = await card_write_service.upsert_relation(
            db,
            _actor(),
            type_key=type,
            source_id=src,
            target_id=tgt,
            attributes=attributes,
            description=description,
            lifecycle=checked,
            dry_run=dry_run,
        )
        await db.refresh(rel)
        if not reused or changed:
            _record_write(dry_run)
        return _relation_data(rel)

    return await _write(op, dry_run=dry_run)


async def set_card_tags(
    card_id: str, tag_ids: Sequence[str], mode: str, *, dry_run: bool
) -> list[str]:
    cid = _required_uuid(card_id, "card id")
    if mode not in ("replace", "add", "remove"):
        raise Refused("invalid", f"Invalid tag write mode {mode!r}")
    wanted = [_required_uuid(t, "tag id") for t in tag_ids]

    async def op(db: AsyncSession, pending: list[dict]) -> list[str]:
        card = await _card(db, cid)
        _check_card_type(card.type)
        if card.status == "ARCHIVED":
            raise Refused("archived", f"Card {card_id} is archived")
        added, removed = await tag_service.set_card_tags(
            db,
            card,
            wanted,
            mode=mode,  # type: ignore[arg-type]
            actor_id=None,
            dry_run=dry_run,
        )
        if added or removed:
            _record_write(dry_run)
        return [str(t) for t in await tag_service.card_tag_ids(db, cid)]

    return await _write(op, dry_run=dry_run)


# ── Stakeholders ─────────────────────────────────────────────────────────


async def assign_stakeholder(
    card_id: str, user_id: str, role: str, *, dry_run: bool
) -> StakeholderData:
    cid = _required_uuid(card_id, "card id")
    uid = _required_uuid(user_id, "user id")
    role_key = str(role or "").strip()
    if not role_key:
        raise Refused("invalid", "A stakeholder assignment needs a role")

    async def op(db: AsyncSession, pending: list[dict]) -> StakeholderData:
        card = await _card(db, cid)
        _check_card_type(card.type)
        if card.status == "ARCHIVED":
            raise Refused("archived", f"Card {card_id} is archived")
        if dry_run:
            await stakeholder_service.require_eligible_stakeholder_user(db, uid)
            labels = stakeholder_service.role_labels(
                await stakeholder_service.roles_for_type(db, card.type)
            )
            if role_key not in labels:
                raise Refused(
                    "invalid",
                    f"Invalid role {role_key!r} for {card.type} "
                    f"(one of: {', '.join(sorted(labels))})",
                )
            if await stakeholder_service.find_assignment(db, cid, uid, role_key) is None:
                _record_write(True)
            return StakeholderData(str(cid), str(uid), role_key)
        row, created = await stakeholder_service.assign_stakeholder(
            db,
            card_id=cid,
            user_id=uid,
            role=role_key,
            actor_id=None,
            check_card_type=_check_card_type,
        )
        if created:
            _wrote()
        return StakeholderData(str(row.card_id), str(row.user_id), row.role)

    return await _write(op, dry_run=dry_run)


async def remove_stakeholder(card_id: str, user_id: str, role: str, *, dry_run: bool) -> bool:
    """True when a holder was (or, in a dry run, would be) removed. Refused with
    ``required_stakeholder_last_holder`` for the last holder of a required role."""
    cid = _required_uuid(card_id, "card id")
    uid = _required_uuid(user_id, "user id")
    role_key = str(role or "").strip()
    if not role_key:
        raise Refused("invalid", "A stakeholder removal needs a role")

    async def op(db: AsyncSession, pending: list[dict]) -> bool:
        if dry_run:
            card = (await db.execute(select(Card).where(Card.id == cid))).scalar_one_or_none()
            if card is not None:
                _check_card_type(card.type)
            if await stakeholder_service.find_assignment(db, cid, uid, role_key) is None:
                return False
            await stakeholder_service.require_required_holders(db, cid, [(role_key, uid)])
            return True
        removed = await stakeholder_service.remove_stakeholder(
            db,
            card_id=cid,
            user_id=uid,
            role=role_key,
            actor_id=None,
            check_card_type=_check_card_type,
        )
        if removed:
            _wrote()
        return removed

    return await _write(op, dry_run=dry_run)


# ── To-dos, risks, decisions ─────────────────────────────────────────────


async def create_todo(
    *,
    description: str,
    card_id: str | None,
    assigned_to: str | None,
    due_date: str | None,
    link: str | None,
    fire_key: str,
    dry_run: bool,
) -> TodoData:
    ref = episodes.short_ref(fire_key)
    card = _required_uuid(card_id, "card id") if card_id else None
    due = _date(due_date)

    async def op(db: AsyncSession, pending: list[dict]) -> TodoData:
        assignee = await _active_user(db, assigned_to, "assignee id") if assigned_to else None
        if card is not None:
            await _active_cards(db, [str(card)])
        checked_link = todo_service.validated_link(link)
        if checked_link and len(checked_link) > MAX_TODO_LINK_LENGTH:
            raise Refused("invalid", f"A to-do link is at most {MAX_TODO_LINK_LENGTH} characters")
        if dry_run:
            return TodoData(
                "",
                card_id,
                description,
                "open",
                assigned_to,
                due.isoformat() if due else None,
                checked_link,
                ref,
            )
        todo = await todo_service.create_todo(
            db,
            _todo_actor(),
            description=description,
            card_id=card,
            assigned_to=assignee,
            due_date=due,
            link=checked_link,
            external_ref=ref,
            external_source=todo_service.AUTOMATION_SOURCE,
            deferred_notifications=pending,
        )
        await db.refresh(todo)
        _wrote()
        return _todo_data(todo)

    return await _write(op, dry_run=dry_run)


async def _active_cards(db: AsyncSession, card_ids: Sequence[str]) -> list[uuid.UUID]:
    parsed = list(dict.fromkeys(_required_uuid(c, "card id") for c in card_ids))
    if not parsed:
        return []
    status_by_id = {
        row[0]: row[1]
        for row in await db.execute(select(Card.id, Card.status).where(Card.id.in_(parsed)))
    }
    missing = [str(c) for c in parsed if c not in status_by_id]
    if missing:
        raise Refused("not_found", f"Cards not found: {', '.join(missing)}")
    archived = [str(c) for c in parsed if status_by_id[c] == "ARCHIVED"]
    if archived:
        raise Refused("archived", f"Cannot link archived card(s): {', '.join(archived)}")
    return parsed


async def _active_user(db: AsyncSession, user_id: str, what: str = "owner id") -> uuid.UUID:
    uid = _required_uuid(user_id, what)
    row = (await db.execute(select(User.is_active).where(User.id == uid))).scalar_one_or_none()
    if row is None:
        raise Refused("not_found", f"User {user_id} not found")
    if not row:
        raise Refused("inactive_user", f"User {user_id} is deactivated")
    return uid


def _date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as e:
        raise Refused("invalid_date", f"Invalid date {value!r} (expected YYYY-MM-DD)") from e


def _clean_title(title: str | None, what: str) -> str:
    clean = str(title or "").strip()
    if not clean or len(clean) > 500:
        raise Refused("invalid", f"A {what} needs a title of up to 500 characters")
    return clean


def _choice(value: str, allowed: Sequence[str], what: str) -> str:
    if value not in allowed:
        raise Refused("invalid", f"Invalid {what} {value!r} (one of: {', '.join(allowed)})")
    return value


async def create_risk(
    *,
    title: str,
    description: str = "",
    category: str = "operational",
    probability: str = "medium",
    impact: str = "medium",
    owner_id: str | None = None,
    target_resolution_date: str | None = None,
    card_ids: Sequence[str] = (),
    fire_key: str,
    dry_run: bool,
) -> RiskData:
    clean_title = _clean_title(title, "risk")
    _choice(category, risk_service.CATEGORY_VALUES, "category")
    _choice(probability, risk_service.PROBABILITY_VALUES, "probability")
    _choice(impact, risk_service.IMPACT_VALUES, "impact")
    target = _date(target_resolution_date)
    ref = episodes.short_ref(fire_key)

    async def op(db: AsyncSession, pending: list[dict]) -> RiskData:
        linked = await _active_cards(db, card_ids)
        owner = await _active_user(db, owner_id) if owner_id else None
        if dry_run:
            return RiskData(
                "",
                "",
                clean_title,
                description or "",
                category,
                "identified",
                "automation",
                ref,
                probability,
                impact,
                risk_service.derive_level(probability, impact) or "medium",
                str(owner) if owner else None,
                target.isoformat() if target else None,
                tuple(str(c) for c in linked),
            )
        risk = await risk_service.create_risk(
            db,
            title=clean_title,
            description=description or "",
            category=category,
            initial_probability=probability,
            initial_impact=impact,
            owner_id=owner,
            target_resolution_date=target,
            card_ids=linked,
            source_type="automation",
            source_ref=ref,
            actor_id=None,
            deferred_notifications=pending,
        )
        await db.refresh(risk)
        _wrote()
        return _risk_data(risk, linked)

    return await _write(op, dry_run=dry_run)


def _apply_risk_edits(
    risk: Risk,
    title: str | None,
    description: str | None,
    owner: uuid.UUID | None,
    target: date | None,
) -> None:
    if title is not None:
        risk.title = title
    if description is not None:
        risk.description = str(description)
    if owner is not None:
        risk.owner_id = owner
    if target is not None:
        risk.target_resolution_date = target


def _risk_preview(
    risk: Risk,
    linked: Sequence[uuid.UUID],
    title: str | None,
    description: str | None,
    owner: uuid.UUID | None,
    target: date | None,
) -> RiskData:
    """The risk as it would read after the edit, without touching the row."""
    current = _risk_data(risk, linked)
    return replace(
        current,
        title=title if title is not None else current.title,
        description=str(description) if description is not None else current.description,
        owner_id=str(owner) if owner else current.owner_id,
        target_resolution_date=target.isoformat() if target else current.target_resolution_date,
    )


async def update_risk(
    risk_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    owner_id: str | None = None,
    target_resolution_date: str | None = None,
    dry_run: bool,
) -> RiskData:
    """Keep a risk a rule raised current. Never a status; ``None`` leaves a field.
    A dry run returns the risk as it would then read and writes nothing."""
    rid = _required_uuid(risk_id, "risk id")
    clean_title = _clean_title(title, "risk") if title is not None else None
    target = _date(target_resolution_date)

    async def op(db: AsyncSession, pending: list[dict]) -> RiskData:
        # Locked: two runs at once would both see no owner to-do and each create one.
        risk = (
            await db.execute(select(Risk).where(Risk.id == rid).with_for_update())
        ).scalar_one_or_none()
        if risk is None:
            raise Refused("not_found", f"Risk {risk_id} not found")
        if risk.source_type != "automation":
            raise Refused("not_automation_risk", "A rule may only update a risk it raised")
        owner = await _active_user(db, owner_id) if owner_id is not None else None
        existing = await risk_service.linked_card_ids(db, risk.id)
        preview = _risk_preview(risk, existing, clean_title, description, owner, target)
        current = _risk_data(risk, existing)
        if dry_run:
            if preview != current:
                _record_write(True)
            return preview
        if preview == current:
            return current  # nothing to change: no write, and no owner to-do touched
        previous_owner = risk.owner_id
        before = risk_service.risk_snapshot(risk)
        _apply_risk_edits(risk, clean_title, description, owner, target)
        await db.flush()
        await risk_service.sync_owner_todo(
            db,
            risk,
            actor_id=None,
            previous_owner=previous_owner,
            deferred_notifications=pending,
        )
        changes = risk_service.risk_changes(before, risk)
        # A cardless risk has nobody to tell (as in PATCH /risks), so it leaves nothing to audit.
        if changes and existing:
            await risk_service.publish_risk_event(
                db,
                risk,
                "risk.updated",
                existing,
                actor_id=None,
                extra={"fields": sorted(changes), "changes": changes},
            )
            _wrote()
        await db.refresh(risk)
        return _risk_data(risk, existing)

    return await _write(op, dry_run=dry_run)


async def create_decision(
    *,
    title: str,
    context: str | None,
    linked_card_ids: Sequence[str],
    fire_key: str,
    dry_run: bool,
    rule_id: str | None = None,
) -> DecisionData:
    """File a DRAFT decision; signing it stays with people. The real run names the
    rule of the open batch; a dry run, which needs no batch, takes ``rule_id`` (or
    an empty one) for its rolled-back preview."""
    clean_title = _clean_title(title, "decision")
    state = _active_batch.get()
    if state is None and not dry_run:
        raise RuntimeError("An automation decision needs an open batch to name its rule")
    named = state.rule_id if state else (rule_id or "")
    attributes = {"automation": {"rule_id": named, "ref": episodes.short_ref(fire_key)}}

    async def op(db: AsyncSession, pending: list[dict]) -> DecisionData:
        cards = await _active_cards(db, linked_card_ids)
        adr = await adr_service.create_decision(
            db,
            title=clean_title,
            context=context,
            attributes=attributes,
            linked_card_ids=cards,
            created_by=None,
            publish=not dry_run,
        )
        await db.refresh(adr)
        data = _decision_data(adr, cards)
        if dry_run:
            return replace(data, id="", reference_number="")
        _wrote()
        return data

    return await _write(op, dry_run=dry_run)
