"""Interrupted publisher removal keeps its audit intent on the same sealed volume."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.config import settings
from app.core import extension_trust_store as store
from app.models.audit_log import AuditLogEntry
from app.services.extensions import publisher_actions as actions
from app.services.extensions import publisher_trust as pt
from app.services.extensions import startup
from app.services.extensions.community_catalog import fingerprint
from tests.conftest import create_user
from tests.teax_helpers import make_keypair, trust_publisher_in_app, use_trust_store


@pytest.fixture
def records(monkeypatch, tmp_path):
    use_trust_store(monkeypatch, tmp_path)
    monkeypatch.setattr(settings, "EXTENSION_LOCAL_PUBLIC_KEYS", "")
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", True)
    key = make_keypair()[1]
    trust_publisher_in_app("bob", key, trusted_by="Original grantor", trusted_at="then")
    trust_publisher_in_app("alice", make_keypair()[1])
    return key


async def interrupted(db, key):
    user = await create_user(db)
    await db.commit()
    pending = store.PendingRemoval(
        audit_id=str(uuid4()),
        publisher="bob",
        fingerprint=fingerprint(key),
        actor_id=str(user.id),
        actor_email=user.email,
        occurred_at=datetime.now(UTC).isoformat(),
    )
    removed = await asyncio.to_thread(pt._remove, "bob", pending=pending)
    return pending, removed


@pytest.mark.parametrize("committed", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
async def test_restart_recovers_each_removal_once(
    db, patched_async_session, monkeypatch, records, committed, enabled
):
    pending, _ = await interrupted(db, records)
    if committed:
        await actions._record_removal(db, pending)
        await db.commit()
    monkeypatch.setattr(settings, "EXTENSION_IN_APP_PUBLISHER_TRUST", enabled)
    assert set(store.load()) == {"alice"}
    for _ in range(2):
        await startup._recover_publisher_removal()
    rows = (await db.scalars(select(AuditLogEntry))).all()
    assert len(rows) == 1
    row = rows[0]
    assert row.id == UUID(pending.audit_id)
    assert row.action == "admin.extension.publisher.untrusted"
    assert row.actor_user_id == UUID(pending.actor_id)
    assert row.actor_email == pending.actor_email
    assert row.created_at == datetime.fromisoformat(pending.occurred_at)
    assert row.details == {"context": {"fingerprint": pending.fingerprint}}
    assert row.target_id == "bob" and row.target_label == "bob"
    assert store.pending_removal() is None
    assert set(store.load()) == {"alice"}


async def test_cleanup_failure_retries_without_duplicate_or_regrant(
    db, patched_async_session, monkeypatch, records
):
    pending, _ = await interrupted(db, records)
    real = pt.finish_removal
    monkeypatch.setattr(
        pt, "finish_removal", lambda audit_id: (_ for _ in ()).throw(OSError("unavailable"))
    )
    await startup._recover_publisher_removal()
    assert store.pending_removal() == pending
    assert set(store.load()) == {"alice"}
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1
    monkeypatch.setattr(pt, "finish_removal", real)
    await startup._recover_publisher_removal()
    assert store.pending_removal() is None
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1


async def test_db_failure_keeps_pending_and_all_writes_preserve_it(
    db, patched_async_session, monkeypatch, records
):
    pending, _ = await interrupted(db, records)
    with monkeypatch.context() as patch:
        patch.setattr(
            actions, "_record_removal", AsyncMock(side_effect=RuntimeError("db unavailable"))
        )
        await startup._recover_publisher_removal()
    assert store.pending_removal() == pending
    assert set(store.load()) == {"alice"}
    await asyncio.to_thread(
        pt._add, {"publisher": "carol", "publisher_key": make_keypair()[1]}, "Ada"
    )
    await asyncio.to_thread(pt.prune)
    assert store.pending_removal() == pending
    with pytest.raises(RuntimeError, match="pending"):
        await asyncio.to_thread(
            pt._remove, "alice", pending=replace(pending, audit_id=str(uuid4()), publisher="alice")
        )
    assert store.pending_removal() == pending
    await startup._recover_publisher_removal()
    assert store.pending_removal() is None
    assert set(store.load()) == {"alice", "carol"}


async def test_undo_restores_record_and_clears_only_its_marker(db, records):
    before = store.load()
    pending, removed = await interrupted(db, records)
    await asyncio.to_thread(pt.undo_untrust, removed)
    assert store.load() == before
    assert store.pending_removal() is None
    pending, removed = await interrupted(db, records)
    await asyncio.to_thread(pt.finish_removal, pending.audit_id)
    await asyncio.to_thread(pt.undo_untrust, removed)
    assert "bob" not in store.load()


async def test_deleted_actor_does_not_prevent_recovery(db, patched_async_session, records):
    pending, _ = await interrupted(db, records)
    from app.models.user import User

    await db.delete(await db.get(User, UUID(pending.actor_id)))
    await db.commit()
    await startup._recover_publisher_removal()
    row = await db.get(AuditLogEntry, UUID(pending.audit_id))
    assert row.actor_user_id is None and row.actor_email == pending.actor_email
    assert store.pending_removal() is None


async def test_real_remove_cleanup_interruption_restarts_before_prune(
    db, patched_async_session, monkeypatch, records
):
    user = await create_user(db)
    real = pt.finish_removal

    def interrupted_cleanup(audit_id):
        raise OSError("synthetic cleanup interruption")

    monkeypatch.setattr(pt, "finish_removal", interrupted_cleanup)
    with pytest.raises(OSError):
        await actions.remove(db, user, "bob")
    pending = store.pending_removal()
    assert pending.publisher == "bob" and pending.fingerprint == fingerprint(records)
    assert pending.actor_id == str(user.id) and pending.actor_email == user.email
    row = await db.get(AuditLogEntry, UUID(pending.audit_id))
    assert row.created_at == datetime.fromisoformat(pending.occurred_at)
    monkeypatch.setattr(pt, "finish_removal", real)
    from app.services.extensions.loader import LoadReport

    async def prune_after_recovery():
        assert store.pending_removal() is None

    monkeypatch.setattr(startup, "_prune_publisher_trust", prune_after_recovery)
    monkeypatch.setattr(startup, "_reconcile_rows", AsyncMock())
    monkeypatch.setattr(startup.extension_registry, "refresh_from_db", AsyncMock())
    monkeypatch.setattr(startup, "_heal_metamodel_contributions", AsyncMock())
    for _ in range(2):
        await startup.initialize_extensions(LoadReport())
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1
    assert set(store.load()) == {"alice"}


async def test_bad_marker_cannot_be_silently_removed_by_save_or_prune(db, records):
    pending, _ = await interrupted(db, records)
    import json

    doc = json.loads(store.unseal(store.TRUST_STORE_PATH.read_text()))
    doc[store.PENDING_REMOVAL_KEY]["audit_id"] = "invalid"
    store.TRUST_STORE_PATH.write_text(store.seal(json.dumps(doc)))
    before = store.TRUST_STORE_PATH.read_bytes()
    for write in (lambda: store.save({}), pt.prune):
        with pytest.raises(ValueError, match="pending"):
            await asyncio.to_thread(write)
        assert store.TRUST_STORE_PATH.read_bytes() == before
    assert store.load() == {}


@pytest.mark.parametrize("cancel", [False, True])
async def test_real_remove_failed_or_cancelled_audit_restores_and_clears(
    db, monkeypatch, records, cancel
):
    user = await create_user(db)
    before = store.load()
    recording = asyncio.Event()

    async def unavailable(*args, **kwargs):
        recording.set()
        if cancel:
            await asyncio.Event().wait()
        raise RuntimeError("synthetic audit unavailable")

    monkeypatch.setattr(actions, "_record_removal", unavailable)
    request = asyncio.create_task(actions.remove(db, user, "bob"))
    async with asyncio.timeout(10):
        await recording.wait()
        if cancel:
            request.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else RuntimeError):
            await request
    assert store.load() == before
    assert store.pending_removal() is None


async def test_concurrent_file_writers_keep_pending_intent(db, records):
    pending, _ = await interrupted(db, records)
    await asyncio.gather(
        *(
            asyncio.to_thread(
                pt._add, {"publisher": name, "publisher_key": make_keypair()[1]}, "Ada"
            )
            for name in ("carol", "dana")
        ),
        asyncio.to_thread(pt.prune),
    )
    assert store.pending_removal() == pending
    assert set(store.load()) == {"alice", "carol", "dana"}


@pytest.mark.parametrize("cancel", [False, True])
async def test_commit_ack_loss_never_restores_committed_revocation(
    db, patched_async_session, monkeypatch, records, cancel
):
    user = await create_user(db)
    real_commit = db.commit
    commits = 0

    async def lost_ack():
        nonlocal commits
        commits += 1
        await real_commit()
        if commits == 2:
            if cancel:
                raise asyncio.CancelledError
            raise RuntimeError("synthetic commit acknowledgement lost")

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", lost_ack)
        with pytest.raises(asyncio.CancelledError if cancel else RuntimeError):
            await actions.remove(db, user, "bob")
    assert store.pending_removal() is None
    assert "bob" not in store.load()
    await startup._recover_publisher_removal()
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1
    assert store.pending_removal() is None and "bob" not in store.load()


@pytest.mark.parametrize("committed", [False, True])
async def test_live_and_replayed_removal_keep_request_context_without_leak(
    db, patched_async_session, monkeypatch, records, committed
):
    from app.core.request_context import request_client
    from app.services.event_bus import request_impersonation, request_origin
    from tests.services.test_audit_log_service import context

    user = await create_user(db)
    impersonator = uuid4()
    with monkeypatch.context() as patch:
        if committed:

            def failed_cleanup(audit_id):
                raise OSError("synthetic process interruption")

            patch.setattr(pt, "finish_removal", failed_cleanup)
        else:
            # A dead process cannot execute request compensation.
            patch.setattr(pt, "undo_untrust", lambda removed: None)
            patch.setattr(
                actions, "_record_removal", AsyncMock(side_effect=RuntimeError("dead worker"))
            )
        with context(
            client=("192.0.2.10", "agent-" + "x" * 300),
            origin="extension-origin-" + "x" * 30,
            impersonation=(str(impersonator), "role-" + "x" * 120),
        ):
            with pytest.raises((OSError, RuntimeError)):
                await actions.remove(db, user, "bob")
    pending = store.pending_removal()
    with context(
        client=("192.0.2.99", "ambient"),
        origin="automation",
        impersonation=(str(uuid4()), "ambient"),
    ):
        before = (request_client.get(), request_origin.get(), request_impersonation.get())
        await startup._recover_publisher_removal()
        assert (request_client.get(), request_origin.get(), request_impersonation.get()) == before
    row = await db.get(AuditLogEntry, UUID(pending.audit_id))
    assert row.ip == "192.0.2.10" and row.user_agent == ("agent-" + "x" * 300)[:255]
    assert row.origin == ("extension-origin-" + "x" * 30)[:20]
    assert row.impersonator_user_id == impersonator
    assert row.impersonated_role == ("role-" + "x" * 120)[:100]
    assert store.pending_removal() is None


@pytest.mark.parametrize("failure", ["rollback", "read"])
async def test_unverifiable_commit_stays_revoked_until_restart(
    db, patched_async_session, monkeypatch, records, failure
):
    user = await create_user(db)
    real_commit = db.commit
    commits = 0
    original = RuntimeError("synthetic commit failure")

    async def failed_commit():
        nonlocal commits
        commits += 1
        if commits == 2:
            raise original
        await real_commit()

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", failed_commit)
        patch.setattr(
            db,
            "rollback" if failure == "rollback" else "get",
            AsyncMock(side_effect=RuntimeError("database unavailable")),
        )
        with pytest.raises(RuntimeError) as raised:
            await actions.remove(db, user, "bob")
        assert raised.value is original
    pending = store.pending_removal()
    assert pending is not None and "bob" not in store.load()
    await db.rollback()
    await startup._recover_publisher_removal()
    assert store.pending_removal() is None and "bob" not in store.load()
    assert (await db.get(AuditLogEntry, UUID(pending.audit_id))).target_id == "bob"
    await startup._recover_publisher_removal()
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1


async def test_absent_read_after_connection_loss_is_not_rollback_proof(
    db, patched_async_session, monkeypatch, records
):
    user = await create_user(db)
    real_commit = db.commit
    commits = 0

    async def lost_connection():
        nonlocal commits
        commits += 1
        await real_commit()
        if commits == 2:
            raise RuntimeError("synthetic lost commit connection")

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", lost_connection)
        # A new/unreliable reader cannot prove the original transaction rolled back.
        patch.setattr(db, "get", AsyncMock(return_value=None))
        with pytest.raises(RuntimeError, match="lost commit connection"):
            await actions.remove(db, user, "bob")
    assert store.pending_removal() is not None
    assert "bob" not in store.load()
    await startup._recover_publisher_removal()
    assert store.pending_removal() is None and "bob" not in store.load()
    assert len((await db.scalars(select(AuditLogEntry))).all()) == 1


async def test_real_second_connection_absence_cannot_undo_writer_transaction(
    db, test_engine, patched_async_session, monkeypatch, records
):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    user = await create_user(db)
    original_record = store.load()["bob"]
    committing, release = asyncio.Event(), asyncio.Event()
    real_commit = db.commit
    commits = 0

    async def paused_commit():
        nonlocal commits
        commits += 1
        if commits == 2:
            committing.set()
            await release.wait()
        await real_commit()

    def interrupted_cleanup(audit_id):
        raise OSError("synthetic interruption after writer commit")

    with monkeypatch.context() as patch:
        patch.setattr(db, "commit", paused_commit)
        patch.setattr(pt, "finish_removal", interrupted_cleanup)
        request = asyncio.create_task(actions.remove(db, user, "bob"))
        async with asyncio.timeout(15):
            try:
                await committing.wait()
                pending = store.pending_removal()
                writer_transaction = db.get_transaction()
                writer_connection = await db.connection()
                removed = pt.PublisherTrust(
                    "bob",
                    original_record.key,
                    "app",
                    original_record.trusted_by,
                    original_record.trusted_at,
                    pending.audit_id,
                )
                reads = []
                async with async_sessionmaker(test_engine, expire_on_commit=False)() as reader:
                    real_get = reader.get

                    async def observed_get(model, identity):
                        result = await real_get(model, identity)
                        reads.append(result)
                        return result

                    patch.setattr(reader, "get", observed_get)
                    await actions._resolve_failed_removal_commit(
                        reader, pending, removed, writer_transaction, writer_connection
                    )
                assert reads == [None]  # Actual PostgreSQL SELECT on another connection.
                assert writer_transaction.is_active and writer_connection.in_transaction()
                assert store.pending_removal() == pending
                assert "bob" not in store.load()
            finally:
                release.set()
                with pytest.raises(OSError, match="after writer commit"):
                    await request
    assert store.pending_removal() == pending
    for _ in range(2):
        await startup._recover_publisher_removal()
    rows = (await db.scalars(select(AuditLogEntry))).all()
    assert len(rows) == 1 and rows[0].id == UUID(pending.audit_id)
    assert store.pending_removal() is None and "bob" not in store.load()


async def test_uuid_conflict_logs_fixed_message_without_exposing_pending_data(
    db, patched_async_session, records, caplog
):
    from app.services import audit_log

    pending, _ = await interrupted(db, records)
    await audit_log.record(
        db,
        entry_id=UUID(pending.audit_id),
        action="admin.extension.publisher.trusted",
        category="admin",
        target=("publisher", "private-collision-id", "private-collision-label"),
    )
    await db.commit()
    before = store.TRUST_STORE_PATH.read_bytes()
    caplog.clear()
    await startup._recover_publisher_removal()
    conflict_logs = [row for row in caplog.records if row.name == actions.__name__]
    assert len(conflict_logs) == 1
    assert conflict_logs[0].getMessage() == "Pending publisher removal audit UUID conflict"
    assert not conflict_logs[0].args and conflict_logs[0].exc_info is None
    for private_value in (
        pending.audit_id,
        pending.actor_id,
        pending.actor_email,
        pending.fingerprint,
        pending.publisher,
        "private-collision-id",
        "private-collision-label",
    ):
        assert private_value not in caplog.text
    assert store.TRUST_STORE_PATH.read_bytes() == before
    assert store.pending_removal() == pending
    assert set(store.load()) == {"alice"}
    rows = (await db.scalars(select(AuditLogEntry))).all()
    assert len(rows) == 1 and rows[0].id == UUID(pending.audit_id)
    assert rows[0].action == "admin.extension.publisher.trusted"
