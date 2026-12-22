"""Stakeholder role assignment — helpers shared by the REST routes and the
SDK data bridge, so an extension assigning a role validates it against
exactly the definitions the app's own picker offers."""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import default_stakeholder_permissions
from app.core.user_eligibility import eligible_stakeholder_user
from app.models.card import Card
from app.models.card_type import CardType
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.user import User
from app.schemas.card import CardCreate, CardStakeholderInput
from app.services.data_quality import rescore_cards
from app.services.event_bus import event_bus, request_impersonation
from app.services.permission_service import PermissionService


async def lock_stakeholder_users(
    db: AsyncSession, user_ids: Iterable[uuid.UUID], *, for_account_change: bool = False
) -> None:
    ids = sorted(set(user_ids))
    for start in range(0, len(ids), 500):
        statement = select(User.id).where(User.id.in_(ids[start : start + 500])).order_by(User.id)
        statement = (
            statement.with_for_update(key_share=True)
            if for_account_change
            else statement.with_for_update(read=True)
        )
        with db.no_autoflush:
            await db.execute(statement)


async def lock_stakeholder_cards(db: AsyncSession, card_ids: Iterable[uuid.UUID]) -> None:
    ids = sorted(set(card_ids))
    for start in range(0, len(ids), 500):
        await db.execute(
            select(Card.id)
            .where(Card.id.in_(ids[start : start + 500]))
            .order_by(Card.id)
            .with_for_update(key_share=True)
        )


async def authorize_stakeholder_card(
    db: AsyncSession, actor: User, card_id: uuid.UUID, *, manage: bool = True
) -> str:
    from app.services.card_read_scope import require_card_readable
    from app.services.organization_chart import require_organization_admin

    type_key = await require_card_readable(db, actor, card_id, mode="module")
    require_organization_admin(actor, type_key)
    if manage:
        await PermissionService.require_permission(
            db, actor, "stakeholders.manage", card_id, "card.manage_stakeholders"
        )
    else:
        await PermissionService.require_permission(
            db, actor, "inventory.view", card_id, "card.view"
        )
    return type_key


async def locked_assignment(
    db: AsyncSession,
    stakeholder_id: uuid.UUID,
    actor: User,
    *,
    candidate_user_ids: Iterable[uuid.UUID] = (),
) -> Stakeholder:
    card_id = await db.scalar(select(Stakeholder.card_id).where(Stakeholder.id == stakeholder_id))
    if card_id is None:
        raise HTTPException(404, "Stakeholder not found")
    await authorize_stakeholder_card(db, actor, card_id)
    await lock_stakeholder_users(db, candidate_user_ids)
    await lock_stakeholder_cards(db, [card_id])
    stakeholder = await db.scalar(
        select(Stakeholder)
        .where(Stakeholder.id == stakeholder_id)
        .execution_options(populate_existing=True)
    )
    if stakeholder is None:
        raise HTTPException(404, "Stakeholder not found")
    return stakeholder


async def require_required_holders(
    db: AsyncSession,
    card_id: uuid.UUID,
    removed: Iterable[tuple[str, uuid.UUID]],
    *,
    added: Iterable[tuple[str, uuid.UUID]] = (),
    now: datetime | None = None,
) -> None:
    """Check the final set under the caller's card lock, using live definitions."""
    removed_set, added_set = set(removed), set(added)
    if not removed_set:
        return
    required = set(
        await db.scalars(
            select(StakeholderRoleDefinition.key)
            .join(Card, Card.type == StakeholderRoleDefinition.card_type_key)
            .where(
                Card.id == card_id,
                StakeholderRoleDefinition.key.in_({role for role, _ in removed_set}),
                StakeholderRoleDefinition.is_required.is_(True),
                StakeholderRoleDefinition.is_archived.is_(False),
                StakeholderRoleDefinition.is_position_role.is_(False),
            )
        )
    )
    if not required:
        return
    instant = now or datetime.now(UTC)
    current = set(
        (
            await db.execute(
                select(Stakeholder.role, Stakeholder.user_id)
                .join(User, User.id == Stakeholder.user_id)
                .where(
                    Stakeholder.card_id == card_id,
                    Stakeholder.role.in_(required),
                    eligible_stakeholder_user(instant),
                )
            )
        ).all()
    )
    if added_set:
        eligible_ids = set(
            await db.scalars(
                select(User.id).where(
                    User.id.in_({user_id for _, user_id in added_set}),
                    eligible_stakeholder_user(instant),
                )
            )
        )
        added_set = {(role, uid) for role, uid in added_set if uid in eligible_ids}
    final = (current - removed_set) | added_set
    if {role for role, _ in current} - {role for role, _ in final}:
        raise HTTPException(
            409,
            detail={
                "code": "required_stakeholder_last_holder",
                "message": "Replace the last eligible holder of a required stakeholder role.",
            },
        )


async def replace_assignment(
    db: AsyncSession,
    stakeholder: Stakeholder,
    replacement_id: uuid.UUID,
    *,
    actor_id: uuid.UUID,
) -> Stakeholder:
    if replacement_id == stakeholder.user_id:
        return stakeholder
    now = datetime.now(UTC)
    target = await db.scalar(
        select(User).where(User.id == replacement_id, eligible_stakeholder_user(now))
    )
    if target is None:
        raise HTTPException(422, "Stakeholder user is not eligible")
    type_key = await db.scalar(select(Card.type).where(Card.id == stakeholder.card_id))
    if type_key is None:
        raise HTTPException(404, "Card not found")
    definition = await db.scalar(
        select(StakeholderRoleDefinition)
        .where(
            StakeholderRoleDefinition.card_type_key == type_key,
            StakeholderRoleDefinition.key == stakeholder.role,
        )
        .execution_options(populate_existing=True)
    )
    if definition is None:
        role_label = role_labels(await roles_for_type(db, type_key)).get(stakeholder.role)
    else:
        role_label = None if definition.is_archived else definition.label
    if role_label is None:
        raise HTTPException(422, "Stakeholder role is unavailable for this card type")
    await require_required_holders(
        db,
        stakeholder.card_id,
        [(stakeholder.role, stakeholder.user_id)],
        added=[(stakeholder.role, replacement_id)],
        now=now,
    )
    target_assignment = await find_assignment(
        db, stakeholder.card_id, replacement_id, stakeholder.role
    )
    if target_assignment is None:
        target_assignment = Stakeholder(
            card_id=stakeholder.card_id, user_id=replacement_id, role=stakeholder.role
        )
        db.add(target_assignment)
        await db.flush()
        await publish_stakeholder_event(
            db,
            "stakeholder.added",
            target_assignment,
            role_label=role_label,
            user_display_name=target.display_name,
            actor_id=actor_id,
        )
    original_person = await db.get(User, stakeholder.user_id)
    await publish_stakeholder_event(
        db,
        "stakeholder.removed",
        stakeholder,
        role_label=role_label,
        user_display_name=original_person.display_name if original_person else None,
        actor_id=actor_id,
    )
    card_id = stakeholder.card_id
    await db.delete(stakeholder)
    await db.flush()
    await rescore_cards(db, [card_id], now=now)
    return target_assignment


async def _require_creation_management(
    db: AsyncSession, actor: User, body: CardCreate, *, fresh: bool = False
) -> None:
    if not await PermissionService.has_app_permission(
        db,
        actor,
        "stakeholders.manage",
        card_type_key=body.type,
        subtype=body.subtype,
        fresh=fresh,
    ):
        raise HTTPException(
            403,
            detail={
                "code": "stakeholder_assignment_permission_required",
                "message": "Managing stakeholders is required for optional or additional holders",
            },
        )


async def validate_creation_stakeholders(
    db: AsyncSession, actor: User, body: CardCreate
) -> list[tuple[StakeholderRoleDefinition, User]]:
    """Validate the whole proposal before any new card can grant authority."""
    if body.type != "Organization" and "position_responsible_user_id" in body.model_fields_set:
        raise HTTPException(422, "Responsible nomination is only valid for Organization")
    assignments = list(body.stakeholders)
    pairs = {(entry.role, entry.user_id) for entry in assignments}
    if len(pairs) != len(assignments):
        raise HTTPException(422, "Duplicate stakeholder assignment")
    if body.position_responsible_user_id is not None:
        nominee_id = body.position_responsible_user_id
        if any(
            entry.role == "responsible" and entry.user_id != nominee_id for entry in assignments
        ):
            raise HTTPException(422, "Conflicting responsible nominations")
        if ("responsible", nominee_id) not in pairs:
            assignments.append(CardStakeholderInput(role="responsible", user_id=nominee_id))
    if not assignments:
        return []

    role_keys = {entry.role for entry in assignments}
    definitions = {
        definition.key: definition
        for definition in await db.scalars(
            select(StakeholderRoleDefinition).where(
                StakeholderRoleDefinition.card_type_key == body.type,
                StakeholderRoleDefinition.key.in_(role_keys),
                StakeholderRoleDefinition.is_archived.is_(False),
            )
        )
    }
    if definitions.keys() != role_keys:
        raise HTTPException(422, "Stakeholder role is unavailable for this card type")

    counts = Counter(entry.role for entry in assignments)
    needs_ordinary_authority = any(
        not definitions[key].is_required or count > 1 for key, count in counts.items()
    )
    if needs_ordinary_authority:
        await _require_creation_management(db, actor, body)
    user_ids = {entry.user_id for entry in assignments}
    await lock_stakeholder_users(db, user_ids | {actor.id})
    now = datetime.now(UTC)
    people = {
        person.id: person
        for person in await db.scalars(
            select(User)
            .where(User.id.in_(user_ids | {actor.id}), eligible_stakeholder_user(now))
            .execution_options(populate_existing=True)
        )
    }
    live_actor = people.get(actor.id)
    if live_actor is None:
        raise HTTPException(403, "Insufficient permissions")
    from app.services.organization_chart import require_organization_admin

    require_organization_admin(live_actor, body.type)
    impersonation = request_impersonation.get()
    if impersonation is not None and impersonation[0] == str(live_actor.id):
        effective_role = await db.scalar(
            select(Role.key).where(Role.key == impersonation[1], Role.is_archived.is_(False))
        )
        token = request_impersonation.set(None)
        try:
            can_impersonate = await PermissionService.has_app_permission(
                db, live_actor, "admin.impersonate", fresh=True
            )
        finally:
            request_impersonation.reset(token)
        if (
            not can_impersonate
            or effective_role is None
            or effective_role in ("admin", live_actor.role)
        ):
            raise HTTPException(403, "Insufficient permissions")
    if not await PermissionService.has_app_permission(
        db,
        live_actor,
        "inventory.create",
        card_type_key=body.type,
        subtype=body.subtype,
        fresh=True,
    ):
        raise HTTPException(403, "Insufficient permissions")
    if needs_ordinary_authority:
        await _require_creation_management(db, live_actor, body, fresh=True)
    candidates = {user_id: person for user_id, person in people.items() if user_id in user_ids}
    if candidates.keys() != user_ids:
        raise HTTPException(422, "Stakeholder user is not eligible")

    return [(definitions[entry.role], candidates[entry.user_id]) for entry in assignments]


async def assign_creation_stakeholders(
    db: AsyncSession,
    card: Card,
    assignments: list[tuple[StakeholderRoleDefinition, User]],
    *,
    actor_id: uuid.UUID,
) -> None:
    """Write validated first assignments and events in the caller's transaction."""
    for definition, person in assignments:
        stakeholder = Stakeholder(card_id=card.id, user_id=person.id, role=definition.key)
        db.add(stakeholder)
        await db.flush()
        await publish_stakeholder_event(
            db,
            "stakeholder.added",
            stakeholder,
            role_label=definition.label,
            user_display_name=person.display_name,
            actor_id=actor_id,
        )
    if assignments:
        await rescore_cards(db, [card.id])


# The roles a card type gets when nobody names any: what a custom type is
# created with, and what the picker falls back to for a type without either.
DEFAULT_STAKEHOLDER_ROLES: tuple[dict, ...] = (
    {"key": "responsible", "label": "Responsible"},
    {"key": "observer", "label": "Observer"},
)

# Passive roles that never fill a card's data-quality stakeholders slot, as the
# seed defines the built-in ``observer``.
_NON_COUNTING_ROLES = frozenset({"observer"})


async def ensure_role_definitions(
    db: AsyncSession, type_key: str, roles: list[dict] | tuple[dict, ...]
) -> list[str]:
    """Give a card type a ``stakeholder_role_definitions`` row for each role.

    A role only grants permissions, and only stays in the picker once the type
    has any definition row, when it has a row of its own. A type created with
    its roles in the legacy ``card_types.stakeholder_roles`` list alone showed
    them through the picker's fallback and lost them all the moment an admin
    added a first role (#1437). Every path that creates a card type outside
    the seed calls this.

    Keys the type already has (archived included) are left alone; entries
    without a usable key are skipped. Flushes, never commits. Returns the keys
    it added.
    """
    existing = set(
        (
            await db.execute(
                select(StakeholderRoleDefinition.key).where(
                    StakeholderRoleDefinition.card_type_key == type_key
                )
            )
        ).scalars()
    )
    built_in = await db.scalar(select(CardType.built_in).where(CardType.key == type_key))
    added: list[str] = []
    for idx, role in enumerate(roles):
        if not isinstance(role, dict):
            continue
        key = role.get("key")
        if not isinstance(key, str) or not key or len(key) > 50 or key in existing:
            continue
        label = role.get("label")
        label = label if isinstance(label, str) and label.strip() else key
        db.add(
            StakeholderRoleDefinition(
                card_type_key=type_key,
                key=key,
                label=label[:200],
                permissions=default_stakeholder_permissions(
                    type_key, key, built_in=built_in is True
                ),
                sort_order=idx,
                counts_for_quality=key not in _NON_COUNTING_ROLES,
                translations={},
            )
        )
        existing.add(key)
        added.append(key)
    if added:
        await db.flush()
    return added


def validate_role_order(current_keys: list[str], requested: list[str]) -> list[str]:
    """``requested`` when it lists every one of a type's role keys exactly once.

    A reorder may never drop or double a role (archived ones included), the
    rule the category order follows. Raises ``ValueError`` otherwise.
    """
    order = list(requested)
    if len(order) != len(set(order)):
        raise ValueError("The order lists a stakeholder role more than once")
    if set(order) != set(current_keys):
        raise ValueError("The order must list every stakeholder role of the type once")
    return order


def _definition_role(s: StakeholderRoleDefinition) -> dict:
    """One role as the pickers list it, from its definition row."""
    return {
        "key": s.key,
        "label": s.label,
        "color": s.color,
        "description": s.description,
        "translations": s.translations or {},
        "is_required": s.is_required,
        "counts_for_quality": s.counts_for_quality,
    }


def _fallback_roles(legacy: list | None) -> list[dict]:
    """The roles of a type with no definition row: its legacy JSONB list, else
    the two built-in defaults."""
    fallback = list(legacy) if legacy else [dict(r) for r in DEFAULT_STAKEHOLDER_ROLES]
    # Rows with no definition carry no flags: treat them as the seed treats the
    # same keys, so a card still shows Observer apart from the owners.
    # Nor is one required: a requirement lives on a definition row alone (the
    # scorer reads nothing else), so a legacy entry never claims one.
    return [
        {
            **r,
            # (A malformed entry's key may be unhashable: test it as a string.)
            "counts_for_quality": r.get(
                "counts_for_quality",
                not (isinstance(r.get("key"), str) and r["key"] in _NON_COUNTING_ROLES),
            ),
            "is_required": False,
        }
        for r in fallback
        if isinstance(r, dict)
    ]


def _active_definitions():
    return (
        select(StakeholderRoleDefinition)
        .where(StakeholderRoleDefinition.is_archived == False)  # noqa: E712
        # ``key`` breaks a tie the same way in both readers (and as the admin
        # panel's list does), so equal sort orders never come back shuffled.
        .order_by(StakeholderRoleDefinition.sort_order, StakeholderRoleDefinition.key)
    )


async def roles_for_type(db: AsyncSession, type_key: str) -> list[dict]:
    """Active stakeholder roles of a card type, from
    ``stakeholder_role_definitions`` (falling back to the card type's legacy
    JSONB list, then to the two built-in defaults)."""
    result = await db.execute(
        _active_definitions().where(StakeholderRoleDefinition.card_type_key == type_key)
    )
    srds: Sequence[StakeholderRoleDefinition] = result.scalars().all()
    if srds:
        return [_definition_role(s) for s in srds]
    legacy = await db.execute(select(CardType.stakeholder_roles).where(CardType.key == type_key))
    return _fallback_roles(legacy.scalar_one_or_none())


async def roles_by_type(db: AsyncSession) -> dict[str, list[dict]]:
    """``{type_key: roles}`` for every non-hidden card type, each list exactly
    what ``roles_for_type`` returns for that type — in two queries, not one
    per type. Keys follow the metamodel's type order."""
    types = (
        await db.execute(
            select(CardType.key, CardType.stakeholder_roles)
            .where(CardType.is_hidden == False)  # noqa: E712
            .order_by(CardType.sort_order, CardType.key)
        )
    ).all()
    keys = [key for key, _ in types]
    defined: dict[str, list[dict]] = {}
    if keys:
        srds: Iterable[StakeholderRoleDefinition] = (
            await db.execute(
                _active_definitions().where(StakeholderRoleDefinition.card_type_key.in_(keys))
            )
        ).scalars()
        for s in srds:
            defined.setdefault(s.card_type_key, []).append(_definition_role(s))
    return {key: defined.get(key) or _fallback_roles(legacy) for key, legacy in types}


def role_labels(roles: list[dict]) -> dict[str, str]:
    return {r["key"]: r["label"] for r in roles}


def role_label_for(labels_by_type: dict[str, dict[str, str]], type_key: str, role_key: str) -> str:
    """The label of ``role_key`` on ``type_key`` in a ``{type key: role_labels(...)}``
    map; the key itself when the map has no such type or the type no such role."""
    return labels_by_type.get(type_key, {}).get(role_key, role_key)


async def publish_stakeholder_event(
    db: AsyncSession,
    event_type: str,
    stakeholder: Stakeholder,
    *,
    role_label: str,
    user_display_name: str | None,
    actor_id: uuid.UUID | None,
    extra: dict | None = None,
    deferred_messages: list[dict] | None = None,
) -> None:
    payload = {
        "stakeholder_id": str(stakeholder.id),
        "user_id": str(stakeholder.user_id),
        "user_display_name": user_display_name,
        "role": stakeholder.role,
        "role_label": role_label,
        "summary": f"{user_display_name or 'User'} · {role_label}",
    }
    if extra:
        payload.update(extra)
    await event_bus.publish(
        event_type,
        payload,
        db=db,
        card_id=stakeholder.card_id,
        user_id=actor_id,
        deferred_messages=deferred_messages,
    )


async def find_assignment(
    db: AsyncSession, card_id: uuid.UUID, user_id: uuid.UUID, role: str
) -> Stakeholder | None:
    return (
        await db.execute(
            select(Stakeholder).where(
                Stakeholder.card_id == card_id,
                Stakeholder.user_id == user_id,
                Stakeholder.role == role,
            )
        )
    ).scalar_one_or_none()


async def rescore_after_stakeholder_change(db: AsyncSession, card_id: uuid.UUID) -> None:
    """Roles that count for quality move the score the moment they change."""
    await rescore_cards(db, [card_id])


class StakeholderWriteError(ValueError):
    """A stakeholder write the data refuses; the message says why."""

    def __init__(self, message: str, *, code: str = "invalid"):
        super().__init__(message)
        self.code = code


async def require_eligible_stakeholder_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    result = (
        await db.execute(
            select(User, eligible_stakeholder_user(datetime.now(UTC)))
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )
    ).one_or_none()
    if result is None:
        raise StakeholderWriteError(f"User {user_id} not found", code="not_found")
    user, eligible = result
    if not user.is_active:
        raise StakeholderWriteError(f"User {user_id} is deactivated", code="inactive_user")
    if not eligible:
        raise StakeholderWriteError(f"User {user_id} has expired", code="expired_user")
    return user


async def assign_stakeholder(
    db: AsyncSession,
    *,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_id: uuid.UUID | None,
    check_card_type: Callable[[str], None],
    event_extra: dict | None = None,
) -> tuple[Stakeholder, bool]:
    """Assign a role under the user and card locks: the row, and whether it is new.

    ``check_card_type`` is called with the card's type before and after the locks and
    raises to refuse it. ``event_extra`` is merged into the event's extra. Flushes,
    never commits.
    """
    card = (await db.execute(select(Card).where(Card.id == card_id))).scalar_one_or_none()
    if card is None:
        raise StakeholderWriteError(f"Card {card_id} not found")
    check_card_type(card.type)
    await lock_stakeholder_users(db, [user_id])
    await lock_stakeholder_cards(db, [card_id])
    await db.refresh(card)
    check_card_type(card.type)
    if card.status == "ARCHIVED":
        raise StakeholderWriteError(f"Card {card_id} is archived")
    user = await require_eligible_stakeholder_user(db, user_id)
    roles = await roles_for_type(db, card.type)
    labels = role_labels(roles)
    if role not in labels:
        raise StakeholderWriteError(
            f"Invalid role {role!r} for {card.type} (one of: {', '.join(sorted(labels))})"
        )
    existing = await find_assignment(db, card_id, user_id, role)
    if existing is not None:
        return existing, False
    row = Stakeholder(card_id=card_id, user_id=user_id, role=role)
    db.add(row)
    await db.flush()
    await publish_stakeholder_event(
        db,
        "stakeholder.added",
        row,
        role_label=labels[role],
        user_display_name=user.display_name,
        actor_id=actor_id,
        extra=event_extra,
    )
    await rescore_after_stakeholder_change(db, card_id)
    return row, True


async def remove_stakeholder(
    db: AsyncSession,
    *,
    card_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str,
    actor_id: uuid.UUID | None,
    check_card_type: Callable[[str], None],
    event_extra: dict | None = None,
) -> bool:
    """Remove a role holder under the card lock; True when a row went.

    Refuses to remove the last eligible holder of a required role by raising
    ``HTTPException(409)`` (detail code ``required_stakeholder_last_holder``) from
    ``require_required_holders``, not ``StakeholderWriteError``. Flushes, never commits.
    """
    card = (await db.execute(select(Card).where(Card.id == card_id))).scalar_one_or_none()
    if card is not None:
        check_card_type(card.type)
    await lock_stakeholder_cards(db, [card_id])
    row = await find_assignment(db, card_id, user_id, role)
    if row is None:
        return False
    if card is not None:
        await db.refresh(card)
        check_card_type(card.type)
    await require_required_holders(db, card_id, [(role, user_id)])
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    roles = await roles_for_type(db, card.type) if card else []
    labels = role_labels(roles)
    await publish_stakeholder_event(
        db,
        "stakeholder.removed",
        row,
        role_label=labels.get(role, role),
        user_display_name=user.display_name if user else None,
        actor_id=actor_id,
        extra=event_extra,
    )
    await db.delete(row)
    await db.flush()
    await rescore_after_stakeholder_change(db, card_id)
    return True


async def remove_user_assignments(
    db: AsyncSession,
    users: list[User],
    *,
    actor_id: uuid.UUID | None,
    deferred_messages: list[dict],
) -> set[uuid.UUID]:
    """Record removals before the caller deletes users and rescores after cascade."""
    names = {u.id: u.display_name for u in users}
    if not names:
        return set()
    rows = (
        await db.execute(
            select(Stakeholder, Card.type)
            .join(Card)  # stakeholders has one foreign key to cards
            .where(Stakeholder.user_id.in_(names))
            .order_by(Stakeholder.card_id, Stakeholder.role, Stakeholder.user_id)
        )
    ).all()
    if not rows:
        return set()
    labels_by_type = {key: role_labels(roles) for key, roles in (await roles_by_type(db)).items()}
    for row, type_key in rows:
        await publish_stakeholder_event(
            db,
            "stakeholder.removed",
            row,
            role_label=role_label_for(labels_by_type, type_key, row.role),
            user_display_name=names[row.user_id],
            actor_id=actor_id,
            deferred_messages=deferred_messages,
        )
    return {row.card_id for row, _ in rows}
