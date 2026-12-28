"""Trusting a community publisher from the Extensions page.

Trusting a publisher lets its extensions run code in this process, so the rules
are narrow:

* **Only the publisher of a community catalogue entry, only with the key the
  catalogue lists.** The caller names an entry and the fingerprint it was
  shown; the key itself is read from an index downloaded for this request
  (``community_catalog.fresh_entry``: listed, not revoked) and never taken
  from the caller. Unnamed keys, and publishers outside the library, are
  trusted through ``EXTENSION_LOCAL_PUBLIC_KEYS`` alone.
* A publisher already trusted with another key is refused, never replaced.
* ``EXTENSION_IN_APP_PUBLISHER_TRUST`` switches trusting off. Removing a
  record stays possible.
* **A record that cannot count is dropped, not kept in waiting** (:func:`prune`,
  at every start and with every write): one hidden by a server entry for the
  same publisher, or whose key another signer holds, would otherwise be trusted
  again, unseen, once that entry goes.
* **No grant counts before its audit is durable.** The caller prepares it, records
  it in the Security log, then publishes it. Failed writes and removals are
  compensated through :func:`undo_trust` / :func:`undo_untrust`, including
  cancelled requests.

The records live in ``extension_trust_store``; ``extension_signing`` decides
which of them count. No database session is held while the index is downloaded
or the file written.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core import extension_trust_store as store
from app.core.extension_signing import (
    NAMED_ON_SERVER,
    TrustSource,
    publisher_key_problem,
    publisher_trust_sources,
    stored_record_problems,
    trusted_publishers,
)
from app.models.extension import Extension
from app.services.extensions import community_catalog as cat
from app.services.extensions.bundle import key_origin

logger = logging.getLogger(__name__)

# Refusal codes besides the catalogue's own.
IN_APP_TRUST_DISABLED = "in_app_trust_disabled"
NOT_A_FULL_EXTENSION = "not_a_full_extension"
FINGERPRINT_MISMATCH = "fingerprint_mismatch"
KEY_MISMATCH = cat.PUBLISHER_KEY_MISMATCH
KEY_UNUSABLE = "publisher_key_unusable"
NOT_TRUSTED = cat.PUBLISHER_NOT_TRUSTED
SET_ON_SERVER = "publisher_set_on_server"

#: Why :func:`prune` dropped a record, beside ``SET_ON_SERVER``.
KEY_IN_USE = "publisher_key_in_use"

#: Code → (HTTP status, plain-English message).
REFUSALS: dict[str, tuple[int, str]] = {
    IN_APP_TRUST_DISABLED: (
        403,
        "Trusting a publisher on this page is switched off on this instance: its key has to "
        "be added to EXTENSION_LOCAL_PUBLIC_KEYS on the server.",
    ),
    NOT_A_FULL_EXTENSION: (
        400,
        "This is a data pack, which the community library signs: there is no publisher to trust.",
    ),
    FINGERPRINT_MISMATCH: (
        409,
        "The community catalogue now lists a different key for this publisher than the one "
        "you were shown. Refresh the catalogue and check the fingerprint again.",
    ),
    KEY_MISMATCH: (
        409,
        "This publisher is already trusted here with a different key. That trust has to be "
        "removed before another key can be trusted.",
    ),
    KEY_UNUSABLE: (
        400,
        "The key listed for this publisher cannot be trusted: another signer on this "
        "instance already uses it.",
    ),
    NOT_TRUSTED: (404, "This publisher is not trusted on this instance."),
    SET_ON_SERVER: (
        409,
        "This publisher is set in EXTENSION_LOCAL_PUBLIC_KEYS on the server, so its trust can "
        "only be changed there.",
    ),
}


class TrustRefused(cat.CommunityError):
    """A refusal with a code of :data:`REFUSALS`."""

    @property
    def status(self) -> int:
        return REFUSALS[self.code][0]

    @property
    def message(self) -> str:
        return REFUSALS[self.code][1]


@dataclass(frozen=True)
class PublisherTrust:
    """A trusted publisher as the page shows it."""

    publisher: str
    key: str
    source: TrustSource
    trusted_by: str | None = None
    trusted_at: str | None = None
    pending_id: str | None = None

    @property
    def record(self) -> store.TrustedPublisher:
        """An in-app trust as the store keeps it."""
        return store.TrustedPublisher(self.key, self.trusted_by, self.trusted_at)

    def as_item(self, extensions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        return {
            "publisher": self.publisher,
            "fingerprint": cat.fingerprint(self.key),
            "source": self.source,
            "trusted_by": self.trusted_by,
            "trusted_at": self.trusted_at,
            "extensions": list(extensions),
        }


@dataclass(frozen=True)
class TrustResult:
    """A prepared or published grant; ``created`` is false for an existing trust."""

    trust: PublisherTrust
    entry: dict[str, Any]
    created: bool


@dataclass(frozen=True)
class DroppedRecord:
    """A stored record :func:`prune` removed: ``cause`` is a code, ``why`` a sentence."""

    publisher: str
    key: str
    cause: str
    why: str


# One writer at a time: a write reads the whole list, changes it and saves it.
# A thread lock, held by the thread that writes: an asyncio lock would be
# released by a cancelled request while its thread is still between the two.
_write_lock = threading.Lock()


def _save(
    records: Mapping[str, store.TrustedPublisher],
    *,
    pending: store.PendingRemoval | None | store.KeepPending = store.KEEP_PENDING,
) -> list[DroppedRecord]:
    """Save the records that can count and return the others. Call it locked."""
    problems = stored_record_problems(records)
    kept = {name: rec for name, rec in records.items() if name not in problems}
    if pending is store.KEEP_PENDING:
        store.save(kept)
    else:
        store.save(kept, pending=pending)
    dropped = []
    for publisher, why in problems.items():
        logger.warning("Dropped the trust in extension publisher %r: %s", publisher, why)
        cause = SET_ON_SERVER if why == NAMED_ON_SERVER else KEY_IN_USE
        dropped.append(DroppedRecord(publisher, records[publisher].key, cause, why))
    return dropped


def prune() -> list[DroppedRecord]:
    """Drop the stored records that cannot count; writes only when there are any.

    Synchronous file work: call it in a thread. Records that are only switched
    off (``EXTENSION_IN_APP_PUBLISHER_TRUST``) stay.
    """
    with _write_lock:
        records = store.load_for_update()
        return _save(records) if stored_record_problems(records) else []


async def _finish[T](task: asyncio.Task[T]) -> T:
    """Drain a worker even if the request receives another cancellation during cleanup."""
    while not task.done():
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    return task.result()


async def compensate(undo: Callable[[], None]) -> None:
    await _finish(asyncio.create_task(asyncio.to_thread(undo)))


async def _change[T](change: Callable[[], T], undo: Callable[[T], None]) -> T:
    """Finish compensation before a cancelled request releases the mutation lock."""
    task = asyncio.create_task(asyncio.to_thread(change))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            result = await _finish(task)
        except Exception:
            logger.debug("Cancelled publisher change failed before replacement", exc_info=True)
        else:
            await compensate(lambda: undo(result))
        raise


def trusted(records: Mapping[str, store.TrustedPublisher] | None = None) -> list[PublisherTrust]:
    """Every publisher whose key counts now, sorted by name.

    An in-app record that is ignored (the setting is off, or its key belongs to
    another signer) is not trusted, so it is not listed.
    """
    if records is None:
        records = store.load()
    out = []
    for publisher, entry in sorted(trusted_publishers(records).items()):
        record = records.get(publisher) if entry.source == "app" else None
        out.append(
            PublisherTrust(
                publisher=publisher,
                key=entry.key,
                source=entry.source,
                trusted_by=record.trusted_by if record else None,
                trusted_at=record.trusted_at if record else None,
            )
        )
    return out


async def installed_by_publisher(db: AsyncSession) -> dict[str, list[dict[str, str]]]:
    """Publisher → its installed extensions, whatever state they are in."""
    rows = (
        await db.execute(
            select(Extension).where(Extension.status != "removed").order_by(Extension.key)
        )
    ).scalars()
    out: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        origin, publisher = key_origin(row.key)
        if origin == "publisher" and publisher is not None:
            out.setdefault(publisher, []).append(
                {"key": row.key, "name": row.name, "version": row.version}
            )
    return out


def _prepare(
    entry: Mapping[str, Any], trusted_by: str, records: Mapping[str, store.TrustedPublisher]
) -> TrustResult:
    """Validate a grant without making it visible to signer or list readers."""
    publisher, key = entry["publisher"], entry["publisher_key"]
    current = next((t for t in trusted(records) if t.publisher == publisher), None)
    if current is not None:
        if cat.raw_public_key(current.key) != cat.raw_public_key(key):
            raise TrustRefused(KEY_MISMATCH)
        return TrustResult(trust=current, entry=dict(entry), created=False)
    if publisher_key_problem(key, records) is not None:
        raise TrustRefused(KEY_UNUSABLE)
    added = PublisherTrust(
        publisher=publisher,
        key=key,
        source="app",
        trusted_by=trusted_by,
        trusted_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    if publisher in stored_record_problems({**records, publisher: added.record}):
        # The server names this publisher with a value that is no usable key.
        raise TrustRefused(SET_ON_SERVER)
    return TrustResult(trust=added, entry=dict(entry), created=True)


def _prepare_add(entry: Mapping[str, Any], trusted_by: str) -> TrustResult:
    with _write_lock:
        return _prepare(entry, trusted_by, store.load_for_update())


def _publish(result: TrustResult) -> TrustResult:
    with _write_lock:
        records = store.load_for_update()
        checked = _prepare(result.entry, result.trust.trusted_by or "", records)
        if checked.created:
            records[result.trust.publisher] = result.trust.record
            _save(records)
        return result if checked.created else checked


def _add(entry: Mapping[str, Any], trusted_by: str) -> TrustResult:
    return _publish(_prepare_add(entry, trusted_by))


def undo_trust(result: TrustResult) -> None:
    """Take back what :func:`trust` stored, unless it has been changed since."""
    if not result.created:
        return
    with _write_lock:
        records = store.load_for_update()
        if records.get(result.trust.publisher) == result.trust.record:
            del records[result.trust.publisher]
            _save(records)


async def prepare_trust(url: str, key: str, fingerprint: str, *, trusted_by: str) -> TrustResult:
    """Prepare trust for the publisher of catalogue entry ``key`` without saving it.

    ``fingerprint`` is what the administrator was shown and confirmed; it only
    ever refuses. Raises :class:`community_catalog.CommunityError`.
    """
    if not settings.EXTENSION_IN_APP_PUBLISHER_TRUST:
        raise TrustRefused(IN_APP_TRUST_DISABLED)
    entry = await cat.fresh_entry(url, key)
    if entry["tier"] != cat.TIER_CODE:
        raise TrustRefused(NOT_A_FULL_EXTENSION)
    if cat.fingerprint(entry["publisher_key"]) != fingerprint:
        raise TrustRefused(FINGERPRINT_MISMATCH)
    return await asyncio.to_thread(_prepare_add, entry, trusted_by)


async def publish_trust(result: TrustResult) -> TrustResult:
    """Publish a prepared grant after the caller has durably recorded its audit."""
    return await _change(lambda: _publish(result), undo_trust)


async def trust(url: str, key: str, fingerprint: str, *, trusted_by: str) -> TrustResult:
    result = await prepare_trust(url, key, fingerprint, trusted_by=trusted_by)
    return await publish_trust(result)


def _remove(publisher: str, *, pending: store.PendingRemoval | None = None) -> PublisherTrust:
    with _write_lock:
        if publisher_trust_sources().get(publisher) == "server":
            raise TrustRefused(SET_ON_SERVER)
        records = store.load_for_update()
        if store.pending_removal() is not None:
            raise RuntimeError("A publisher removal audit is pending")
        record = records.pop(publisher, None)
        if record is None:
            raise TrustRefused(NOT_TRUSTED)
        if pending is None:
            _save(records)
        else:
            pending = replace(
                pending, publisher=publisher, fingerprint=cat.fingerprint(record.key) or ""
            )
            _save(records, pending=pending)
    return PublisherTrust(
        publisher,
        record.key,
        "app",
        record.trusted_by,
        record.trusted_at,
        pending.audit_id if pending else None,
    )


def undo_untrust(removed: PublisherTrust) -> None:
    """Put back the record :func:`untrust` removed, unless there is a new one."""
    with _write_lock:
        records = store.load_for_update()
        if removed.pending_id is not None:
            pending = store.pending_removal()
            if pending is None or pending.audit_id != removed.pending_id:
                return
        if removed.publisher not in records:
            records[removed.publisher] = removed.record
        if removed.pending_id is None:
            _save(records)
        else:
            _save(records, pending=None)


async def untrust(publisher: str, *, pending: store.PendingRemoval | None = None) -> PublisherTrust:
    """Remove an in-app record and return it. Allowed with the setting off."""
    return await _change(lambda: _remove(publisher, pending=pending), undo_untrust)


def finish_removal(audit_id: str) -> None:
    """Clear only the already committed audit intent, never restore its grant."""
    with _write_lock:
        records = store.load_for_update()
        pending = store.pending_removal()
        if pending is not None and pending.audit_id == audit_id:
            store.save(records, pending=None)
