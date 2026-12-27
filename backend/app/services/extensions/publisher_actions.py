"""Execute publisher changes and keep their audit rows and sealed records in sync."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    AsyncSessionTransaction,
    async_sessionmaker,
)

from app.config import settings
from app.core import extension_trust_store as store
from app.models.audit_log import AuditLogEntry
from app.models.user import User
from app.schemas.extension_publishers import (
    TrustedPublisherOut,
    TrustedPublishersOut,
    TrustPublisherIn,
)
from app.services import audit_log
from app.services.extensions import community_catalog, publisher_trust

logger = logging.getLogger(__name__)

# One sealed file and one backend process. A later mutation must not see a
# grant or removal that can still be rolled back by an earlier audit failure.
_mutation_lock = asyncio.Lock()

# Refusals to trust a publisher that look like tampering or a changed key. Not
# ``REVOKED``: a withdrawn entry is the library saying no.
_TRUST_TAMPER_CODES = frozenset(
    {
        publisher_trust.FINGERPRINT_MISMATCH,
        publisher_trust.KEY_MISMATCH,
        publisher_trust.KEY_UNUSABLE,
    }
)


@asynccontextmanager
async def _undone_unless_logged(undo: Callable[[], None]) -> AsyncIterator[None]:
    """Keep the mutation lock through audit and any required compensation."""
    try:
        yield
    except BaseException:
        logger.exception("Undoing a publisher trust change: it could not be logged")
        await publisher_trust.compensate(undo)
        raise


async def list_publishers(db: AsyncSession) -> TrustedPublishersOut:
    installed = await publisher_trust.installed_by_publisher(db)
    await db.commit()
    publishers = await asyncio.to_thread(publisher_trust.trusted)
    return TrustedPublishersOut(
        in_app_trust=settings.EXTENSION_IN_APP_PUBLISHER_TRUST,
        items=[
            TrustedPublisherOut(**t.as_item(installed.get(t.publisher, []))) for t in publishers
        ],
    )


async def grant(
    db: AsyncSession, user: User, payload: TrustPublisherIn, *, can_manage: bool = False
) -> tuple[TrustedPublisherOut, bool]:
    await db.commit()
    async with _mutation_lock:
        try:
            result = await publisher_trust.prepare_trust(
                settings.EXTENSION_COMMUNITY_URL,
                payload.key,
                payload.fingerprint,
                trusted_by=user.display_name,
            )
        except community_catalog.CommunityError as exc:
            if exc.code in _TRUST_TAMPER_CODES:
                context = {"refusal": exc.code}
                if store.is_canonical_fingerprint(payload.fingerprint):
                    context["fingerprint"] = payload.fingerprint
                await audit_log.record(
                    db,
                    action="admin.extension.publisher.trusted",
                    category="admin",
                    outcome="failure",
                    actor=user,
                    # The entry asked for: a refusal does not always know the publisher.
                    target=("extension", payload.key, payload.key),
                    context=context,
                )
                await db.commit()
            raise
        publisher = result.trust.publisher
        if result.created:
            try:
                await audit_log.record(
                    db,
                    action="admin.extension.publisher.trusted",
                    category="admin",
                    actor=user,
                    target=("publisher", publisher, publisher),
                    context={
                        "fingerprint": payload.fingerprint,
                        "extension": result.entry["name"],
                        "reference": result.entry["key"],
                    },
                )
                await db.commit()
            except BaseException:
                logger.exception("Not publishing a publisher trust change: it could not be logged")
                raise
            try:
                result = await publisher_trust.publish_trust(result)
            except BaseException:
                try:
                    await publisher_trust._finish(
                        asyncio.create_task(_record_publication_failure(db, user, result))
                    )
                except Exception:
                    logger.error("Publisher trust failure audit could not be committed")
                raise
    if not can_manage:
        return TrustedPublisherOut(
            publisher=publisher, fingerprint=payload.fingerprint, source=result.trust.source
        ), result.created
    installed = await publisher_trust.installed_by_publisher(db)
    return TrustedPublisherOut(**result.trust.as_item(installed.get(publisher, []))), result.created


async def _record_publication_failure(
    db: AsyncSession, user: User, result: publisher_trust.TrustResult
) -> None:
    try:
        await publisher_trust.compensate(lambda: publisher_trust.undo_trust(result))
    except Exception:
        logger.error("Publisher trust compensation failed")
    await audit_log.record(
        db,
        action="admin.extension.publisher.trusted",
        category="admin",
        outcome="failure",
        actor=user,
        target=("publisher", result.trust.publisher, result.trust.publisher),
        context={
            "refusal": "persistence_failed",
            "fingerprint": community_catalog.fingerprint(result.trust.key),
        },
    )
    await db.commit()


async def remove(db: AsyncSession, user: User, publisher: str) -> None:
    await db.commit()
    async with _mutation_lock:
        snapshot = audit_log.build_entry(
            action="admin.extension.publisher.untrusted",
            category="admin",
            actor=user,
            target=("publisher", publisher, publisher),
        )
        pending = store.PendingRemoval(
            audit_id=str(snapshot.id),
            publisher=publisher,
            fingerprint="",
            actor_id=str(snapshot.actor_user_id) if snapshot.actor_user_id else None,
            actor_email=snapshot.actor_email,
            occurred_at=datetime.now(UTC).isoformat(),
            origin=snapshot.origin,
            ip=snapshot.ip,
            user_agent=snapshot.user_agent,
            impersonator_id=str(snapshot.impersonator_user_id)
            if snapshot.impersonator_user_id
            else None,
            impersonated_role=snapshot.impersonated_role,
        )
        removed = await publisher_trust.untrust(publisher, pending=pending)
        pending = replace(pending, fingerprint=community_catalog.fingerprint(removed.key) or "")
        async with _undone_unless_logged(lambda: publisher_trust.undo_untrust(removed)):
            await _record_removal(db, pending, actor=user)
            transaction = db.get_transaction()
            connection = await db.connection()
        try:
            await db.commit()
        except BaseException:
            await publisher_trust._finish(
                asyncio.create_task(
                    _resolve_failed_removal_commit(db, pending, removed, transaction, connection)
                )
            )
            raise
        # Failure here leaves the committed marker for startup reconciliation.
        await publisher_trust._finish(
            asyncio.create_task(asyncio.to_thread(publisher_trust.finish_removal, pending.audit_id))
        )


async def _resolve_failed_removal_commit(
    db: AsyncSession,
    pending: store.PendingRemoval,
    removed: publisher_trust.PublisherTrust,
    transaction: AsyncSessionTransaction | None,
    connection: AsyncConnection,
) -> None:
    try:
        original_active = (
            transaction is not None
            and transaction.is_active
            and db.get_transaction() is transaction
            and not connection.closed
            and not connection.invalidated
            and connection.in_transaction()
        )
        await db.rollback()
        rollback_confirmed = original_active and not connection.invalidated
        logged = await db.get(AuditLogEntry, UUID(pending.audit_id))
        await db.rollback()
    except Exception:
        logger.error("Publisher removal commit outcome unknown; retained for recovery")
        return
    try:
        if logged is not None:
            await asyncio.to_thread(publisher_trust.finish_removal, pending.audit_id)
        elif rollback_confirmed:
            logger.error("Undoing a publisher trust change: it could not be logged")
            await publisher_trust.compensate(lambda: publisher_trust.undo_untrust(removed))
    except Exception:
        logger.error("Publisher removal finalization failed; retained for recovery")


async def _record_removal(
    db: AsyncSession, pending: store.PendingRemoval, *, actor: User | None = None
) -> None:
    snapshot: User | SimpleNamespace | None = actor
    if snapshot is None:
        user = await db.get(User, UUID(pending.actor_id)) if pending.actor_id else None
        snapshot = SimpleNamespace(id=user.id if user else None, email=pending.actor_email)
    await audit_log.record(
        db,
        entry_id=UUID(pending.audit_id),
        occurred_at=datetime.fromisoformat(pending.occurred_at),
        action="admin.extension.publisher.untrusted",
        category="admin",
        actor=snapshot,
        request_metadata={
            "origin": pending.origin,
            "ip": pending.ip,
            "user_agent": pending.user_agent,
            "impersonator_id": pending.impersonator_id,
            "impersonated_role": pending.impersonated_role,
        },
        target=("publisher", pending.publisher, pending.publisher),
        context={"fingerprint": pending.fingerprint},
    )


async def recover_pending_removal(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Replay the audit intent, never the grant; the UUID makes restart idempotent."""
    async with _mutation_lock:
        pending = await asyncio.to_thread(store.pending_removal)
        if pending is None:
            return
        async with sessions() as db:
            existing = await db.get(AuditLogEntry, UUID(pending.audit_id))
            if existing is None:
                await _record_removal(db, pending)
            elif (existing.action, existing.target_id) != (
                "admin.extension.publisher.untrusted",
                pending.publisher,
            ):
                logger.error("Pending publisher removal audit UUID conflict")
                raise ValueError("Pending publisher removal audit identity conflicts")
            await db.commit()
        await publisher_trust._finish(
            asyncio.create_task(asyncio.to_thread(publisher_trust.finish_removal, pending.audit_id))
        )
