"""The picker's scope query: active, module-readable cards of some types, paged."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.schemas.cost_report import CostScopeItem, CostScopeResponse
from app.services.card_read_scope import CardReadScope
from app.services.card_search import card_search_filter, card_search_rank

# OFFSET is a bigint: past ~9e18 the query is a database error (500), so a larger page is a 422.
# 1_000_000 pages of the largest page_size (10_000) is far below that.
MAX_PAGE = 1_000_000


async def scope_page(
    db: AsyncSession,
    read_scope: CardReadScope,
    types: set[str],
    *,
    page: int,
    page_size: int,
    search: str | None,
) -> CostScopeResponse:
    hierarchy_filters = (
        Card.status == "ACTIVE",
        Card.type.in_(types),
        *read_scope.where(Card, mode="module"),
    )
    filters = list(hierarchy_filters)
    if search:
        filters.append(card_search_filter(search, in_description=False))
    total = (await db.execute(select(func.count(Card.id)).where(*filters))).scalar_one()
    ordering = [func.lower(Card.name), Card.name, Card.id]
    if search:
        ordering.insert(0, card_search_rank(search))
    rows = (
        await db.execute(
            select(Card.id, Card.name, Card.type, Card.parent_id, Card.alias)
            .where(*filters)
            .order_by(*ordering)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    parent_ids = {row.parent_id for row in rows if row.parent_id is not None}
    visible_parents: set[uuid.UUID] = set()
    if parent_ids:
        visible_parents = set(
            (await db.execute(select(Card.id).where(Card.id.in_(parent_ids), *hierarchy_filters)))
            .scalars()
            .all()
        )
    return CostScopeResponse(
        items=[
            CostScopeItem(
                id=row.id,
                name=row.name,
                type=row.type,
                parent_id=row.parent_id if row.parent_id in visible_parents else None,
                alias=row.alias,
            )
            for row in rows
        ],
        total=total,
    )
