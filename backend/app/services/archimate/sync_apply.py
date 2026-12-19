"""Atomic, actor-bound confirmation of an explicitly reviewed native selection."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from uuid import UUID, uuid4

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Text, and_, cast, func, or_, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.models.app_settings import AppSettings
from app.models.archimate_relation_mapping import ArchimateRelationMapping
from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.card import Card
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.models.relation_type import RelationType
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.schemas.archimate_sync import (
    ArchimateSyncApplyRequest,
    ArchimateSyncApplyResponse,
    SyncOperationResult,
    SyncSummary,
)
from app.services import audit_log, mutation_batch_service
from app.services import card_write_service as writer
from app.services.archimate.appearance import NodeAppearance, ViewAppearance, read_appearance
from app.services.archimate.exchange_properties import (
    NS,
    RELATION_ID_DEFINITION,
    RELATION_TYPE_DEFINITION,
    SYNC_DEFINITIONS,
    SYNC_INTENT_DEFINITION,
    XSI,
    ensure_definition,
    replace_properties,
)
from app.services.archimate.native_data import (
    native_response_data,
    prepare_native_data,
    stored_version,
)
from app.services.archimate.sync_access import (
    acquire_diagram_lock,
    authorize_snapshot,
    load_snapshot_references,
    snapshot_relation_query,
)
from app.services.archimate.sync_exchange import SyncSnapshot, check_sync_limits, write_appearance
from app.services.archimate.sync_preview import (
    PreparedSyncReview,
    SyncDocument,
    SyncFacts,
    SyncPlan,
    SyncReadChangedError,
    _diagram_change,
    build_review,
    canonical_hash,
    operation_id,
    parse_review_document,
    prepare_sync_review,
    read_sync_document,
)
from app.services.archimate.sync_revision import content_digest
from app.services.archimate.sync_save import native_card_ids, replace_native_card_ids
from app.services.card_read_scope import CardReadScope
from app.services.cost_field_filter import cost_field_keys_from_relation_schema
from app.services.event_bus import event_bus, request_batch_id
from app.services.organization_cones import inherited_stakeholder_grants
from app.services.permission_service import PermissionService
from app.services.relation_orientation import orient_endpoints

SessionFactory = Callable[[], AsyncSession]


def request_fingerprint(user: User, diagram_id: UUID, body: ArchimateSyncApplyRequest) -> str:
    return canonical_hash(
        dict(
            actor_id=str(user.id),
            effective_actor_id=str(user.id),
            effective_role_key=writer.WriteActor.from_user(user).effective_role,
            diagram_id=str(diagram_id),
            expected_digest=body.expected_digest,
            snapshot_sha256=hashlib.sha256(body.snapshot_xml.encode()).hexdigest(),
            review_fingerprint=body.review_fingerprint,
            choices=[
                c.model_dump(mode="json")
                for c in sorted(body.choices, key=lambda c: (c.subject_id, c.action))
            ],
            selected_operation_ids=sorted(body.selected_operation_ids),
        )
    )


async def receipt_for(
    db: AsyncSession, user: User, diagram_id: UUID, body: ArchimateSyncApplyRequest
):
    return await db.scalar(
        select(ArchimateSyncSubmission)
        .where(
            ArchimateSyncSubmission.actor_id == user.id,
            ArchimateSyncSubmission.diagram_id == diagram_id,
            ArchimateSyncSubmission.submission_uuid == body.submission_uuid,
        )
        .execution_options(populate_existing=True)
    )


def _validate_plan(plan: SyncPlan, body: ArchimateSyncApplyRequest, *, stale: bool = False) -> None:
    reasons = {o.blocked_reason for o in plan.operations if o.selected and o.blocked_reason}
    if reasons & {
        "relation_permission_denied",
        "organization_permission_denied",
        "cost_write_denied",
    }:
        raise HTTPException(403, "Relation permission denied")
    if "sync_card_archived" in reasons:
        raise HTTPException(409, "sync_card_archived")
    ids = {o.operation_id for o in plan.operations if o.selected}
    if ids != set(body.selected_operation_ids):
        raise HTTPException(422, "sync_invalid_operation")
    changed = plan.review_fingerprint != body.review_fingerprint
    if (stale and (changed or reasons)) or (changed and "cardinality_exceeded" in reasons):
        raise HTTPException(409, "sync_review_stale")
    if reasons or plan.issues:
        raise HTTPException(422, "sync_invalid_operation")
    if plan.review_fingerprint != body.review_fingerprint:
        raise HTTPException(409, "sync_review_stale")


def prepare_output(
    snapshot: SyncSnapshot, plan: SyncPlan, ids: dict[str, UUID], original: str
) -> str:
    """Apply server proposals only; all XML work is done without a connection."""
    check_sync_limits(snapshot)
    draft = deepcopy(snapshot)
    appearance = read_appearance(draft.root)
    changes = [
        _apply_operation(draft, appearance, op, ids) for op in plan.operations if op.selected
    ]
    if not any(changes):
        return original
    write_appearance(draft.root, appearance)
    xml = draft.to_xml()
    from app.services.archimate.sync_save import parse_proposed_snapshot

    parse_proposed_snapshot(xml)
    return xml


def _rename_occurrence(draft, appearance, op):
    if op.before == op.proposed:
        return False
    node = draft.nodes[op.subject_id]
    if node.subject_id is None:
        raise ValueError("Invalid name occurrence")
    view = appearance.views.setdefault(node.view_id, ViewAppearance())
    current = view.nodes.setdefault(node.id, NodeAppearance())
    shared = draft.elements[node.subject_id].name
    name = op.proposed["name"]
    view.nodes[node.id] = current.model_copy(
        update={"local_name": None if name == shared else name}
    )
    return True


def _apply_operation(draft, appearance, op, ids):
    proposed = op.proposed
    if op.action == "refresh_name":
        return _rename_occurrence(draft, appearance, op)
    if op.action == "remap_element":
        item = draft.elements[op.subject_id]
        item.xml.set(XSI, proposed["element_type"])
        return item.type != proposed["element_type"]
    native = draft.relationships[op.subject_id]
    if op.action in ("detach_reference", "keep_diagram_only"):
        _write_link(draft.root, native.xml, None, None)
        return native.sync_link is None or native.sync_link.intent != "diagram-only"
    meaning = proposed.get("meaning", proposed)
    if "relationship_type" in meaning:
        _apply_meaning(draft, native, meaning)
    if op.subject_id in ids:
        _write_link(draft.root, native.xml, ids[op.subject_id], proposed["relation_type_key"])
    return op.before != proposed or op.subject_id in ids


def _write_link(root, item, relation_id, type_key):
    values = dict.fromkeys(SYNC_DEFINITIONS)
    values[SYNC_INTENT_DEFINITION] = "inventory" if relation_id else "diagram-only"
    values[RELATION_ID_DEFINITION] = str(relation_id) if relation_id else None
    values[RELATION_TYPE_DEFINITION] = type_key
    for ref, name in SYNC_DEFINITIONS.items():
        if values[ref] is not None:
            ensure_definition(root, ref, name)
    replace_properties(root, item, values)


def _apply_meaning(snapshot, native, meaning):
    item = native.xml
    item.set(XSI, meaning["relationship_type"])
    item.set("source", meaning["source"])
    item.set("target", meaning["target"])
    for key, value in (
        ("accessType", meaning.get("access_type")),
        ("isDirected", "true" if meaning.get("is_directed") else None),
    ):
        if value is None:
            item.attrib.pop(key, None)
        else:
            item.set(key, value)
    if (native.source, native.target) == (
        meaning["target"],
        meaning["source"],
    ) and native.source != native.target:
        for occurrence in snapshot.connections.values():
            if occurrence.subject_id != native.id:
                continue
            connection = occurrence.xml
            source, target = connection.get("source"), connection.get("target")
            connection.set("source", target)
            connection.set("target", source)
            bends = connection.findall(f"{NS}bendpoint")
            positions = [list(connection).index(b) for b in bends]
            for position, bend in zip(positions, reversed(bends), strict=True):
                connection[position] = bend


def _results(plan: SyncPlan, ids: dict[str, UUID]) -> list[SyncOperationResult]:
    created = {subject: p.existing_id is None for p in plan.relations for subject in p.subject_ids}
    return [
        SyncOperationResult(
            **op.model_dump(),
            relation_id=ids.get(op.subject_id),
            created=created.get(op.subject_id, False),
            reused=op.subject_id in created and not created[op.subject_id],
        )
        for op in plan.operations
        if op.selected
    ]


def _summary(operations: list[SyncOperationResult]) -> SyncSummary:
    return SyncSummary(
        selected=len(operations),
        creations=len({op.relation_id for op in operations if op.created}),
        links=sum(op.action == "link_existing" for op in operations),
        diagram_changes=sum(_diagram_change(op) for op in operations),
    )


async def _fresh_permissions(db: AsyncSession, user: User) -> None:
    actor = writer.WriteActor.from_user(user)
    await PermissionService.load_role(db, actor.effective_role or user.role, fresh=True)
    await PermissionService.load_all_type_role_permissions(db, fresh=True)
    PermissionService.invalidate_srd_cache()


async def _dependency_vector(
    db: AsyncSession, user: User, snapshot: SyncSnapshot, diagram: Diagram
) -> tuple:
    """Hash only decision dependencies in one database statement, including absence."""

    def digest(query):
        rows = query.subquery()
        value = func.to_jsonb(rows.table_valued())
        ordered = func.jsonb_agg(aggregate_order_by(value, cast(value, Text)))
        return select(func.md5(cast(ordered, Text))).select_from(rows).scalar_subquery()

    reference_query = snapshot_relation_query(
        snapshot.inventory_relation_ids, include_effective_state=True
    )
    columns = reference_query.selected_columns
    relation_state = reference_query.with_only_columns(
        columns.id,
        columns.type,
        columns.source_id,
        columns.target_id,
        columns.lifecycle,
        columns.in_effect,
        func.jsonb_build_object(
            "crudRead",
            columns.attributes["crudRead"],
            "crudCreate",
            columns.attributes["crudCreate"],
            "crudUpdate",
            columns.attributes["crudUpdate"],
            "crudDelete",
            columns.attributes["crudDelete"],
        ).label("semantic_attributes"),
    )
    endpoints = relation_state.subquery()
    ids = select(Card.id).where(
        or_(
            Card.id.in_(snapshot.card_ids),
            Card.id.in_(select(endpoints.c.source_id)),
            Card.id.in_(select(endpoints.c.target_id)),
        )
    )
    types = select(Card.type).where(Card.id.in_(ids))
    mapping = EnterpriseObjectCardMapping
    relevant_mapping = and_(
        mapping.archimate_version == "3.2",
        mapping.card_type_key.in_(types),
        or_(
            mapping.card_subtype_key.is_(None),
            select(Card.id)
            .where(
                Card.id.in_(ids),
                Card.type == mapping.card_type_key,
                Card.subtype == mapping.card_subtype_key,
            )
            .exists(),
        ),
    )
    vp = ArchimateViewpointObject
    relevant_objects = or_(
        EnterpriseObject.key.in_(select(mapping.enterprise_object_key).where(relevant_mapping)),
        EnterpriseObject.key.in_(
            select(vp.enterprise_object_key).where(
                vp.archimate_version == "3.2", vp.viewpoint_key == diagram.viewpoint_key
            )
        ),
    )
    role = writer.WriteActor.from_user(user).effective_role
    direct = (
        select(Stakeholder.card_id, Stakeholder.role, StakeholderRoleDefinition.permissions)
        .join(Card, Card.id == Stakeholder.card_id)
        .join(
            StakeholderRoleDefinition,
            and_(
                StakeholderRoleDefinition.card_type_key == Card.type,
                StakeholderRoleDefinition.key == Stakeholder.role,
            ),
        )
        .where(
            Stakeholder.user_id == user.id,
            Stakeholder.card_id.in_(ids),
            StakeholderRoleDefinition.is_archived.is_(False),
        )
    )
    inherited = inherited_stakeholder_grants(user.id).where(Stakeholder.card_id.in_(ids))
    queries = [
        relation_state,
        select(Role.key, Role.permissions, Role.is_archived).where(Role.key == role),
        select(CardType.key, CardType.role_permissions[role]).where(CardType.key.in_(types)),
        select(Card.id, Card.type, Card.subtype, Card.status, Card.name).where(Card.id.in_(ids)),
        select(
            mapping.id,
            mapping.enterprise_object_key,
            mapping.card_type_key,
            mapping.card_subtype_key,
            mapping.is_ldv_default,
        ).where(relevant_mapping),
        select(EnterpriseObject.key, EnterpriseObject.is_hidden, EnterpriseObject.layer).where(
            EnterpriseObject.archimate_version == "3.2", relevant_objects
        ),
        select(ArchimateViewpoint.key, ArchimateViewpoint.is_hidden).where(
            ArchimateViewpoint.archimate_version == "3.2",
            ArchimateViewpoint.key == diagram.viewpoint_key,
        ),
        select(vp.enterprise_object_key).where(
            vp.archimate_version == "3.2", vp.viewpoint_key == diagram.viewpoint_key
        ),
        select(
            RelationType.key,
            RelationType.label,
            RelationType.source_type_key,
            RelationType.target_type_key,
            RelationType.cardinality,
            RelationType.attributes_schema,
            RelationType.is_hidden,
            ArchimateRelationMapping.relationship,
            ArchimateRelationMapping.inverse,
            ArchimateRelationMapping.access_mode,
        )
        .outerjoin(RelationType.native_mapping)
        .where(RelationType.source_type_key.in_(types), RelationType.target_type_key.in_(types)),
        direct,
        inherited,
        select(
            AppSettings.general_settings["archimateEnabled"],
            AppSettings.organization_visibility_cones,
        ).where(AppSettings.id == "default"),
        select(User.id, User.role, User.is_active, User.access_expires_at).where(
            User.id == user.id
        ),
    ]
    return tuple((await db.execute(select(*(digest(query) for query in queries)))).one())


@dataclass(frozen=True)
class PreparedApply:
    review: PreparedSyncReview
    plan: SyncPlan | None
    xml: str | None
    ids: dict[str, UUID]
    actor_id: UUID
    role: str | None
    conflict_code: str | None = None
    xml_hashes: dict[str, str] | None = None


@dataclass(frozen=True)
class ApplyPreflight:
    document: SyncDocument
    actor_id: UUID
    role: str | None
    has_receipt: bool


async def _read_apply_document(db, user, diagram_id, body):
    async def authorize_receipt():
        receipt = await receipt_for(db, user, diagram_id, body)
        if receipt is not None:
            scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
            await _receipt_references(db, scope, receipt)

    return await read_sync_document(db, user, diagram_id, before_profile_check=authorize_receipt)


async def read_apply_preflight(db, user, diagram_id, body) -> ApplyPreflight:
    return ApplyPreflight(
        await _read_apply_document(db, user, diagram_id, body),
        user.id,
        writer.WriteActor.from_user(user).effective_role,
        await receipt_for(db, user, diagram_id, body) is not None,
    )


def _relation_option_changed(
    snapshot: SyncSnapshot,
    facts: SyncFacts,
    discovery: SyncPlan,
    body: ArchimateSyncApplyRequest,
) -> bool:
    """A remap can remove a candidate or switch between creating and linking."""
    ids = {operation_id(facts.diagram_id, c.subject_id, c.action) for c in body.choices}
    if len(ids) != len(body.choices) or ids != set(body.selected_operation_ids):
        return False
    available = {
        (op.subject_id, candidate.relation_type_key): op.action
        for op in discovery.operations
        for candidate in op.relation_candidates
    }
    changed = False
    for choice in body.choices:
        if choice.action not in ("create_relation", "link_existing"):
            continue
        native = snapshot.relationships.get(choice.subject_id)
        rt = facts.relation_types.get(choice.relation_type_key or "")
        if native is None or rt is None:
            return False
        current = available.get((choice.subject_id, rt.key))
        if rt.archimate_type != native.type or (current is not None and current != choice.action):
            changed = True
    return changed


async def _prepare_apply_review(db, user, diagram_id, body, prepared):
    diagram, snapshot, facts, discovery = await prepare_sync_review(
        db, user, diagram_id, body.model_copy(update={"choices": []}), prepared
    )
    try:
        plan = build_review(snapshot, facts, body.choices)
    except HTTPException as exc:
        if (
            exc.status_code == 422
            and exc.detail == "sync_invalid_operation"
            and _relation_option_changed(snapshot, facts, discovery, body)
        ):
            raise HTTPException(409, "sync_review_stale") from exc
        raise
    # A parallel relation can keep the requested action available for a
    # different type. The selected candidate is still stale in that case.
    if (
        plan.review_fingerprint != body.review_fingerprint
        and any(issue.code == "relation_type_choice_required" for issue in plan.issues)
        and _relation_option_changed(snapshot, facts, plan, body)
    ):
        raise HTTPException(409, "sync_review_stale")
    return diagram, snapshot, facts, plan


async def _read(session_factory, request, diagram_id, body, preflight=None) -> PreparedApply:
    if preflight is None:
        async with session_factory() as db:
            user = await get_current_user(request, db)
            preflight = await read_apply_preflight(db, user, diagram_id, body)
    actor_id, role = preflight.actor_id, preflight.role
    document, has_receipt = preflight.document, preflight.has_receipt
    conflict_code = None
    review = await run_in_threadpool(parse_review_document, document, body)
    async with session_factory() as db:
        user = await get_current_user(request, db)
        if user.id != actor_id:
            raise HTTPException(401, "Authentication changed")
        await _fresh_permissions(db, user)
        # A receipt is resolved only after current authorization under the final lock.
        # A concurrent commit can also turn a miss into a receipt before this read.
        has_receipt |= await receipt_for(db, user, diagram_id, body) is not None
        try:
            if has_receipt:
                await authorize_snapshot(db, user, review.stored)
                plan = None
            else:
                _, snapshot, _, plan = await _prepare_apply_review(
                    db, user, diagram_id, body, review
                )
                _validate_plan(plan, body)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            plan = None
            conflict_code = str(exc.detail)
        ids: dict[str, UUID] = {}
        if plan:
            for relation in plan.relations:
                rid = relation.existing_id or uuid4()
                ids.update(dict.fromkeys(relation.subject_ids, rid))
    xml = (
        await run_in_threadpool(prepare_output, review.snapshot, plan, ids, body.snapshot_xml)
        if plan
        else None
    )
    hashes = await run_in_threadpool(_xml_hashes, document.xml, xml) if xml is not None else None
    return PreparedApply(review, plan, xml, ids, actor_id, role, conflict_code, hashes)


def _xml_hashes(before: str, after: str) -> dict[str, str]:
    return {
        "old": hashlib.sha256(before.encode()).hexdigest(),
        "new": hashlib.sha256(after.encode()).hexdigest(),
    }


async def _actor_lock(db, request, prepared):
    user = await get_current_user(request, db)
    if user.id != prepared.actor_id:
        raise HTTPException(401, "Authentication changed")
    await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # Expiry/session checks must run after the wait as well as before it.
    db.expire(user)
    user = await get_current_user(request, db)
    await _fresh_permissions(db, user)
    return user


async def _replay(
    db, user, diagram, body, receipt, current, snapshot
) -> ArchimateSyncApplyResponse:
    scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
    await authorize_snapshot(db, user, snapshot, scope=scope)
    operations, references = await _receipt_references(db, scope, receipt)
    stored_version(diagram)
    if receipt.request_fingerprint != request_fingerprint(user, diagram.id, body):
        raise HTTPException(409, "sync_submission_changed")
    if current != receipt.result_digest:
        raise HTTPException(409, "sync_result_superseded")
    await _shape_replay_costs(db, user, operations, references.relations)
    return ArchimateSyncApplyResponse(
        diagram_id=diagram.id,
        submission_uuid=body.submission_uuid,
        replayed=True,
        data=native_response_data(diagram.data),
        content_digest=current,
        operations=operations,
        summary=_summary(operations),
    )


async def _receipt_references(db, scope, receipt):
    operations = [
        SyncOperationResult.model_validate(deepcopy(value)) for value in receipt.operation_results
    ]
    ids = {op.relation_id for op in operations if op.relation_id is not None}
    references = await load_snapshot_references(db, [], extra_relation_ids=ids)
    relations = list(references.relations.values())
    endpoints = {cid for row in relations for cid in (row.source_id, row.target_id)}
    readable = await scope.readable_card_ids(db, endpoints, mode="module")
    if endpoints - readable or len(relations) != len(ids):
        raise HTTPException(404, "Diagram not found")
    return operations, references


async def _shape_replay_costs(db, user, operations, relations):
    endpoints = {cid for row in relations.values() for cid in (row.source_id, row.target_id)}
    allowed = await PermissionService.card_ids_with_cost_access(db, user, endpoints)
    keys = {c.relation_type_key for op in operations for c in op.relation_candidates}
    keys.update(row.type for row in relations.values())
    schemas = dict(
        (
            await db.execute(
                select(RelationType.key, RelationType.attributes_schema).where(
                    RelationType.key.in_(keys)
                )
            )
        ).all()
    )
    for op in operations:
        row = relations.get(op.relation_id)
        if row is not None and row.source_id not in allowed:
            hidden = cost_field_keys_from_relation_schema(schemas.get(row.type))
            for candidate in op.relation_candidates:
                if candidate.relation_type_key == row.type:
                    hidden |= cost_field_keys_from_relation_schema(candidate.attributes_schema)
            for value in (op.before, op.proposed):
                if "attributes" in value:
                    value["attributes"] = {
                        key: attr for key, attr in value["attributes"].items() if key not in hidden
                    }
        for candidate in op.relation_candidates:
            if candidate.source_id not in allowed:
                hidden = cost_field_keys_from_relation_schema(
                    schemas.get(candidate.relation_type_key)
                ) | cost_field_keys_from_relation_schema(candidate.attributes_schema)
                candidate.attributes = {
                    key: attr for key, attr in candidate.attributes.items() if key not in hidden
                }
                candidate.attributes_schema = [
                    field for field in candidate.attributes_schema if field.get("key") not in hidden
                ]


def _semantic_relation_ids(prepared) -> set[UUID]:
    if prepared.plan is None:
        return set()
    return {
        native.relation_id
        for op in prepared.plan.operations
        if op.selected
        and op.action == "remap_relationship"
        and (native := prepared.review.snapshot.relationships.get(op.subject_id)) is not None
        and native.relation_id is not None
    }


async def _lock_relations(db, relations, semantic_ids=()):
    references = await load_snapshot_references(db, [], extra_relation_ids=semantic_ids)
    tuples = sorted(
        {(p.type_key, p.source_id, p.target_id) for p in relations}
        | {(row.type, row.source_id, row.target_id) for row in references.relations.values()},
        key=str,
    )
    await writer.lock_bo_relation_writes(db, tuples)
    endpoints = {cid for _, source, target in tuples for cid in (source, target)}
    if await writer.lock_relation_endpoints(db, endpoints) != endpoints:
        raise HTTPException(404, "Diagram not found")
    existing_ids = {p.existing_id for p in relations if p.existing_id is not None} | set(
        semantic_ids
    )
    if existing_ids:
        await load_snapshot_references(db, [], extra_relation_ids=existing_ids, lock_relations=True)
    return tuples


async def _write(db, request, diagram_id, body, prepared, messages) -> ArchimateSyncApplyResponse:
    user = await _actor_lock(db, request, prepared)
    actor = writer.WriteActor.from_user(user)
    tuples = await _lock_relations(
        db, prepared.plan.relations if prepared.plan else (), _semantic_relation_ids(prepared)
    )
    diagram = await acquire_diagram_lock(db, diagram_id)
    # A PATCH or another submission can have changed every protected reference.
    before_vector = await _dependency_vector(db, user, prepared.review.stored, diagram)
    user = await get_current_user(request, db)
    await _fresh_permissions(db, user)
    document = await _read_apply_document(db, user, diagram_id, body)
    if document.digest != prepared.review.document.digest:
        raise SyncReadChangedError
    user = await get_current_user(request, db)
    await _fresh_permissions(db, user)
    await authorize_snapshot(db, user, prepared.review.stored)
    receipt = await receipt_for(db, user, diagram_id, body)
    if receipt is not None:
        result = await _replay(
            db, user, diagram, body, receipt, document.digest, prepared.review.stored
        )
        if before_vector != await _dependency_vector(db, user, prepared.review.stored, diagram):
            raise SyncReadChangedError
        return result
    stored_version(diagram)
    if actor.effective_role != prepared.role:
        raise HTTPException(409, "sync_submission_changed")
    if prepared.plan is None:
        # No receipt won the lock: use the normal revision error for this attempt.
        from app.services.archimate.sync_revision import check_revision

        check_revision(diagram, document.digest, body.expected_digest)
        raise HTTPException(409, prepared.conflict_code or "sync_review_stale")
    _, snapshot, _, plan = await _prepare_apply_review(db, user, diagram_id, body, prepared.review)
    _validate_plan(plan, body, stale=True)
    if plan != prepared.plan:
        raise HTTPException(409, "sync_review_stale")
    if before_vector != await _dependency_vector(db, user, snapshot, diagram):
        raise SyncReadChangedError
    await _check_orientation(db, tuples)
    if prepared.xml is None:
        raise HTTPException(409, "sync_review_stale")
    return await _persist(
        db, user, actor, diagram, body, prepared, plan, snapshot, document, tuples, messages
    )


async def _check_orientation(db, tuples):
    for type_key, source, target in tuples:
        if await orient_endpoints(db, type_key, source, target) != (source, target):
            raise HTTPException(409, "sync_review_stale")


async def _persist(
    db, user, actor, diagram, body, prepared, plan, snapshot, document, tuples, messages
) -> ArchimateSyncApplyResponse:
    diagram_id = diagram.id
    relations = plan.relations
    operations = _results(plan, prepared.ids)
    changed = prepared.xml != document.xml
    batch = (
        await mutation_batch_service.create_batch(db, "archimate_sync", user, "web")
        if any(p.existing_id is None for p in relations)
        else None
    )
    token = request_batch_id.set(batch.id if batch else None)
    context = writer._RelationWriteLocks(
        frozenset(tuples),
        frozenset(cid for _, source, target in tuples for cid in (source, target)),
        frozenset(p.existing_id for p in relations if p.existing_id is not None)
        | _semantic_relation_ids(prepared),
    )
    lock_token = writer._relation_write_locks.set(context)
    try:
        for p in relations:
            if p.existing_id is not None:
                continue
            row, reused, _ = await writer.upsert_relation(
                db,
                actor,
                type_key=p.type_key,
                source_id=p.source_id,
                target_id=p.target_id,
                attributes=p.attributes,
                create_only=True,
                planned_id=prepared.ids[p.subject_ids[0]],
                deferred_messages=messages,
            )
            if reused or row.id != prepared.ids[p.subject_ids[0]]:
                raise HTTPException(409, "sync_review_stale")
        if changed:
            current = await native_card_ids(db, diagram_id)
            scope = await CardReadScope.load(db, user, fresh=True, include_subtype_denials=True)
            wanted = set(snapshot.card_ids) | await scope.hidden_card_ids(
                db, current, mode="module"
            )
            await replace_native_card_ids(db, diagram_id, current, wanted)
            diagram.data = prepare_native_data(
                deepcopy(diagram.data) | {"xml": prepared.xml}, previous=diagram.data
            )
            diagram.archimate_sync_enabled = True
            await event_bus.publish(
                "diagram.updated",
                dict(
                    id=str(diagram.id),
                    name=diagram.name,
                    xml_changed=True,
                    xml_chars={"old": len(document.xml), "new": len(prepared.xml)},
                    xml_sha256=prepared.xml_hashes,
                    added_card_ids=sorted(str(c) for c in wanted - current),
                    removed_card_ids=sorted(str(c) for c in current - wanted),
                ),
                db=db,
                user_id=user.id,
                deferred_messages=messages,
            )
            await audit_log.record(
                db,
                action="archimate.sync",
                category="admin",
                actor=user,
                target=("diagram", diagram.id, diagram.name),
                context={"count": len(operations)},
            )
        if batch:
            await mutation_batch_service.commit_batch(
                db,
                batch,
                {
                    "created": len({op.relation_id for op in operations if op.created}),
                    "diagram_id": str(diagram_id),
                    "diagram_name": diagram.name,
                },
            )
        digest = content_digest(diagram, await native_card_ids(db, diagram_id))
        db.add(
            ArchimateSyncSubmission(
                actor_id=user.id,
                effective_actor_id=user.id,
                effective_role_key=actor.effective_role,
                diagram_id=diagram_id,
                submission_uuid=body.submission_uuid,
                request_fingerprint=request_fingerprint(user, diagram_id, body),
                result_digest=digest,
                operation_results=[op.model_dump(mode="json") for op in operations],
                mutation_batch_id=batch.id if batch else None,
            )
        )
        await db.flush()
        return ArchimateSyncApplyResponse(
            diagram_id=diagram_id,
            submission_uuid=body.submission_uuid,
            replayed=False,
            data=native_response_data(diagram.data),
            content_digest=digest,
            operations=operations,
            summary=plan.summary,
        )
    finally:
        writer._relation_write_locks.reset(lock_token)
        request_batch_id.reset(token)


async def apply_sync(
    session_factory: SessionFactory,
    request: Request,
    diagram_id: UUID,
    body: ArchimateSyncApplyRequest,
    *,
    preflight: ApplyPreflight | None = None,
) -> ArchimateSyncApplyResponse:
    try:
        for _attempt in range(3):
            try:
                initial = preflight
                preflight = None
                prepared = await _read(session_factory, request, diagram_id, body, initial)
                messages: list[dict] = []
                async with session_factory() as db:
                    result = await _write(db, request, diagram_id, body, prepared, messages)
                    await db.commit()
                for message in messages:
                    event_bus.fanout(message)
                return result
            except SyncReadChangedError:
                continue
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) not in ("40001", "40P01"):
            raise
    raise HTTPException(503, "sync_retry_later")
