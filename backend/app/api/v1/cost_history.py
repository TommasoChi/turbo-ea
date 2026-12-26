from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, path_uuid_or_404
from app.database import get_db
from app.models.card import Card
from app.models.card_cost_history import CardCostHistory
from app.models.card_type import CardType
from app.models.user import User
from app.schemas.cost_history import MAX_COST_HISTORY_KEY_LENGTH
from app.schemas.uuid_path import UUIDPath
from app.services.card_costs import COST_EVENT, COST_ITEM_TYPES
from app.services.card_read_scope import require_card_readable
from app.services.cost_field_filter import cost_field_keys_from_card_schema
from app.services.event_bus import event_bus
from app.services.fiscal_year import (
    MAX_FISCAL_YEAR,
    MIN_FISCAL_YEAR,
    fiscal_year_window,
    get_fiscal_year_start,
)
from app.services.permission_service import PermissionService

router = APIRouter(tags=["cost-history"])

_SAFE_KEY_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


async def _publish_history_change(
    db: AsyncSession,
    user: User,
    card: Card,
    fiscal_year: int,
    *,
    old: list[str],
    new: list[str],
    deferred_messages: list[dict],
) -> None:
    """The write shows in the card's History and the audit trail: field keys only, never the
    amount. Same event and same ``cost_items`` change key as the cost items, so every feed
    redacts it for a reader without cost access (``cost_event_redaction``)."""
    await event_bus.publish(
        COST_EVENT,
        {
            "id": str(card.id),
            "source": "cost_history",
            "fiscal_year": fiscal_year,
            "changes": {"cost_items": {"old": old, "new": new}},
        },
        db=db,
        card_id=card.id,
        user_id=user.id,
        deferred_messages=deferred_messages,
    )


class CostHistoryRow(BaseModel):
    fiscal_year: int = Field(
        ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR, json_schema_extra={"format": "int32"}
    )
    field_key: str
    value: float = Field(ge=0, allow_inf_nan=False)


class CostHistoryInput(CostHistoryRow):
    field_key: str = Field(
        json_schema_extra={
            "maxLength": MAX_COST_HISTORY_KEY_LENGTH,
            "pattern": _SAFE_KEY_RE.pattern,
        }
    )


class CostHistoryList(BaseModel):
    rows: list[CostHistoryRow]


async def _load_card_for_costs(
    db: AsyncSession, user: User, card_id: str, *, write: bool = False
) -> Card:
    """Reading takes the right to see the card's costs, writing the right to edit them
    (`costs.edit` or a `card.edit_costs` stakeholder), never `card.edit` or `inventory.edit`."""
    card_uuid = path_uuid_or_404(card_id)
    await require_card_readable(db, user, card_uuid, mode="module")
    card = (await db.execute(select(Card).where(Card.id == card_uuid))).scalar_one_or_none()
    if not card:
        raise HTTPException(404, "Card not found")
    allowed = (
        await PermissionService.can_edit_costs(db, user, card.id)
        if write
        else await PermissionService.can_view_costs(db, user, card.id)
    )
    if not allowed:
        raise HTTPException(403, "Not enough permissions")
    return card


async def _cost_field_keys_for_card(db: AsyncSession, card: Card) -> frozenset[str]:
    type_def = (
        await db.execute(select(CardType).where(CardType.key == card.type))
    ).scalar_one_or_none()
    return cost_field_keys_from_card_schema(type_def.fields_schema if type_def else None)


def _reject_cost_item_type(card: Card) -> None:
    if card.type in COST_ITEM_TYPES:
        raise HTTPException(409, "use_cost_items")


@router.get("/cards/{card_id}/cost-history", response_model=CostHistoryList)
async def list_cost_history(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = await _load_card_for_costs(db, user, card_id)
    rows = (
        (await db.execute(select(CardCostHistory).where(CardCostHistory.card_id == card.id)))
        .scalars()
        .all()
    )
    return CostHistoryList(
        rows=[
            CostHistoryRow(fiscal_year=r.fiscal_year, field_key=r.field_key, value=r.value)
            for r in rows
        ]
    )


@router.put("/cards/{card_id}/cost-history", response_model=CostHistoryRow)
async def upsert_cost_history(
    card_id: UUIDPath,
    body: CostHistoryInput,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = await _load_card_for_costs(db, user, card_id, write=True)
    _reject_cost_item_type(card)
    oldest, newest = fiscal_year_window(await get_fiscal_year_start(db))
    if not oldest <= body.fiscal_year <= newest:
        raise HTTPException(422, f"fiscal_year must be between {oldest} and {newest}")
    if len(body.field_key) > MAX_COST_HISTORY_KEY_LENGTH or not _SAFE_KEY_RE.fullmatch(
        body.field_key
    ):
        raise HTTPException(400, f"Invalid field_key: {body.field_key!r}")
    cost_keys = await _cost_field_keys_for_card(db, card)
    if cost_keys and body.field_key not in cost_keys:
        raise HTTPException(400, f"Unknown cost field '{body.field_key}' for this card")

    row = (
        await db.execute(
            select(CardCostHistory).where(
                CardCostHistory.card_id == card.id,
                CardCostHistory.fiscal_year == body.fiscal_year,
                CardCostHistory.field_key == body.field_key,
            )
        )
    ).scalar_one_or_none()
    existed = row is not None
    deferred_messages: list[dict] = []
    await _publish_history_change(
        db,
        user,
        card,
        body.fiscal_year,
        old=[body.field_key] if existed else [],
        new=[body.field_key],
        deferred_messages=deferred_messages,
    )
    # An upsert, not select-then-insert: two PUTs on one cell must not collide on the unique key.
    await db.execute(
        pg_insert(CardCostHistory)
        .values(
            card_id=card.id,
            fiscal_year=body.fiscal_year,
            field_key=body.field_key,
            value=body.value,
        )
        .on_conflict_do_update(
            index_elements=["card_id", "fiscal_year", "field_key"],
            set_={"value": body.value, "updated_at": func.now()},
        )
    )
    await db.commit()
    for message in deferred_messages:
        event_bus.fanout(message)
    return CostHistoryRow(fiscal_year=body.fiscal_year, field_key=body.field_key, value=body.value)


@router.delete("/cards/{card_id}/cost-history/{fiscal_year}/{field_key}", status_code=204)
async def delete_cost_history(
    card_id: UUIDPath,
    fiscal_year: int = Path(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR),
    field_key: str = Path(json_schema_extra={"maxLength": MAX_COST_HISTORY_KEY_LENGTH}),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = await _load_card_for_costs(db, user, card_id, write=True)
    _reject_cost_item_type(card)
    if len(field_key) > MAX_COST_HISTORY_KEY_LENGTH:
        raise HTTPException(400, "Invalid field_key")
    row = (
        await db.execute(
            select(CardCostHistory).where(
                CardCostHistory.card_id == card.id,
                CardCostHistory.fiscal_year == fiscal_year,
                CardCostHistory.field_key == field_key,
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        deferred_messages: list[dict] = []
        await _publish_history_change(
            db,
            user,
            card,
            fiscal_year,
            old=[field_key],
            new=[],
            deferred_messages=deferred_messages,
        )
        await db.delete(row)
        await db.commit()
        for message in deferred_messages:
            event_bus.fanout(message)
