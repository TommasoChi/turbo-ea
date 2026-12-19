"""Locked ordinary saves of complete native artifacts."""

from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.archimate_viewpoint import ArchimateViewpoint
from app.models.diagram import Diagram, diagram_cards
from app.models.user import User
from app.schemas.diagrams import DiagramUpdate
from app.services.archimate.ldv_creation import require_module
from app.services.archimate.native_data import stored_version
from app.services.archimate.permissions import require_archimate_permission
from app.services.archimate.sync_access import (
    authorize_snapshot,
    load_snapshot_references,
    snapshot_readable,
)
from app.services.archimate.sync_exchange import SyncSnapshot, parse_sync_snapshot
from app.services.archimate.sync_revision import check_revision, content_digest
from app.services.card_read_scope import CardReadScope


async def require_creation_viewpoint(db: AsyncSession, viewpoint_key: str | None) -> None:
    if (
        await db.scalar(
            select(ArchimateViewpoint.key)
            .where(ArchimateViewpoint.archimate_version == "3.2")
            .where(
                ArchimateViewpoint.key == viewpoint_key,
                ArchimateViewpoint.is_hidden.is_(False),
            )
        )
        is None
    ):
        raise HTTPException(404, "Viewpoint not found")


async def authorize_native_creation(
    db: AsyncSession,
    user: User,
    viewpoint_key: str | None,
    snapshot: SyncSnapshot,
    supplied_card_ids: list[str] | None,
) -> list[str]:
    await require_module(db)
    await require_creation_viewpoint(db, viewpoint_key)
    await require_archimate_permission(db, user, viewpoint_key, "manage")
    wanted = await authorize_snapshot(db, user, snapshot)
    if supplied_card_ids is not None and set(supplied_card_ids) != {str(c) for c in wanted}:
        raise HTTPException(422, "sync_invalid_reference")
    return sorted(str(c) for c in wanted)


def update_diagram_metadata(diagram: Diagram, body: DiagramUpdate) -> dict:
    changes = {}
    for field in ("name", "description"):
        value = getattr(body, field)
        if value is not None:
            previous = getattr(diagram, field)
            if value != previous:
                changes[field] = {"old": previous, "new": value}
            setattr(diagram, field, value)
    return changes


async def validate_prepared_save(
    db: AsyncSession,
    user: User,
    diagram: Diagram,
    *,
    prepared_digest: str,
    stored: SyncSnapshot,
    proposed: SyncSnapshot,
    body: DiagramUpdate,
    stale_save: bool,
) -> tuple[CardReadScope, set[UUID], set[UUID]] | None:
    if content_digest(diagram, await native_card_ids(db, diagram.id)) != prepared_digest:
        return None
    if stale_save:
        await authorize_snapshot(db, user, stored)
        raise HTTPException(409, "diagram_changed")
    return await validate_locked_save(
        db,
        user,
        diagram,
        prepared_digest=prepared_digest,
        stored=stored,
        proposed=proposed,
        body=body,
    )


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
    stored_version(diagram)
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


async def authorize_stored_profile(
    db: AsyncSession,
    user: User,
    diagram: Diagram,
    *,
    proposed_xml: str | None = None,
    before_profile_check: Callable[[], Awaitable[None]] | None = None,
) -> None:
    stored_xml = (diagram.data or {}).get("xml", "")
    snapshot = await run_in_threadpool(parse_stored_snapshot, stored_xml)
    await authorize_snapshot(db, user, snapshot)
    if proposed_xml is not None and not isinstance(proposed_xml, str):
        raise HTTPException(422, "Invalid ArchiMate XML")
    if proposed_xml is not None and proposed_xml != stored_xml:
        proposed = await run_in_threadpool(parse_proposed_snapshot, proposed_xml)
        await authorize_snapshot(db, user, proposed)
    if before_profile_check is not None:
        await before_profile_check()
    stored_version(diagram)
