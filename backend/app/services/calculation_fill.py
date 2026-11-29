"""Fill-only-when-empty calculations outside a card save: the admin Run and the nightly pass.

A fill writes one card under a row lock and records a History event with the whole
attributes dict before and after; the card's ``updated_at`` moves because the fill is a
real content change, while any derived rescore beside it does not re-date the card.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.database
from app.models.calculation import Calculation
from app.models.card import Card
from app.models.mutation_batch import MutationBatch
from app.models.provenance import current_origin
from app.services import mutation_batch_service
from app.services.calculation_engine import (
    filled_fields,
    is_empty_value,
    run_calculations_for_card,
)
from app.services.card_costs import recompute_derived
from app.services.card_write_service import _get_ppm_exclusions
from app.services.data_quality import calc_data_quality
from app.services.derived_writes import derived_maintenance
from app.services.event_bus import event_bus, request_batch_id, request_origin

logger = logging.getLogger(__name__)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]

NIGHTLY_LABEL = "Nightly calculation fill"


async def fill_types(db: AsyncSession) -> dict[str, list[str]]:
    """Card type key -> target field keys of its active fill-only-when-empty calculations."""
    rows = await db.execute(
        select(Calculation.target_type_key, Calculation.target_field_key).where(
            Calculation.is_active == True,  # noqa: E712
            Calculation.only_when_empty == True,  # noqa: E712
        )
    )
    out: dict[str, list[str]] = defaultdict(list)
    for type_key, field_key in rows:
        if field_key not in out[type_key]:
            out[type_key].append(field_key)
    return dict(out)


def _any_empty(attrs: dict | None, field_keys: list[str]) -> bool:
    return any(is_empty_value((attrs or {}).get(k)) for k in field_keys)


async def candidate_card_ids(
    db: AsyncSession, type_key: str, field_keys: list[str]
) -> list[uuid.UUID]:
    """Active cards of the type with at least one of the fields empty."""
    rows = await db.execute(
        select(Card.id, Card.attributes).where(Card.type == type_key, Card.status == "ACTIVE")
    )
    return [cid for cid, attrs in rows if _any_empty(attrs, field_keys)]


async def fill_card(
    db: AsyncSession,
    card_id: uuid.UUID,
    *,
    actor_id: uuid.UUID | None,
    targets: list[str] | None = None,
) -> bool:
    """Fill one card under a row lock; ``True`` when a fill wrote. Never commits.

    ``targets`` are the type's fill fields when the caller already knows them.
    """
    card = (
        await db.execute(
            select(Card)
            .where(Card.id == card_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if card is None or card.status != "ACTIVE":
        return False
    if targets is None:
        targets = (await fill_types(db)).get(card.type, [])
    if not _any_empty(card.attributes, targets):
        return False

    before = dict(card.attributes or {})
    with derived_maintenance(db):
        await recompute_derived(db, card)
        results = await run_calculations_for_card(
            db,
            card,
            exclude_fields=await _get_ppm_exclusions(db, card),
            apply_fill_rules=True,
        )
        card.data_quality = await calc_data_quality(db, card)
        if not filled_fields(results):
            return False
        card.updated_at = datetime.now(timezone.utc)
        card.updated_via = current_origin()
        await event_bus.publish(
            "card.updated",
            {
                "id": str(card.id),
                "source": "calculation_fill",
                "changes": {"attributes": {"old": before, "new": dict(card.attributes or {})}},
            },
            db=db,
            card_id=card.id,
            user_id=actor_id,
        )
    return True


async def fill_cards_of_type(db: AsyncSession, type_key: str, *, actor_id: uuid.UUID | None) -> int:
    """Fill every candidate of the type on the caller's session; returns how many changed."""
    targets = (await fill_types(db)).get(type_key)
    if not targets:
        return 0
    filled = 0
    for card_id in await candidate_card_ids(db, type_key, targets):
        if await fill_card(db, card_id, actor_id=actor_id, targets=targets):
            filled += 1
    return filled


async def run_nightly_fill(session_factory: SessionFactory | None = None) -> dict[str, int]:
    """One pass over every type with a fill rule, one committed session per card."""
    session_factory = session_factory or app.database.async_session
    async with session_factory() as db:
        batch = await mutation_batch_service.create_batch(
            db, tool_name=NIGHTLY_LABEL, actor=None, origin="system"
        )
        await db.commit()
        batch_id = batch.id

    examined = changed = failed = 0
    batch_token = request_batch_id.set(batch_id)
    origin_token = request_origin.set("system")
    try:
        async with session_factory() as db:
            todo = [
                (card_id, keys)
                for type_key, keys in (await fill_types(db)).items()
                for card_id in await candidate_card_ids(db, type_key, keys)
            ]
            await db.commit()
        examined = len(todo)
        for card_id, keys in todo:
            async with session_factory() as db:
                try:
                    did = await fill_card(db, card_id, actor_id=None, targets=keys)
                    await db.commit()
                    changed += did
                except Exception:
                    logger.exception("Calculation fill failed for card %s", card_id)
                    await db.rollback()
                    failed += 1
    finally:
        request_batch_id.reset(batch_token)
        request_origin.reset(origin_token)
        await _close_batch(session_factory, batch_id, changed)
    return {"examined": examined, "changed": changed, "failed": failed}


async def _close_batch(session_factory: SessionFactory, batch_id: uuid.UUID, changed: int) -> None:
    try:
        async with session_factory() as db:
            row = await db.get(MutationBatch, batch_id)
            if row is None:
                return
            if changed:
                await mutation_batch_service.commit_batch(
                    db, row, summary={"label": NIGHTLY_LABEL, "writes": changed}
                )
            else:
                await db.delete(row)
            await db.commit()
    except Exception:
        logger.exception("Could not close the nightly fill batch %s", batch_id)
