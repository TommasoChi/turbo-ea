"""Workspace-local Organization chart review and activation."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.app_settings import AppSettings
from app.models.card import Card
from app.models.user import User
from app.schemas.organization_cone_settings import (
    OrganizationConeReviewResponse,
    OrganizationConeRootResponse,
    OrganizationConeRootUpdate,
    OrganizationConeSettingsUpdate,
)
from app.services.card_read_scope import CardReadScope
from app.services.card_search import card_search_filter, card_search_rank
from app.services.card_write_service import _subscriber_ids
from app.services.event_bus import event_bus
from app.services.organization_chart import require_organization_admin
from app.services.organization_cones import organization_cones_enabled


async def review_roots(
    db: AsyncSession,
    user: User,
    *,
    offset: int,
    limit: int,
    include_confirmed: bool = False,
    search: str | None = None,
) -> OrganizationConeReviewResponse:
    require_organization_admin(user, "Organization")
    scope = await CardReadScope.load(db, user)
    conditions = (
        Card.type == "Organization",
        Card.status == "ACTIVE",
        Card.parent_id.is_(None),
        Card.organization_cone_state.in_(
            ("unconfirmed_root", "connected") if include_confirmed else ("unconfirmed_root",)
        ),
        *scope.where(Card, mode="module"),
    )
    if search:
        conditions += (card_search_filter(search, in_description=False),)
    total = await db.scalar(select(func.count()).select_from(Card).where(*conditions))
    query = select(Card.id, Card.name, Card.organization_cone_state).where(*conditions)
    if search:
        query = query.order_by(card_search_rank(search))
    roots = (await db.execute(query.order_by(Card.name, Card.id).offset(offset).limit(limit))).all()
    return OrganizationConeReviewResponse(
        enabled=await organization_cones_enabled(db),
        roots=[
            OrganizationConeRootResponse(
                id=row.id, name=row.name, confirmed=row.organization_cone_state == "connected"
            )
            for row in roots
        ],
        total=total or 0,
    )


async def update_root(
    db: AsyncSession,
    user: User,
    root_id: UUID,
    payload: OrganizationConeRootUpdate,
    *,
    deferred_messages: list[dict[str, Any]] | None = None,
    deferred_notifications: list[dict[str, Any]] | None = None,
) -> list[tuple[bool, bool]]:
    """Change validated roots atomically; the caller audits the returned changes and commits."""
    require_organization_admin(user, "Organization")
    replacement_id = payload.replacement_root_id
    ids = {root_id}
    if replacement_id is not None:
        ids.add(replacement_id)
    scope = await CardReadScope.load(db, user)
    cards = {
        card.id: card
        for card in (
            await db.scalars(
                select(Card)
                .where(Card.id.in_(ids), *scope.where(Card, mode="module"))
                .order_by(Card.id)
                # Protect root edits without blocking concurrent Parent FK checks.
                .with_for_update(key_share=True)
                .execution_options(populate_existing=True)
            )
        ).all()
    }
    if len(cards) != len(ids):
        raise HTTPException(404, "Organization root not found")
    if replacement_id == root_id:
        raise HTTPException(400, "The replacement must be a different Organization root")
    for card in cards.values():
        if (
            card.type != "Organization"
            or card.status != "ACTIVE"
            or card.parent_id is not None
            or card.organization_cone_state not in ("connected", "unconfirmed_root")
        ):
            raise HTTPException(400, "This action requires an active Organization root")
    source = cards[root_id]
    if replacement_id is not None and source.organization_cone_state != "connected":
        raise HTTPException(409, "The current root is no longer confirmed; refresh and try again")
    proposed = [(source, payload.confirmed)]
    if replacement_id is not None:
        proposed.append((cards[replacement_id], True))
    changes = []
    for card, confirmed in proposed:
        old = card.organization_cone_state
        new = "connected" if confirmed else "unconfirmed_root"
        if old == new:
            continue
        card.organization_cone_state = new
        card.updated_by = user.id
        changes.append((old == "connected", confirmed))
        await event_bus.publish(
            "card.updated",
            {"id": str(card.id), "changes": {"organization_cone_state": {"old": old, "new": new}}},
            db=db,
            card_id=card.id,
            user_id=user.id,
            deferred_messages=deferred_messages,
        )
        if deferred_notifications is not None:
            for subscriber_id in await _subscriber_ids(db, card.id, exclude=user.id):
                deferred_notifications.append(
                    {
                        "user_id": subscriber_id,
                        "card_id": card.id,
                        "title": f"{card.name} Updated",
                        "message": (
                            f'{user.display_name} updated "{card.name}" (organization_cone_state)'
                        ),
                        "link": f"/cards/{card.id}",
                        "data": {"changes": ["organization_cone_state"]},
                    }
                )
    return changes


async def set_enabled(
    db: AsyncSession, user: User, payload: OrganizationConeSettingsUpdate
) -> bool:
    """Return the previous effective value; the caller audits and commits."""
    require_organization_admin(user, "Organization")
    if payload.enabled and payload.reviewed is not True:
        raise HTTPException(400, "Enabling Organization visibility cones requires chart review")
    await db.execute(
        insert(AppSettings)
        .values(id="default", general_settings={}, email_settings={})
        .on_conflict_do_nothing(index_elements=["id"])
    )
    row = (
        await db.execute(
            select(AppSettings)
            .where(AppSettings.id == "default")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    old = row.organization_visibility_cones
    await db.execute(
        update(AppSettings)
        .where(AppSettings.id == "default")
        .values(organization_visibility_cones=payload.enabled)
        .execution_options(synchronize_session=False)
    )
    await db.refresh(row, ["organization_visibility_cones"])
    return old
