"""Card logo reads use either the signed-in surface or a single published portal."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, Response
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_logo import CardLogo
from app.models.card_type import CardType
from app.models.user import User
from app.models.web_portal import WebPortal
from app.services.card_costs import COST_ITEM_TYPES, DERIVED_KEY
from app.services.card_licenses import LICENSE_TYPES
from app.services.card_read_scope import card_detail_verdict
from app.services.cost_field_filter import cost_field_keys_from_card_schema
from app.services.cost_report import has_cost_items, has_recorded_cost
from app.services.license_report import has_license_cells
from app.services.permission_service import PermissionService
from app.services.portal_card_filters import published_card_conditions


async def _image(
    db: AsyncSession, card_id: uuid.UUID, *conditions: ColumnElement[bool]
) -> Response:
    row = (
        await db.execute(
            select(CardLogo.data, CardLogo.mime_type)
            .join(Card, Card.id == CardLogo.card_id)
            .where(Card.id == card_id, *conditions)
        )
    ).one_or_none()
    if not row or not row.data:
        raise HTTPException(404, "Not found")

    return Response(
        content=row.data,
        media_type=row.mime_type or "image/png",
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def _report_scope(db: AsyncSession, user: User, type_key: str) -> ColumnElement[bool]:
    # The dependency report includes every active card without a type/subtype deny.
    if await PermissionService.has_app_permission(db, user, "reports.ea_dashboard"):
        return Card.status == "ACTIVE"

    candidates: list[ColumnElement[bool]] = []
    if type_key in LICENSE_TYPES and await PermissionService.has_app_permission(
        db, user, "licenses.view"
    ):
        candidates.append(has_license_cells())
    if await PermissionService.has_app_permission(db, user, "costs.view"):
        schema = await db.scalar(select(CardType.fields_schema).where(CardType.key == type_key))
        fields = cost_field_keys_from_card_schema(schema)
        if type_key in COST_ITEM_TYPES:
            candidates.append(has_cost_items())
            # The annual total is derived from items, unlike custom cost fields.
            fields = fields.difference({DERIVED_KEY})
        if fields:
            candidates.append(has_recorded_cost(tuple(fields)))
    if not candidates:
        raise HTTPException(404, "Not found")
    return (Card.status == "ACTIVE") & or_(*candidates)


async def user_logo(db: AsyncSession, user: User, card_id: uuid.UUID) -> Response:
    type_key, verdict = await card_detail_verdict(db, user, card_id)
    if type_key is None or verdict == "missing":
        raise HTTPException(404, "Not found")
    if verdict == "readable":
        return await _image(db, card_id)
    # Only a missing inventory grant can fall back to a report. An explicit
    # type/subtype deny was already classified as "missing" by the detail gate.
    scope = await _report_scope(db, user, type_key)
    return await _image(db, card_id, Card.type == type_key, scope)


async def portal_logo(db: AsyncSession, portal: WebPortal, card_id: uuid.UUID) -> Response:
    if (portal.view or "cards") != "cards":
        raise HTTPException(404, "Not found")
    scope = await published_card_conditions(db, portal.card_type, portal.filters)
    enabled = (
        select(CardType.key)
        .where(CardType.key == portal.card_type, CardType.allow_card_logo.is_(True))
        .exists()
    )
    return await _image(db, card_id, enabled, *scope)
