"""Locked ordinary saves of complete native artifacts."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagram import Diagram, diagram_cards
from app.models.user import User
from app.schemas.diagrams import DiagramUpdate
from app.services.archimate.sync_access import (
    load_snapshot_references,
    snapshot_readable,
)
from app.services.archimate.sync_exchange import SyncSnapshot, parse_sync_snapshot
from app.services.archimate.sync_revision import check_revision, content_digest
from app.services.card_read_scope import CardReadScope


def parse_stored_snapshot(xml: str) -> SyncSnapshot:
    try:
        return parse_sync_snapshot(xml)
    except ValueError as exc:
        raise HTTPException(404, "Diagram not found") from exc


def parse_proposed_snapshot(xml: str) -> SyncSnapshot:
    try:
        return parse_sync_snapshot(xml)
    except ValueError as exc:
        raise HTTPException(422, "sync_invalid_reference") from exc


def parse_save_snapshots(stored_xml: str, proposed_xml: str) -> tuple[SyncSnapshot, SyncSnapshot]:
    stored = parse_stored_snapshot(stored_xml)
    proposed = stored if proposed_xml == stored_xml else parse_proposed_snapshot(proposed_xml)
    return stored, proposed


async def native_card_ids(db: AsyncSession, diagram_id: UUID) -> set[UUID]:
    return set(
        await db.scalars(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == diagram_id)
        )
    )


async def replace_native_card_ids(
    db: AsyncSession, diagram_id: UUID, current: set[UUID], wanted: set[UUID]
) -> None:
    removed = current - wanted
    if removed:
        await db.execute(
            delete(diagram_cards).where(
                diagram_cards.c.diagram_id == diagram_id,
                diagram_cards.c.card_id.in_(removed),
            )
        )
    added = wanted - current
    if added:
        await db.execute(
            diagram_cards.insert(),
            [{"diagram_id": diagram_id, "card_id": card_id} for card_id in sorted(added, key=str)],
        )


async def validate_locked_save(
    db: AsyncSession,
    user: User,
    diagram: Diagram,
    *,
    prepared_digest: str,
    stored: SyncSnapshot,
    proposed: SyncSnapshot,
    body: DiagramUpdate,
) -> tuple[CardReadScope, set[UUID], set[UUID]]:
    current = await native_card_ids(db, diagram.id)
    current_digest = content_digest(diagram, current)
    if current_digest != prepared_digest:
        raise HTTPException(409, "diagram_changed")
    scope = await CardReadScope.load(db, user, fresh=True)
    references = await load_snapshot_references(db, [stored, proposed])
    scope = await scope.with_candidate_grants(db, references.card_ids, mode="module")
    if not snapshot_readable(stored, references, scope):
        raise HTTPException(404, "Diagram not found")
    if proposed is not stored and not snapshot_readable(proposed, references, scope):
        raise HTTPException(404, "Diagram not found")
    wanted = set(proposed.card_ids)
    if body.card_ids is not None:
        try:
            supplied = {UUID(card_id) for card_id in body.card_ids}
        except ValueError as exc:
            raise HTTPException(422, "sync_invalid_reference") from exc
        if supplied != wanted:
            raise HTTPException(422, "sync_invalid_reference")
    check_revision(diagram, current_digest, body.expected_digest)
    wanted |= await scope.hidden_card_ids(db, current, mode="module")
    return scope, current, wanted
