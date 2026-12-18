"""Validate a frozen dependency review and persist its native artifact atomically."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import NoReturn

from fastapi import HTTPException
from sqlalchemy import and_, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_settings import AppSettings
from app.models.archimate_ldv_submission import ArchimateLdvSubmission
from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.card import Card
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.models.user import User
from app.schemas.archimate_ldv import (
    LdvCreationCard,
    LdvCreationRelation,
    LdvCreationViewpoint,
    LdvDiagramCreate,
    LdvHostContext,
    LdvScope,
)
from app.services.archimate.ldv_exchange import build_ldv_exchange, linked_ldv_card_ids
from app.services.archimate.ldv_mapping import load_ldv_scopes, resolve_ldv_shape
from app.services.archimate.native_data import stored_version
from app.services.archimate.taxonomy import (
    ACCESS_TYPES,
    COMPOSITE_TYPES,
    RELATIONSHIP_TYPES,
    TAB_LAYERS,
    is_relationship_allowed,
)
from app.services.archimate.validate import validate_exchange
from app.services.card_read_scope import CardReadScope
from app.services.diagram_creation import persist_diagram, publish_diagram_created
from app.services.lifecycle import lifecycle_in_effect, parse_lifecycle_date
from app.services.permission_service import PermissionService, effective_role_key
from app.services.relation_orientation import oriented


def stale() -> NoReturn:
    raise HTTPException(409, "review_stale")


async def require_module(db: AsyncSession) -> None:
    general = await db.scalar(
        select(AppSettings.general_settings).where(AppSettings.id == "default")
    )
    if not (general or {}).get("archimateEnabled", False):
        raise HTTPException(403, "ArchiMate module disabled")


async def viewpoint_catalogue(
    db: AsyncSession, user: User, *, include_hidden: bool = False
) -> tuple[list[LdvCreationViewpoint], dict[str, set[str]], dict]:
    role = await PermissionService.load_role(db, effective_role_key(user), fresh=True)
    permissions = (role or {}).get("permissions") or {}
    rows = (
        await db.execute(
            select(
                ArchimateViewpoint, EnterpriseObject, ArchimateViewpointObject.enterprise_object_key
            )
            .where(ArchimateViewpoint.archimate_version == "3.2")
            .outerjoin_from(ArchimateViewpoint, ArchimateViewpointObject)
            .outerjoin(
                EnterpriseObject,
                and_(
                    EnterpriseObject.archimate_version == ArchimateViewpoint.archimate_version,
                    or_(
                        EnterpriseObject.key == ArchimateViewpointObject.enterprise_object_key,
                        EnterpriseObject.key.in_(COMPOSITE_TYPES),
                    ),
                ),
            )
            .where(or_(literal(include_hidden), ArchimateViewpoint.is_hidden.is_(False)))
            .order_by(ArchimateViewpoint.sort_order, ArchimateViewpoint.key, EnterpriseObject.key)
            .execution_options(populate_existing=True)
        )
    ).all()
    catalogue: dict[str, LdvCreationViewpoint] = {}
    layers: dict[str, set[str]] = {}
    for vp, obj, mapped_key in rows:
        item = catalogue.setdefault(
            vp.key, LdvCreationViewpoint(key=vp.key, name=vp.name, allowed_object_keys=[])
        )
        layers.setdefault(vp.key, set())
        if obj:
            if obj.layer and obj.key == mapped_key:
                layers[vp.key].add(obj.layer)
            if not obj.is_hidden:
                if obj.key not in item.allowed_object_keys:
                    item.allowed_object_keys.append(obj.key)
    tabs = {
        key: {tab for tab, tab_layers in TAB_LAYERS.items() if tab_layers & values}
        for key, values in layers.items()
    }
    return list(catalogue.values()), tabs, permissions


def viewpoint_granted(tabs: set[str], permissions: dict, action: str) -> bool:
    return bool(permissions.get("*")) or any(
        permissions.get(f"archimatediagrams.{tab}.{action}") for tab in tabs or TAB_LAYERS
    )


async def creation_viewpoints(db: AsyncSession, user: User) -> list[LdvCreationViewpoint]:
    await require_module(db)
    catalogue, tabs, permissions = await viewpoint_catalogue(db, user)
    return [
        vp
        for vp in catalogue
        if all(
            viewpoint_granted(tabs[vp.key], permissions, action) for action in ("view", "manage")
        )
    ]


def relation_visible(
    lifecycle: dict, context: LdvHostContext, *, in_effect: bool | None = None
) -> bool:
    if in_effect is None:
        in_effect = lifecycle_in_effect(lifecycle, on=context.effective_date)
    if in_effect:
        return True
    active = parse_lifecycle_date(lifecycle.get("active"))
    started = (
        active <= context.effective_date
        if active
        else not any(parse_lifecycle_date(lifecycle.get(p)) for p in ("plan", "phaseIn"))
    )
    eol = parse_lifecycle_date(lifecycle.get("endOfLife"))
    span = context.timeline_span
    ends_at_mark = eol is not None and span is not None and span.start <= eol <= span.end
    if ends_at_mark:
        return True
    return context.persist_retired if started else context.preview_planned


def relation_outcome(
    rt: RelationType | None,
    row: Relation,
    cards: dict[uuid.UUID, Card],
    shapes: dict[uuid.UUID, str],
) -> tuple[str | None, uuid.UUID, uuid.UUID, str | None, str | None]:
    source, target = oriented(
        rt, row.source_id, row.target_id, cards[row.source_id].type, cards[row.target_id].type
    )
    native_type = rt.archimate_type if rt else None
    if rt is None or native_type not in RELATIONSHIP_TYPES:
        return "unmapped_relationship", source, target, None, None
    access = None
    if native_type == "Access":
        fixed = rt.archimate_access
        attributes = row.attributes or {}
        if fixed == "crud":
            read = attributes.get("crudRead") is True
            write = any(
                attributes.get(key) is True for key in ("crudCreate", "crudUpdate", "crudDelete")
            )
            access = (
                "ReadWrite"
                if read and write
                else "Read"
                if read
                else "Write"
                if write
                else "Access"
            )
        else:
            access = fixed if fixed in ACCESS_TYPES else "Access"
    elif rt.archimate_reversed:
        source, target = target, source
    if source not in shapes or target not in shapes:
        reason = "unresolved_endpoint"
    elif not is_relationship_allowed(shapes[source], shapes[target], native_type):
        reason = "invalid_relationship"
    else:
        reason = None
    return reason, source, target, native_type, access


def validate_relation(
    review: LdvCreationRelation,
    row: Relation,
    rt: RelationType | None,
    cards: dict[uuid.UUID, Card],
    shapes: dict[uuid.UUID, str],
    excluded: set[uuid.UUID],
) -> None:
    if (review.source, review.target) != (row.source_id, row.target_id):
        stale()
    if row.source_id in excluded or row.target_id in excluded:
        if review.decision != "exclude" or review.reason not in (None, "excluded_endpoint"):
            stale()
        return
    reason, source, target, native_type, access = relation_outcome(rt, row, cards, shapes)
    if reason:
        if review.decision != "exclude" or not review.acknowledged or review.reason != reason:
            stale()
        return
    if (
        review.decision != "include"
        or review.reason is not None
        or (
            review.native_source,
            review.native_target,
            review.relationship_type,
            review.access_type,
        )
        != (source, target, native_type, access)
    ):
        stale()


def reviewed_shapes(
    reviews: list[LdvCreationCard],
    cards: dict[uuid.UUID, Card],
    scopes: list[LdvScope],
    viewpoint: LdvCreationViewpoint,
) -> dict[uuid.UUID, str]:
    shapes: dict[uuid.UUID, str] = {}
    for review in reviews:
        card = cards[review.id]
        if card.name != review.label:
            stale()
        if review.decision == "exclude":
            if review.element_type is not None:
                raise HTTPException(422, "Excluded cards have no shape")
            continue
        resolved = resolve_ldv_shape(card.type, card.subtype, scopes)
        allowed = {c.element_type for c in resolved.candidates} & set(viewpoint.allowed_object_keys)
        if (
            review.element_type is None
            or review.element_type not in allowed
            or (review.decision == "auto" and review.element_type != resolved.element_type)
        ):
            stale()
        shapes[review.id] = review.element_type
    return shapes


async def validate_snapshot(
    db: AsyncSession, user: User, body: LdvDiagramCreate, viewpoint: LdvCreationViewpoint
) -> None:
    scope = await CardReadScope.load(db, user, fresh=True)
    query = select(Card).where(Card.id.in_([c.id for c in body.cards]), Card.status == "ACTIVE")
    predicate = scope.clause(Card, mode="module")
    if predicate is not None:
        query = query.where(predicate)
    cards = {
        c.id: c for c in (await db.scalars(query.execution_options(populate_existing=True))).all()
    }
    if len(cards) != len(body.cards):
        raise HTTPException(404, "unavailable")
    scopes = await load_ldv_scopes(db)
    shapes = reviewed_shapes(body.cards, cards, scopes, viewpoint)
    excluded = {c.id for c in body.cards if c.decision == "exclude"}
    relations = {
        r.id: r
        for r in (
            await db.scalars(
                select(Relation)
                .where(Relation.id.in_([r.id for r in body.relations]))
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    if len(relations) != len(body.relations) or any(
        r.source_id not in cards or r.target_id not in cards for r in relations.values()
    ):
        raise HTTPException(404, "unavailable")
    types = {
        rt.key: rt
        for rt in (
            await db.scalars(
                select(RelationType)
                .where(RelationType.key.in_({r.type for r in relations.values()}))
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    for relation_review in body.relations:
        row = relations[relation_review.id]
        if not relation_visible(
            row.lifecycle,
            body.host_context,
            in_effect=lifecycle_in_effect(row.lifecycle, on=body.host_context.effective_date),
        ):
            stale()
        validate_relation(relation_review, row, types.get(row.type), cards, shapes, excluded)


def submission_fingerprint(body: LdvDiagramCreate) -> str:
    body.require_profile()
    return hashlib.sha256(
        json.dumps(
            body.model_dump(mode="json", exclude={"archimate_version"}),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def require_creation_viewpoint(
    key: str,
    catalogue: list[LdvCreationViewpoint],
    tabs: dict[str, set[str]],
    permissions: dict,
) -> LdvCreationViewpoint:
    viewpoint = next((vp for vp in catalogue if vp.key == key), None)
    if viewpoint is None:
        raise HTTPException(404, "unavailable")
    if not all(viewpoint_granted(tabs[key], permissions, action) for action in ("view", "manage")):
        raise HTTPException(403, "Insufficient permissions")
    return viewpoint


async def replay_submission(
    db: AsyncSession,
    receipt: ArchimateLdvSubmission,
    fingerprint: str,
    tabs: dict[str, set[str]],
    permissions: dict,
) -> Diagram:
    if receipt.fingerprint != fingerprint:
        raise HTTPException(409, "submission_conflict")
    diagram = await db.get(Diagram, receipt.diagram_id) if receipt.diagram_id else None
    if (
        diagram is None
        or diagram.viewpoint_key not in tabs
        or not viewpoint_granted(tabs[diagram.viewpoint_key], permissions, "view")
    ):
        raise HTTPException(404, "unavailable")
    stored_version(diagram)
    return diagram


async def check_ldv_submission(
    db: AsyncSession,
    user: User,
    body: LdvDiagramCreate,
    *,
    misplaced_version: bool = False,
) -> Diagram | None:
    """Authorize before preparation; an existing receipt bypasses preparation entirely."""
    await require_module(db)
    body.require_profile(misplaced=misplaced_version)
    receipt = await db.scalar(
        select(ArchimateLdvSubmission)
        .where(
            ArchimateLdvSubmission.actor_id == user.id,
            ArchimateLdvSubmission.submission_uuid == body.submission_uuid,
        )
        .execution_options(populate_existing=True)
    )
    catalogue, tabs, permissions = await viewpoint_catalogue(
        db, user, include_hidden=receipt is not None
    )
    if receipt is not None:
        return await replay_submission(db, receipt, submission_fingerprint(body), tabs, permissions)
    require_creation_viewpoint(body.viewpoint_key, catalogue, tabs, permissions)
    return None


@dataclass(frozen=True)
class PreparedLdvDocument:
    xml: str
    card_ids: list[str]


def prepare_ldv_document(body: LdvDiagramCreate) -> PreparedLdvDocument:
    """CPU-only phase: call on a worker with no database transaction held."""
    included = {card.id for card in body.cards if card.decision != "exclude"}
    if any(card.element_type is None for card in body.cards if card.decision != "exclude"):
        raise HTTPException(422, "Invalid reviewed structure")
    for relation in body.relations:
        if relation.decision == "include" and (
            relation.native_source not in included
            or relation.native_target not in included
            or relation.relationship_type is None
        ):
            raise HTTPException(422, "Invalid reviewed structure")
    xml = build_ldv_exchange(body.name, body.cards, body.relations)
    if validate_exchange(xml):
        raise HTTPException(422, "Invalid native model")
    return PreparedLdvDocument(xml=xml, card_ids=[str(cid) for cid in linked_ldv_card_ids(xml)])


async def create_ldv_diagram(
    db: AsyncSession,
    user: User,
    body: LdvDiagramCreate,
    document: PreparedLdvDocument,
) -> Diagram:
    await require_module(db)
    body.require_profile()
    fingerprint = submission_fingerprint(body)
    async with db.begin_nested():
        inserted = await db.scalar(
            insert(ArchimateLdvSubmission)
            .values(
                id=uuid.uuid4(),
                actor_id=user.id,
                submission_uuid=body.submission_uuid,
                fingerprint=fingerprint,
            )
            .on_conflict_do_nothing(index_elements=["actor_id", "submission_uuid"])
            .returning(ArchimateLdvSubmission.id)
        )
        receipt = await db.scalar(
            select(ArchimateLdvSubmission)
            .where(
                ArchimateLdvSubmission.actor_id == user.id,
                ArchimateLdvSubmission.submission_uuid == body.submission_uuid,
            )
            .execution_options(populate_existing=True)
        )
        catalogue, tabs, permissions = await viewpoint_catalogue(
            db, user, include_hidden=inserted is None
        )
        if receipt is None:
            raise RuntimeError("Submission reservation missing")
        if receipt.fingerprint != fingerprint:
            raise HTTPException(409, "submission_conflict")
        if inserted is None:
            return await replay_submission(db, receipt, fingerprint, tabs, permissions)
        viewpoint = require_creation_viewpoint(body.viewpoint_key, catalogue, tabs, permissions)
        await validate_snapshot(db, user, body, viewpoint)
        card_ids = document.card_ids
        diagram = await persist_diagram(
            db,
            user,
            name=body.name,
            kind="archimate",
            data={"format": "archimate-exchange-3.1", "xml": document.xml},
            viewpoint_key=body.viewpoint_key,
            card_ids=card_ids,
        )
        await publish_diagram_created(db, user, diagram, card_ids)
        receipt.diagram_id = diagram.id
        await db.flush()
        return diagram
