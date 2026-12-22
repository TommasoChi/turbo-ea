"""Competing account edits use distinct PostgreSQL transactions."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import auth, users
from app.models.audit_log import AuditLogEntry
from app.models.role import Role
from app.models.user import User
from tests.conftest import create_role, create_user


@pytest.fixture
async def accounts(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions.begin() as setup:
        await create_role(setup, key="admin", label="Admin", permissions={"*": True})
        await create_role(setup, key="viewer", label="Viewer", permissions={})
        temporary = await create_user(setup)
        temporary.access_expires_at = datetime.now(UTC) + timedelta(days=1)
        first = await create_user(setup)
        second = await create_user(setup)
    try:
        yield sessions, temporary.id, first.id, second.id
    finally:
        async with sessions.begin() as cleanup:
            ids = [temporary.id, first.id, second.id]
            await cleanup.execute(delete(AuditLogEntry).where(AuditLogEntry.actor_user_id.in_(ids)))
            await cleanup.execute(delete(User).where(User.id.in_(ids)))
            await cleanup.execute(delete(Role).where(Role.key.in_(["admin", "viewer"])))


async def wait_for_lock(observer, task, blocked, blocker):
    async with asyncio.timeout(10):
        while not task.done():
            if blocker in await observer.scalar(select(func.pg_blocking_pids(blocked))):
                return
            await asyncio.sleep(0.01)
        await task
        pytest.fail("The competing writer completed before the first transaction committed")


@pytest.mark.parametrize("operation", ["individual", "bulk", "directory", "delete"])
async def test_overlapping_admin_removals_keep_one_permanent_admin(accounts, operation):
    sessions, actor_id, first_id, second_id = accounts
    async with sessions() as first, sessions() as second, sessions() as observer:
        actor = await second.get(User, actor_id)
        target = await second.get(User, second_id)
        mapped = await first.get(User, first_id)
        blocker = await first.scalar(select(func.pg_backend_pid()))
        blocked = await second.scalar(select(func.pg_backend_pid()))
        changes, _ = await auth._apply_directory_role(first, mapped, "viewer")
        assert changes

        async def change_other():
            if operation == "directory":
                result = await auth._apply_directory_role(second, target, "viewer")
                await second.commit()
                return result
            if operation == "bulk":
                return await users.bulk_update_users(
                    users.UserBulkUpdate(ids=[str(second_id)], updates={"role": "viewer"}),
                    db=second,
                    current_user=actor,
                )
            if operation == "delete":
                return await users.delete_user(str(second_id), db=second, current_user=actor)
            return await users.update_user(
                str(second_id), users.UserUpdate(is_active=False), db=second, current_user=actor
            )

        task = asyncio.create_task(change_other())
        try:
            await wait_for_lock(observer, task, blocked, blocker)
            await first.commit()
            if operation == "directory":
                assert await task == (None, {"last_admin_kept": True})
            else:
                with pytest.raises(HTTPException) as refused:
                    await task
                assert refused.value.status_code == 400
            survivors = await observer.scalars(
                select(User.id).where(
                    User.role == "admin", User.is_active.is_(True), User.access_expires_at.is_(None)
                )
            )
            assert survivors.all() == [second_id]
        finally:
            await first.rollback()
            await asyncio.gather(task, return_exceptions=True)


async def test_user_deleted_during_migration_has_both_assignment_events(accounts, monkeypatch):
    from types import SimpleNamespace

    from app.models.card import Card
    from app.models.card_type import CardType
    from app.models.event import Event
    from app.models.migration import IdentityMap, Migration
    from app.models.mutation_batch import MutationBatch
    from app.models.stakeholder import Stakeholder
    from app.services.event_bus import request_batch_id
    from app.services.migration import apply as migration
    from tests.conftest import create_card, create_card_type
    from tests.migration_helpers import make_migration
    from tests.services.test_migration_apply_exact import identity, stage

    sessions, actor_id, holder_id, _ = accounts
    async with sessions.begin() as setup:
        actor = await setup.get(User, actor_id)
        holder = await setup.get(User, holder_id)
        await create_card_type(setup)
        card = await create_card(setup)
        batch = await make_migration(setup, user=actor)
        batch_id = batch.id
        await identity(setup, "app", card.id)
        await identity(setup, holder.email, holder.id, kind="user")
        await stage(
            setup,
            SimpleNamespace(m=batch),
            "subscription",
            "s1",
            data={"entity_id": "app", "user_email": holder.email},
        )
    token = request_batch_id.set(None)
    try:
        async with sessions() as importer, sessions() as remover, sessions() as observer:
            actor = await importer.get(User, actor_id)
            deleting_actor = await remover.get(User, actor_id)
            batch = await importer.get(Migration, batch_id)
            blocker = await importer.scalar(select(func.pg_backend_pid()))
            blocked = await remover.scalar(select(func.pg_backend_pid()))
            task = None
            apply_cards = migration._apply_card_pass

            async def concurrent_delete(*args):
                nonlocal task
                # Start deletion before the first card write. After the insert
                # even a bare foreign key could make the deletion wait.
                task = asyncio.create_task(
                    users.delete_user(str(holder_id), db=remover, current_user=deleting_actor)
                )
                await wait_for_lock(observer, task, blocked, blocker)
                return await apply_cards(*args)

            monkeypatch.setattr(migration, "_apply_card_pass", concurrent_delete)
            try:
                result = await migration.apply_migration(importer, batch, actor)
                assert result["per_pass"]["subscription"]["created"] == 1
                await importer.commit()
                assert task is not None
                await task
            finally:
                await importer.rollback()
                if task is not None:
                    await asyncio.gather(task, return_exceptions=True)
            assert await observer.get(User, holder_id) is None
            assert await observer.scalar(select(Stakeholder.id)) is None
            events = (await observer.scalars(select(Event).where(Event.card_id == card.id))).all()
            assert sorted(e.event_type for e in events) == [
                "stakeholder.added",
                "stakeholder.removed",
            ]
            assert len({e.data["stakeholder_id"] for e in events}) == 1
    finally:
        request_batch_id.reset(token)
        async with sessions.begin() as cleanup:
            await cleanup.execute(delete(Event).where(Event.card_id == card.id))
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor_id)
            )
            await cleanup.execute(
                delete(IdentityMap).where(IdentityMap.target_id.in_([card.id, holder_id]))
            )
            await cleanup.execute(delete(Migration).where(Migration.id == batch_id))
            await cleanup.execute(delete(Card).where(Card.id == card.id))
            await cleanup.execute(delete(CardType).where(CardType.key == "Application"))


@pytest.mark.parametrize("has_previous_login", [False, True])
async def test_a_stale_session_cannot_overwrite_a_more_recent_login(
    accounts, monkeypatch, has_previous_login
):
    from app.services import session_activity

    sessions, _, account_id, _ = accounts
    now = datetime.now(UTC)
    previous = now - timedelta(minutes=10) if has_previous_login else None
    if previous is not None:
        async with sessions.begin() as setup:
            user = await setup.get(User, account_id)
            user.last_login = previous

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(session_activity, "datetime", Frozen)
    async with sessions() as first, sessions() as second, sessions() as observer:
        initial = await first.get(User, account_id)
        stale = await second.get(User, account_id)
        assert initial.last_login == stale.last_login == previous
        blocker = await first.scalar(select(func.pg_backend_pid()))
        blocked = await second.scalar(select(func.pg_backend_pid()))
        latest = now
        assert await session_activity.touch_last_login(first, initial, {}) is True
        now -= timedelta(seconds=1)
        task = asyncio.create_task(session_activity.touch_last_login(second, stale, {}))
        try:
            await wait_for_lock(observer, task, blocked, blocker)
            await first.commit()
            assert await task is False
            await second.commit()
            assert (
                await observer.scalar(select(User.last_login).where(User.id == account_id))
                == latest
            )
        finally:
            await first.rollback()
            await asyncio.gather(task, return_exceptions=True)
