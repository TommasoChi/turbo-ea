import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from app.schemas.archimate_ldv import LdvScope
from app.services.archimate.ldv_mapping import resolve_ldv_shape

CASES = json.loads((Path(__file__).parents[1] / "fixtures/archimate/ldv_mapping.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_shared_mapping_cases(case):
    scopes = [LdvScope.model_validate(s) for s in case["scopes"]]
    result = resolve_ldv_shape(case["type_key"], case["subtype_key"], scopes)
    assert result.model_dump() == case["result"]


@asynccontextmanager
async def _committed_scope(test_engine, subtype=None, *, has_default=False):
    import uuid

    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.audit_log import AuditLogEntry
    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
    from app.models.role import Role
    from app.models.user import User
    from tests.conftest import create_card_type, create_role, create_user

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "LdvRace" + uuid.uuid4().hex[:12]
    inserted_native_keys = []
    async with sessions() as setup:
        had_role = await setup.scalar(select(Role.id).where(Role.key == "admin"))
        if not had_role:
            await create_role(setup)
        await create_card_type(setup, key=key)
        actor = await create_user(setup, email=key + "@test.com")
        for native in ("Device", "Node"):
            if not await setup.scalar(
                select(EnterpriseObject.id).where(EnterpriseObject.key == native)
            ):
                setup.add(EnterpriseObject(key=native, name=native))
                inserted_native_keys.append(native)
        mappings = [
            EnterpriseObjectCardMapping(
                enterprise_object_key=native,
                card_type_key=key,
                card_subtype_key=subtype,
                is_ldv_default=has_default and index == 0,
            )
            for index, native in enumerate(("Device", "Node"))
        ]
        setup.add_all(mappings)
        await setup.commit()
        actor_id, ids = actor.id, [m.id for m in mappings]
    try:
        yield sessions, actor_id, key, ids
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(
                delete(AuditLogEntry).where(AuditLogEntry.actor_user_id == actor_id)
            )
            await cleanup.execute(
                delete(EnterpriseObjectCardMapping).where(
                    EnterpriseObjectCardMapping.card_type_key == key
                )
            )
            await cleanup.execute(
                delete(EnterpriseObject).where(EnterpriseObject.key.in_(inserted_native_keys))
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            if not had_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            await cleanup.commit()


@pytest.mark.parametrize("subtype", [None, "server"])
async def test_competing_default_writers_serialize_empty_scope(test_engine, subtype):
    import asyncio

    from fastapi import HTTPException
    from sqlalchemy import select

    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.archimate_ldv import LdvDefaultUpdate
    from app.services.archimate.ldv_mapping import replace_ldv_default

    async with _committed_scope(test_engine, subtype) as (sessions, actor_id, key, ids):

        async def writer(mapping_id):
            async with sessions() as session:
                user = await session.get(User, actor_id)
                try:
                    result, _ = await replace_ldv_default(
                        session,
                        user,
                        LdvDefaultUpdate(
                            card_type_key=key,
                            card_subtype_key=subtype,
                            mapping_id=mapping_id,
                            expected_mapping_id=None,
                        ),
                    )
                    await session.commit()
                    return result.default_mapping_id
                except HTTPException as error:
                    assert error.status_code == 409
                    await session.rollback()
                    return "stale"

        results = await asyncio.wait_for(asyncio.gather(*(writer(i) for i in ids)), timeout=15)
        assert results.count("stale") == 1
        async with sessions() as check:
            defaults = (
                await check.scalars(
                    select(EnterpriseObjectCardMapping).where(
                        EnterpriseObjectCardMapping.card_type_key == key,
                        EnterpriseObjectCardMapping.is_ldv_default.is_(True),
                    )
                )
            ).all()
            assert len(defaults) == 1
            assert str(defaults[0].id) in results


@pytest.mark.parametrize("subtype", [None, "server"])
async def test_migration_preserves_legacy_rows_and_enforces_one_default(db, subtype):
    import importlib.util
    import uuid

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import IntegrityError

    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
    from tests.conftest import create_card_type

    await create_card_type(db)
    db.add_all([EnterpriseObject(key=k, name=k) for k in ("Device", "Node")])
    await db.flush()
    migration_path = Path(__file__).parents[2] / "alembic/versions/222_archimate_ldv_defaults.py"
    module_spec = importlib.util.spec_from_file_location("ldv_migration", migration_path)
    migration = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(migration)
    connection = await db.connection()
    legacy_id = uuid.uuid4()

    def run_migration(sync_connection):
        with Operations.context(MigrationContext.configure(sync_connection)):
            migration.downgrade()
            legacy = sa.table(
                "enterprise_object_card_mappings",
                sa.column("id", sa.Uuid()),
                sa.column("enterprise_object_key"),
                sa.column("card_type_key"),
                sa.column("card_subtype_key"),
            )
            sync_connection.execute(
                legacy.insert().values(
                    id=legacy_id,
                    enterprise_object_key="Device",
                    card_type_key="Application",
                    card_subtype_key=subtype,
                )
            )
            migration.upgrade()

    await connection.run_sync(run_migration)
    legacy = await db.get(EnterpriseObjectCardMapping, legacy_id)
    assert legacy.is_ldv_default is False
    legacy.is_ldv_default = True
    await db.flush()
    with pytest.raises(IntegrityError), db.no_autoflush:
        async with db.begin_nested():
            db.add(
                EnterpriseObjectCardMapping(
                    enterprise_object_key="Node",
                    card_type_key="Application",
                    card_subtype_key=subtype,
                    is_ldv_default=True,
                )
            )
            await db.flush()


@pytest.mark.parametrize("subtype", [None, "server"])
async def test_default_write_reads_only_exact_scope(db, admin_user, subtype):
    from sqlalchemy import event

    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
    from app.schemas.archimate_ldv import LdvDefaultUpdate
    from app.services.archimate.ldv_mapping import replace_ldv_default
    from tests.conftest import create_card_type

    await create_card_type(db, key="ExactLdv")
    db.add(EnterpriseObject(key="Device", name="Device"))
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key="Device", card_type_key="ExactLdv", card_subtype_key=subtype
    )
    db.add(mapping)
    await db.flush()
    statements = []
    connection = await db.connection()

    def capture(conn, cursor, statement, parameters, context, executemany):
        if statement.startswith("SELECT") and "JOIN enterprise_objects" in statement:
            statements.append(statement)

    event.listen(connection.sync_connection, "before_cursor_execute", capture)
    try:
        result, _ = await replace_ldv_default(
            db,
            admin_user,
            LdvDefaultUpdate(
                card_type_key="ExactLdv",
                card_subtype_key=subtype,
                mapping_id=mapping.id,
                expected_mapping_id=None,
            ),
        )
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", capture)
    assert result.default_mapping_id == str(mapping.id)
    assert len(statements) == 1
    assert "WHERE" in statements[0]
    where = statements[0].split("WHERE", 1)[1]
    assert "enterprise_object_card_mappings.card_type_key =" in where
    assert (
        "enterprise_object_card_mappings.card_subtype_key IS NULL"
        if subtype is None
        else "enterprise_object_card_mappings.card_subtype_key ="
    ) in where
    assert "FOR UPDATE" in where


@pytest.mark.parametrize("delete_first", [True, False])
async def test_replacement_deleted_concurrently_keeps_previous_default(
    test_engine, monkeypatch, delete_first
):
    import asyncio

    from fastapi import HTTPException
    from sqlalchemy import delete, event

    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.archimate_ldv import LdvDefaultUpdate
    from app.services.archimate.ldv_mapping import replace_ldv_default

    async with _committed_scope(test_engine, has_default=True) as (sessions, actor_id, key, ids):
        old_id, replacement_id = ids
        async with sessions() as deleting, sessions() as writing:
            user = await writing.get(User, actor_id)
            deletion = delete(EnterpriseObjectCardMapping).where(
                EnterpriseObjectCardMapping.id == replacement_id
            )
            if delete_first:
                await deleting.execute(deletion)
            query_started = asyncio.Event()
            connection = await writing.connection()

            def capture(conn, cursor, statement, parameters, context, executemany):
                if statement.startswith("SELECT") and "JOIN enterprise_objects" in statement:
                    query_started.set()

            event.listen(connection.sync_connection, "before_cursor_execute", capture)
            query_returned, proceed = asyncio.Event(), asyncio.Event()
            execute = writing.execute

            async def pause_after_read(statement, *args, **kwargs):
                result = await execute(statement, *args, **kwargs)
                if "JOIN enterprise_objects" in str(statement):
                    query_returned.set()
                    await proceed.wait()
                return result

            if not delete_first:
                monkeypatch.setattr(writing, "execute", pause_after_read)
            task = asyncio.create_task(
                replace_ldv_default(
                    writing,
                    user,
                    LdvDefaultUpdate(
                        card_type_key=key,
                        card_subtype_key=None,
                        mapping_id=replacement_id,
                        expected_mapping_id=old_id,
                    ),
                )
            )
            await asyncio.wait_for(query_started.wait(), timeout=10)
            try:
                if delete_first:
                    await deleting.commit()
                    with pytest.raises(HTTPException) as error:
                        await asyncio.wait_for(task, timeout=10)
                    assert error.value.status_code == 422
                else:
                    await asyncio.wait_for(query_returned.wait(), timeout=10)
                    deletion_task = asyncio.create_task(deleting.execute(deletion))
                    try:
                        with pytest.raises(TimeoutError):
                            await asyncio.wait_for(asyncio.shield(deletion_task), timeout=0.2)
                    finally:
                        if deletion_task.done():
                            await deleting.rollback()
                        proceed.set()
                        await asyncio.wait_for(task, timeout=10)
                        await writing.commit()
                        await asyncio.wait_for(deletion_task, timeout=10)
                        await deleting.rollback()
            finally:
                event.remove(connection.sync_connection, "before_cursor_execute", capture)
                await writing.rollback()
        async with sessions() as check:
            old = await check.get(EnterpriseObjectCardMapping, old_id)
            assert old.is_ldv_default is delete_first


async def test_competing_writers_cleanup_preserves_preexisting_native_objects(test_engine):
    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.enterprise_object import EnterpriseObject

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    inserted_keys = []
    async with sessions() as setup:
        for native in ("Device", "Node"):
            if not await setup.scalar(
                select(EnterpriseObject.id).where(EnterpriseObject.key == native)
            ):
                setup.add(EnterpriseObject(key=native, name="Pre-existing " + native))
                inserted_keys.append(native)
        await setup.commit()
    try:
        await test_competing_default_writers_serialize_empty_scope(test_engine, None)
        async with sessions() as check:
            retained = set(
                await check.scalars(
                    select(EnterpriseObject.key).where(EnterpriseObject.key.in_(("Device", "Node")))
                )
            )
            assert retained == {"Device", "Node"}
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(
                delete(EnterpriseObject).where(EnterpriseObject.key.in_(inserted_keys))
            )
            await cleanup.commit()
