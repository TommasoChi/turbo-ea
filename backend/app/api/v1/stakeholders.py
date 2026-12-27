from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, path_uuid_or_404
from app.core.narrow import not_none
from app.database import get_db
from app.models.card import Card
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.schemas.common import (
    StakeholderBulkRequest,
    StakeholderBulkResponse,
    StakeholderBulkResult,
    StakeholderCreate,
    StakeholderReplaceRequest,
    StakeholderReplaceResponse,
)
from app.schemas.uuid_path import UUIDPath, parse_path_uuid
from app.services import stakeholder_service
from app.services.card_read_scope import require_card_readable
from app.services.data_quality import rescore_cards
from app.services.event_bus import event_bus
from app.services.organization_chart import require_organization_admin
from app.services.permission_service import PermissionService
from app.services.stakeholder_service import role_labels as _role_labels
from app.services.stakeholder_service import roles_for_type as _roles_for_type

router = APIRouter(tags=["stakeholders"])

_DEFAULT_ROLES = [
    {"key": "responsible", "label": "Responsible"},
    {"key": "observer", "label": "Observer"},
]


@router.get("/stakeholder-roles")
async def list_roles(
    type_key: str | None = Query(None, max_length=100, description="Filter roles by card type"),
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Return role definitions from stakeholder_role_definitions table."""
    if type_key:
        roles = await _roles_for_type(db, type_key)
        return [
            {
                "key": r["key"],
                "label": r["label"],
                # Optional: the JSONB fallback and the hardcoded defaults below
                # `_roles_for_type` carry no colour, so callers must cope with None.
                "color": r.get("color"),
                # The legacy JSONB list and the defaults carry no description.
                "description": r.get("description"),
                "translations": r.get("translations", {}),
                "is_required": r.get("is_required", False),
                # Passive roles (Observer by default) are shown apart on a card.
                "counts_for_quality": r.get("counts_for_quality", True),
            }
            for r in roles
        ]

    # Return all unique active roles across all types
    result = await db.execute(
        select(
            StakeholderRoleDefinition.key,
            StakeholderRoleDefinition.label,
            StakeholderRoleDefinition.color,
            StakeholderRoleDefinition.translations,
            StakeholderRoleDefinition.description,
        )
        .where(StakeholderRoleDefinition.is_archived == False)  # noqa: E712
        .distinct(StakeholderRoleDefinition.key)
        .order_by(StakeholderRoleDefinition.key)
    )
    return [
        {
            "key": row[0],
            "label": row[1],
            "color": row[2],
            "description": row[4],
            "translations": row[3] or {},
        }
        for row in result.all()
    ]


@router.get("/cards/{card_id}/stakeholders")
async def list_stakeholders(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "stakeholders.view")
    card_result = await db.execute(select(Card.type).where(Card.id == path_uuid_or_404(card_id)))
    card_type_key = card_result.scalar_one_or_none()
    if card_type_key is not None:
        await require_card_readable(
            db, user, path_uuid_or_404(card_id), mode="module", type_key=card_type_key
        )
    roles = await _roles_for_type(db, card_type_key) if card_type_key else _DEFAULT_ROLES
    labels = _role_labels(roles)

    result = await db.execute(
        select(Stakeholder)
        .options(selectinload(Stakeholder.user))
        .where(Stakeholder.card_id == path_uuid_or_404(card_id))
    )
    stakeholder_list = result.scalars().all()
    return [
        {
            "id": str(s.id),
            "user_id": str(s.user_id),
            "user_display_name": s.user.display_name if s.user else None,
            "user_email": s.user.email if s.user else None,
            "role": s.role,
            "role_label": labels.get(s.role, s.role),
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in stakeholder_list
    ]


@router.post("/cards/{card_id}/stakeholders", status_code=201)
async def create_stakeholder(
    card_id: UUIDPath,
    body: StakeholderCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card_uuid = path_uuid_or_404(card_id)
    await stakeholder_service.authorize_stakeholder_card(db, user, card_uuid)
    await stakeholder_service.lock_stakeholder_users(db, [uuid.UUID(body.user_id)])
    await stakeholder_service.lock_stakeholder_cards(db, [card_uuid])
    card_type_key = await require_card_readable(db, user, card_uuid, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "stakeholders.manage", card_uuid, "card.manage_stakeholders"
    ):
        raise HTTPException(403, "Not enough permissions")

    roles = await _roles_for_type(db, card_type_key)
    valid_keys = {r["key"] for r in roles}
    if body.role not in valid_keys:
        raise HTTPException(
            400,
            f"Invalid role '{body.role}'. Valid for {card_type_key}: {sorted(valid_keys)}",
        )

    # Prevent duplicate role for same user on same card
    existing = await db.execute(
        select(Stakeholder).where(
            Stakeholder.card_id == path_uuid_or_404(card_id),
            Stakeholder.user_id == uuid.UUID(body.user_id),
            Stakeholder.role == body.role,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(409, "User already has this role on this card")

    stakeholder = Stakeholder(
        card_id=path_uuid_or_404(card_id),
        user_id=uuid.UUID(body.user_id),
        role=body.role,
    )
    db.add(stakeholder)
    await db.flush()
    result = await db.execute(
        select(Stakeholder)
        .options(selectinload(Stakeholder.user))
        .where(Stakeholder.id == stakeholder.id)
    )
    stakeholder = result.scalar_one()

    labels = _role_labels(roles)
    role_label = labels.get(stakeholder.role, stakeholder.role)
    user_name = stakeholder.user.display_name if stakeholder.user else None
    await event_bus.publish(
        "stakeholder.added",
        {
            "stakeholder_id": str(stakeholder.id),
            "user_id": str(stakeholder.user_id),
            "user_display_name": user_name,
            "role": stakeholder.role,
            "role_label": role_label,
            "summary": (
                f"{user_name or stakeholder.user.email if stakeholder.user else 'User'}"
                f" · {role_label}"
            ),
        },
        db=db,
        card_id=path_uuid_or_404(card_id),
        user_id=user.id,
    )
    await rescore_cards(db, [path_uuid_or_404(card_id)])
    await db.commit()

    return {
        "id": str(stakeholder.id),
        "user_id": str(stakeholder.user_id),
        "user_display_name": user_name,
        "role": stakeholder.role,
        "role_label": role_label,
    }


@router.patch("/stakeholders/{stakeholder_id}")
async def update_stakeholder(
    stakeholder_id: UUIDPath,
    body: StakeholderCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stakeholder = await stakeholder_service.locked_assignment(
        db, path_uuid_or_404(stakeholder_id), user
    )
    card_type_key = await require_card_readable(db, user, stakeholder.card_id, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "stakeholders.manage", stakeholder.card_id, "card.manage_stakeholders"
    ):
        raise HTTPException(403, "Not enough permissions")

    card_result = await db.execute(select(Card.type).where(Card.id == stakeholder.card_id))
    card_type_key = card_result.scalar_one_or_none()
    roles = await _roles_for_type(db, card_type_key) if card_type_key else _DEFAULT_ROLES
    valid_keys = {r["key"] for r in roles}
    if body.role not in valid_keys:
        raise HTTPException(400, f"Invalid role '{body.role}'. Valid: {sorted(valid_keys)}")

    labels = _role_labels(roles)
    old_role = stakeholder.role
    if old_role != body.role:
        await stakeholder_service.require_required_holders(
            db,
            stakeholder.card_id,
            [(old_role, stakeholder.user_id)],
            added=[(body.role, stakeholder.user_id)],
        )
        # Pre-load user for the summary line.
        await db.refresh(stakeholder, attribute_names=["user"])
        user_name = stakeholder.user.display_name if stakeholder.user else None
        await event_bus.publish(
            "stakeholder.role_changed",
            {
                "stakeholder_id": str(stakeholder.id),
                "user_id": str(stakeholder.user_id),
                "user_display_name": user_name,
                "old_role": old_role,
                "old_role_label": labels.get(old_role, old_role),
                "new_role": body.role,
                "new_role_label": labels.get(body.role, body.role),
                "summary": (
                    f"{user_name or 'User'} · "
                    f"{labels.get(old_role, old_role)} → {labels.get(body.role, body.role)}"
                ),
            },
            db=db,
            card_id=stakeholder.card_id,
            user_id=user.id,
        )
        stakeholder.role = body.role
        # Swapping between two counting roles cannot move the score, but a
        # swap out of (or into) a non-counting role like observer does.
        await rescore_cards(db, [stakeholder.card_id])

    await db.commit()

    return {
        "id": str(stakeholder.id),
        "user_id": str(stakeholder.user_id),
        "role": stakeholder.role,
        "role_label": labels.get(stakeholder.role, stakeholder.role),
    }


@router.post("/stakeholders/{stakeholder_id}/replace", response_model=StakeholderReplaceResponse)
async def replace_stakeholder(
    stakeholder_id: uuid.UUID,
    body: StakeholderReplaceRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        stakeholder = await stakeholder_service.locked_assignment(
            db, stakeholder_id, user, candidate_user_ids=[body.user_id]
        )
        type_key = await require_card_readable(db, user, stakeholder.card_id, mode="module")
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(404, "Stakeholder not found") from exc
        raise
    require_organization_admin(user, type_key)
    await PermissionService.require_permission(
        db, user, "stakeholders.manage", stakeholder.card_id, "card.manage_stakeholders"
    )
    replacement = await stakeholder_service.replace_assignment(
        db, stakeholder, body.user_id, actor_id=user.id
    )
    labels = _role_labels(await _roles_for_type(db, type_key))
    await db.refresh(replacement, attribute_names=["user"])
    result = {
        "id": str(replacement.id),
        "user_id": str(replacement.user_id),
        "user_display_name": replacement.user.display_name if replacement.user else None,
        "role": replacement.role,
        "role_label": labels.get(replacement.role, replacement.role),
    }
    await db.commit()
    return result


# One answer for every address, known or not: a caller without `stakeholders.view` may not
# learn whether an address belongs to a user.
_EMAIL_LOOKUP_REFUSED = "Assigning by e-mail address requires the stakeholders.view permission"


@router.post("/stakeholders/bulk", response_model=StakeholderBulkResponse)
async def bulk_stakeholders(
    body: StakeholderBulkRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Batched add/remove of stakeholder role assignments.

    Used by the spreadsheet importer to apply `stakeholder:<role>` columns in
    one round-trip instead of two calls per row. Mirrors `POST /relations/bulk`:
    each operation independently succeeds or fails, `dry_run=true` validates
    everything inside a savepoint that is rolled back.

    Permission: `stakeholders.manage` (or the card-level
    `card.manage_stakeholders` grant), checked per referenced card.
    """
    dry_run_savepoint = await db.begin_nested() if body.dry_run else None
    can_look_up_emails = await PermissionService.has_app_permission(db, user, "stakeholders.view")

    # ---- Preload everything the ops reference in a handful of queries. ----
    card_ids: set[uuid.UUID] = set()
    user_ids: set[uuid.UUID] = set()
    emails: set[str] = set()
    parse_errors: dict[int, str] = {}
    operations = list(body.operations)
    assignment_ids: dict[int, uuid.UUID] = {}
    for i, op in enumerate(operations):
        if op.stakeholder_id is not None:
            try:
                assignment_ids[i] = parse_path_uuid(op.stakeholder_id)
            except ValueError:
                parse_errors[i] = "Invalid stakeholder_id"
            continue
        try:
            card_ids.add(parse_path_uuid(not_none(op.card_id)))
        except ValueError:
            parse_errors[i] = f"Invalid card_id: {op.card_id}"
            continue
        if op.user_id:
            try:
                user_ids.add(parse_path_uuid(op.user_id))
            except ValueError:
                parse_errors[i] = f"Invalid user_id: {op.user_id}"
        elif op.user_email:
            address = op.user_email.strip().lower()
            if can_look_up_emails or address == user.email.lower():
                emails.add(address)
            else:
                parse_errors[i] = _EMAIL_LOOKUP_REFUSED

    if assignment_ids:
        card_ids.update(
            await db.scalars(
                select(Stakeholder.card_id).where(Stakeholder.id.in_(assignment_ids.values()))
            )
        )
    card_type_by_id: dict[uuid.UUID, str] = {}
    if card_ids:
        rows = await db.execute(select(Card.id, Card.type).where(Card.id.in_(card_ids)))
        card_type_by_id = {row[0]: row[1] for row in rows.all()}
    authorized_cards: set[uuid.UUID] = set()
    authorization_errors: dict[uuid.UUID, HTTPException] = {}
    for candidate_id in sorted(card_type_by_id):
        try:
            await stakeholder_service.authorize_stakeholder_card(db, user, candidate_id)
        except HTTPException as exc:
            if card_type_by_id[candidate_id] == "Organization" and exc.status_code == 403:
                raise
            authorization_errors[candidate_id] = exc
        else:
            authorized_cards.add(candidate_id)
    membership_user_ids: set[uuid.UUID] = set()
    membership_emails: set[str] = set()
    for i, op in enumerate(operations):
        if i in parse_errors or op.action != "add" or op.card_id is None:
            continue
        if uuid.UUID(op.card_id) not in authorized_cards:
            continue
        if op.user_id:
            membership_user_ids.add(uuid.UUID(op.user_id))
        elif op.user_email:
            membership_emails.add(op.user_email.strip().lower())
    membership_email_ids: dict[str, uuid.UUID] = {}
    if membership_emails:
        rows = await db.execute(
            select(func.lower(User.email), User.id).where(
                func.lower(User.email).in_(membership_emails)
            )
        )
        membership_email_ids = dict(rows.all())
        membership_user_ids.update(membership_email_ids.values())
    await stakeholder_service.lock_stakeholder_users(db, membership_user_ids)
    await stakeholder_service.lock_stakeholder_cards(db, authorized_cards)
    unavailable_assignments: set[int] = set()
    if assignment_ids:
        live = {
            row.id: row
            for row in (
                await db.execute(
                    select(
                        Stakeholder.id, Stakeholder.card_id, Stakeholder.user_id, Stakeholder.role
                    ).where(Stakeholder.id.in_(assignment_ids.values()))
                )
            ).all()
        }
        for i, assignment_id in assignment_ids.items():
            row = live.get(assignment_id)
            if row is None or row.card_id not in card_ids:
                unavailable_assignments.add(i)
                continue
            operations[i] = operations[i].model_copy(
                update={
                    "card_id": str(row.card_id),
                    "user_id": str(row.user_id),
                    "role": row.role,
                }
            )
            user_ids.add(row.user_id)

    if card_type_by_id:
        rows = await db.execute(select(Card.id, Card.type).where(Card.id.in_(card_type_by_id)))
        card_type_by_id = {row[0]: row[1] for row in rows.all()}

    for card_uuid, type_key in card_type_by_id.items():
        if type_key == "Organization" and card_uuid in authorized_cards:
            await require_card_readable(db, user, card_uuid, mode="module", type_key=type_key)
            require_organization_admin(user, type_key)

    users_by_id: dict[uuid.UUID, User] = {}
    users_by_email: dict[str, User] = {}
    requested_user_ids = user_ids | membership_user_ids
    if requested_user_ids:
        rows = await db.execute(
            select(User)
            .where(User.id.in_(requested_user_ids))
            .execution_options(populate_existing=True)
        )
        users_by_id = {u.id: u for u in rows.scalars().all()}
    membership_users_by_email: dict[str, User] = {}
    for email, candidate_id in membership_email_ids.items():
        candidate = users_by_id.get(candidate_id)
        if candidate is not None and candidate.email.lower() == email:
            membership_users_by_email[email] = candidate
    if emails:
        rows = await db.execute(select(User).where(func.lower(User.email).in_(emails)))
        users_by_email = {u.email.lower(): u for u in rows.scalars().all()}

    roles_by_type: dict[str, dict[str, str]] = {}
    for type_key in set(card_type_by_id.values()):
        roles_by_type[type_key] = _role_labels(await _roles_for_type(db, type_key))

    perm_by_card: dict[uuid.UUID, bool] = {}

    async def _can_manage(card_uuid: uuid.UUID) -> bool:
        if card_uuid not in perm_by_card:
            perm_by_card[card_uuid] = await PermissionService.check_permission(
                db, user, "stakeholders.manage", card_uuid, "card.manage_stakeholders"
            )
        return perm_by_card[card_uuid]

    results: list[StakeholderBulkResult] = []
    added = 0
    removed = 0
    failed = 0
    # (event_type, payload, card_id) collected and published after the loop so
    # SSE fan-out only ever happens for ops that actually succeeded.
    events_to_emit: list[tuple[str, dict, uuid.UUID]] = []
    # Cards whose stakeholder set actually changed — rescored once each after
    # the loop, so a batch touching one card 50 times still scores it once.
    affected_cards: set[uuid.UUID] = set()

    for i, op in enumerate(operations):
        row_index = op.row_index if op.row_index is not None else i
        if i in unavailable_assignments:
            results.append(
                StakeholderBulkResult(
                    row_index=row_index,
                    status="error",
                    error="Stakeholder not found",
                    http_status=404,
                )
            )
            failed += 1
            continue
        if i in parse_errors:
            results.append(
                StakeholderBulkResult(row_index=row_index, status="error", error=parse_errors[i])
            )
            failed += 1
            continue

        card_uuid = uuid.UUID(not_none(op.card_id))
        role = not_none(op.role)
        type_key = card_type_by_id.get(card_uuid)
        if type_key is None:
            results.append(
                StakeholderBulkResult(
                    row_index=row_index,
                    status="error",
                    error="Stakeholder not found"
                    if op.stakeholder_id is not None
                    else "Card not found",
                    http_status=404,
                )
            )
            failed += 1
            continue
        try:
            if card_uuid in authorization_errors:
                raise authorization_errors[card_uuid]
            await require_card_readable(db, user, card_uuid, mode="module", type_key=type_key)
        except HTTPException as exc:
            unavailable = (
                "Stakeholder not found" if op.stakeholder_id is not None else "Card not found"
            )
            results.append(
                StakeholderBulkResult(
                    row_index=row_index,
                    status="error",
                    error=unavailable if exc.status_code == 404 else "Not enough permissions",
                    http_status=exc.status_code,
                )
            )
            failed += 1
            continue
        if not await _can_manage(card_uuid):
            results.append(
                StakeholderBulkResult(
                    row_index=row_index, status="error", error="Not enough permissions"
                )
            )
            failed += 1
            continue

        target: User | None
        if op.user_id:
            target = users_by_id.get(uuid.UUID(op.user_id))
        elif op.action == "add":
            target = membership_users_by_email.get((op.user_email or "").strip().lower())
        else:
            target = users_by_email.get((op.user_email or "").strip().lower())
        if target is None:
            ref = op.user_id or op.user_email
            results.append(
                StakeholderBulkResult(
                    row_index=row_index, status="error", error=f"User not found: {ref}"
                )
            )
            failed += 1
            continue

        labels = roles_by_type.get(type_key, {})
        if op.role not in labels and op.stakeholder_id is None:
            results.append(
                StakeholderBulkResult(
                    row_index=row_index,
                    status="error",
                    error=(
                        f"Invalid role '{op.role}' for {type_key}. Valid: {sorted(labels.keys())}"
                    ),
                )
            )
            failed += 1
            continue

        role_label = labels.get(role, role)
        user_name = target.display_name or target.email

        existing_result = await db.execute(
            select(Stakeholder).where(Stakeholder.id == assignment_ids[i])
            if op.stakeholder_id is not None
            else select(Stakeholder).where(
                Stakeholder.card_id == card_uuid,
                Stakeholder.user_id == target.id,
                Stakeholder.role == op.role,
            )
        )
        existing = existing_result.scalar_one_or_none()

        # Per-op savepoint so one failing flush rolls back only itself instead
        # of poisoning the whole session transaction (see relations bulk).
        op_sp = await db.begin_nested()
        op_result: StakeholderBulkResult
        op_event: tuple[str, dict, uuid.UUID] | None = None
        try:
            if op.action == "remove":
                if existing is None:
                    op_result = StakeholderBulkResult(row_index=row_index, status="noop")
                else:
                    await stakeholder_service.require_required_holders(
                        db, card_uuid, [(existing.role, existing.user_id)]
                    )
                    op_event = (
                        "stakeholder.removed",
                        {
                            "stakeholder_id": str(existing.id),
                            "user_id": str(existing.user_id),
                            "user_display_name": target.display_name,
                            "role": existing.role,
                            "role_label": role_label,
                            "summary": f"{user_name} · {role_label}",
                        },
                        card_uuid,
                    )
                    await db.delete(existing)
                    await db.flush()
                    op_result = StakeholderBulkResult(row_index=row_index, status="removed")
            else:
                if existing is not None:
                    op_result = StakeholderBulkResult(
                        row_index=row_index, status="noop", stakeholder_id=str(existing.id)
                    )
                else:
                    stakeholder = Stakeholder(card_id=card_uuid, user_id=target.id, role=op.role)
                    db.add(stakeholder)
                    await db.flush()
                    op_event = (
                        "stakeholder.added",
                        {
                            "stakeholder_id": str(stakeholder.id),
                            "user_id": str(stakeholder.user_id),
                            "user_display_name": target.display_name,
                            "role": stakeholder.role,
                            "role_label": role_label,
                            "summary": f"{user_name} · {role_label}",
                        },
                        card_uuid,
                    )
                    op_result = StakeholderBulkResult(
                        row_index=row_index, status="added", stakeholder_id=str(stakeholder.id)
                    )
            await op_sp.commit()
        except HTTPException as exc:
            await op_sp.rollback()
            detail = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            results.append(
                StakeholderBulkResult(
                    row_index=row_index,
                    status="error",
                    error=detail.get("message"),
                    error_code=detail.get("code"),
                    http_status=exc.status_code,
                )
            )
            failed += 1
            continue
        except Exception:
            await op_sp.rollback()
            results.append(
                StakeholderBulkResult(row_index=row_index, status="error", error="Operation failed")
            )
            failed += 1
            continue

        if body.dry_run:
            op_result.stakeholder_id = None
        results.append(op_result)
        if op_result.status == "added":
            added += 1
            affected_cards.add(card_uuid)
        elif op_result.status == "removed":
            removed += 1
            affected_cards.add(card_uuid)
        perm_by_card.pop(card_uuid, None)
        if op_event is not None:
            events_to_emit.append(op_event)

    if not body.dry_run:
        # Rescoring is skipped on dry-run rather than left to the savepoint
        # rollback: the ops above only ever select Card *columns*, while
        # rescoring loads the Card entity itself, and rolling the savepoint
        # back would expire it under any caller still holding a reference. The
        # preview loses nothing — it reports op outcomes, never scores.
        await rescore_cards(db, affected_cards)
        for event_type, payload, event_card_id in events_to_emit:
            await event_bus.publish(
                event_type, payload, db=db, card_id=event_card_id, user_id=user.id
            )

    if dry_run_savepoint is not None:
        await dry_run_savepoint.rollback()
    else:
        # A plain commit is correct even when every op failed: each op ran
        # inside its own savepoint and failures already rolled themselves
        # back, so an all-failed batch has nothing pending. Never call
        # session.rollback() here — it tears down the whole request
        # transaction (and, under the test harness's savepoint-rollback
        # pattern, the test fixture data with it).
        await db.commit()

    return StakeholderBulkResponse(
        results=results, added=added, removed=removed, failed=failed, dry_run=body.dry_run
    )


@router.get("/cards/{card_id}/me/observe")
async def get_my_observe_status(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return whether the current user is observing this card and whether the
    Observer role is available for the card type. Used by the one-click
    "Observe this card" toggle on the card detail page.
    """
    card_uuid = path_uuid_or_404(card_id)
    card_type_key = await require_card_readable(db, user, card_uuid, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "inventory.view", card_uuid, "card.view"
    ):
        raise HTTPException(403, "Not enough permissions")

    roles = await _roles_for_type(db, card_type_key)
    observer_role_available = any(r["key"] == "observer" for r in roles)

    existing = await db.execute(
        select(Stakeholder.id).where(
            Stakeholder.card_id == card_uuid,
            Stakeholder.user_id == user.id,
            Stakeholder.role == "observer",
        )
    )
    is_observer = existing.scalar_one_or_none() is not None
    return {
        "is_observer": is_observer,
        "observer_role_available": observer_role_available,
    }


@router.post("/cards/{card_id}/me/observe", status_code=201)
async def add_me_as_observer(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """One-click self-assignment as Observer.

    Carve-out from the regular create-stakeholder flow: any user with view
    access on the card can add themselves as Observer, even without the
    `stakeholders.manage` permission. The route hardcodes `role="observer"`
    and `user_id=self`, so it cannot be used to promote anyone else or to
    assign any other role.

    Idempotent: a second call returns the existing row.
    """
    card_uuid = path_uuid_or_404(card_id)
    await stakeholder_service.authorize_stakeholder_card(db, user, card_uuid, manage=False)
    await stakeholder_service.lock_stakeholder_users(db, [user.id])
    await stakeholder_service.lock_stakeholder_cards(db, [card_uuid])
    card_type_key = await require_card_readable(db, user, card_uuid, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "inventory.view", card_uuid, "card.view"
    ):
        raise HTTPException(403, "Not enough permissions")

    roles = await _roles_for_type(db, card_type_key)
    if not any(r["key"] == "observer" for r in roles):
        raise HTTPException(
            409,
            detail={
                "code": "observer_role_unavailable",
                "message": "The Observer role is not defined for this card type.",
            },
        )

    existing_result = await db.execute(
        select(Stakeholder)
        .options(selectinload(Stakeholder.user))
        .where(
            Stakeholder.card_id == card_uuid,
            Stakeholder.user_id == user.id,
            Stakeholder.role == "observer",
        )
    )
    existing = existing_result.scalar_one_or_none()
    labels = _role_labels(roles)
    role_label = labels.get("observer", "Observer")
    if existing:
        return {
            "id": str(existing.id),
            "user_id": str(existing.user_id),
            "user_display_name": existing.user.display_name if existing.user else None,
            "role": existing.role,
            "role_label": role_label,
        }

    stakeholder = Stakeholder(card_id=card_uuid, user_id=user.id, role="observer")
    db.add(stakeholder)
    await db.flush()
    result = await db.execute(
        select(Stakeholder)
        .options(selectinload(Stakeholder.user))
        .where(Stakeholder.id == stakeholder.id)
    )
    stakeholder = result.scalar_one()
    user_name = stakeholder.user.display_name if stakeholder.user else None
    await event_bus.publish(
        "stakeholder.added",
        {
            "stakeholder_id": str(stakeholder.id),
            "user_id": str(stakeholder.user_id),
            "user_display_name": user_name,
            "role": stakeholder.role,
            "role_label": role_label,
            "summary": (
                f"{user_name or stakeholder.user.email if stakeholder.user else 'User'}"
                f" · {role_label}"
            ),
        },
        db=db,
        card_id=card_uuid,
        user_id=user.id,
    )
    # `observer` ships with counts_for_quality off, so this is normally a
    # no-op — but an admin may have turned it on for their instance.
    await rescore_cards(db, [card_uuid])
    await db.commit()
    return {
        "id": str(stakeholder.id),
        "user_id": str(stakeholder.user_id),
        "user_display_name": user_name,
        "role": stakeholder.role,
        "role_label": role_label,
    }


@router.delete("/cards/{card_id}/me/observe", status_code=204)
async def remove_me_as_observer(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """One-click removal of self-assigned Observer role.

    Idempotent: returns 204 even when no row existed. Does not require the
    Observer role to still be active on the card type — stale subscriptions
    must always be removable.
    """
    card_uuid = path_uuid_or_404(card_id)
    await stakeholder_service.authorize_stakeholder_card(db, user, card_uuid, manage=False)
    await stakeholder_service.lock_stakeholder_cards(db, [card_uuid])
    card_type_key = await require_card_readable(db, user, card_uuid, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "inventory.view", card_uuid, "card.view"
    ):
        raise HTTPException(403, "Not enough permissions")

    result = await db.execute(
        select(Stakeholder)
        .options(selectinload(Stakeholder.user))
        .where(
            Stakeholder.card_id == card_uuid,
            Stakeholder.user_id == user.id,
            Stakeholder.role == "observer",
        )
    )
    stakeholder = result.scalar_one_or_none()
    if not stakeholder:
        return

    await stakeholder_service.require_required_holders(
        db, card_uuid, [(stakeholder.role, stakeholder.user_id)]
    )

    roles = await _roles_for_type(db, card_type_key)
    labels = _role_labels(roles)
    role_label = labels.get(stakeholder.role, stakeholder.role)
    user_name = stakeholder.user.display_name if stakeholder.user else None
    await event_bus.publish(
        "stakeholder.removed",
        {
            "stakeholder_id": str(stakeholder.id),
            "user_id": str(stakeholder.user_id),
            "user_display_name": user_name,
            "role": stakeholder.role,
            "role_label": role_label,
            "summary": f"{user_name or 'User'} · {role_label}",
        },
        db=db,
        card_id=card_uuid,
        user_id=user.id,
    )
    await db.delete(stakeholder)
    # Flush the delete first so the scorer's existence check does not still
    # see the row it is about to remove.
    await db.flush()
    await rescore_cards(db, [card_uuid])
    await db.commit()


@router.delete("/stakeholders/{stakeholder_id}", status_code=204)
async def delete_stakeholder(
    stakeholder_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stakeholder = await stakeholder_service.locked_assignment(
        db, path_uuid_or_404(stakeholder_id), user
    )
    card_type_key = await require_card_readable(db, user, stakeholder.card_id, mode="module")
    require_organization_admin(user, card_type_key)
    if not await PermissionService.check_permission(
        db, user, "stakeholders.manage", stakeholder.card_id, "card.manage_stakeholders"
    ):
        raise HTTPException(403, "Not enough permissions")

    await stakeholder_service.require_required_holders(
        db, stakeholder.card_id, [(stakeholder.role, stakeholder.user_id)]
    )

    # Capture context for the history event before the row is gone.
    await db.refresh(stakeholder, attribute_names=["user"])
    card_result = await db.execute(select(Card.type).where(Card.id == stakeholder.card_id))
    card_type_key = card_result.scalar_one_or_none()
    roles = await _roles_for_type(db, card_type_key) if card_type_key else _DEFAULT_ROLES
    labels = _role_labels(roles)
    user_name = stakeholder.user.display_name if stakeholder.user else None
    await event_bus.publish(
        "stakeholder.removed",
        {
            "stakeholder_id": str(stakeholder.id),
            "user_id": str(stakeholder.user_id),
            "user_display_name": user_name,
            "role": stakeholder.role,
            "role_label": labels.get(stakeholder.role, stakeholder.role),
            "summary": (
                f"{user_name or 'User'} · {labels.get(stakeholder.role, stakeholder.role)}"
            ),
        },
        db=db,
        card_id=stakeholder.card_id,
        user_id=user.id,
    )
    card_id = stakeholder.card_id
    await db.delete(stakeholder)
    await db.flush()
    await rescore_cards(db, [card_id])
    await db.commit()
