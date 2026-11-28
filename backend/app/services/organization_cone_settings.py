"""Workspace-local Organization chart review and activation."""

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
    OrganizationConeSettingsUpdate,
)
from app.services.card_read_scope import CardReadScope
from app.services.organization_chart import require_organization_admin
from app.services.organization_cones import organization_cones_enabled


async def review_roots(
    db: AsyncSession, user: User, *, offset: int, limit: int
) -> OrganizationConeReviewResponse:
    require_organization_admin(user, "Organization")
    scope = await CardReadScope.load(db, user)
    conditions = (
        Card.type == "Organization",
        Card.status == "ACTIVE",
        Card.parent_id.is_(None),
        Card.organization_cone_state == "unconfirmed_root",
        *scope.where(Card, mode="module"),
    )
    total = await db.scalar(select(func.count()).select_from(Card).where(*conditions))
    roots = (
        await db.execute(
            select(Card.id, Card.name)
            .where(*conditions)
            .order_by(Card.name, Card.id)
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return OrganizationConeReviewResponse(
        enabled=await organization_cones_enabled(db),
        roots=[OrganizationConeRootResponse(id=row.id, name=row.name) for row in roots],
        total=total or 0,
    )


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
