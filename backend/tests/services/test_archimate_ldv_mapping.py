import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from starlette.requests import Request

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
async def test_migration_preserves_legacy_rows_and_enforces_one_default(test_engine, subtype):
    import importlib.util
    import uuid

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import IntegrityError

    from tests.services.legacy_archimate_schema import isolated_schema, legacy_schema, reflect

    migration_path = Path(__file__).parents[2] / "alembic/versions/222_archimate_ldv_defaults.py"
    module_spec = importlib.util.spec_from_file_location("ldv_migration", migration_path)
    migration = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(migration)

    def exercise(conn):
        # The 222 mapping table stayed unchanged through 224. Keep the cycle off
        # the live ORM schema, whose default index includes version from 227.
        names = ("card_types", "enterprise_objects", "enterprise_object_card_mappings")
        schema = legacy_schema("224")
        schema.create_all(conn, tables=[schema.tables[n] for n in names])
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
            tables = reflect(conn, *names)
            assert "is_ldv_default" not in tables[names[2]].c
            conn.execute(
                tables["card_types"]
                .insert()
                .values(
                    id=uuid.uuid4(),
                    key="Application",
                    label="Application",
                    icon="x",
                    color="#112233",
                    has_hierarchy=False,
                    has_successors=False,
                    allow_card_logo=False,
                    fields_schema=[],
                    built_in=True,
                    is_hidden=False,
                    sort_order=0,
                )
            )
            for key in ("Device", "Node"):
                conn.execute(
                    tables["enterprise_objects"]
                    .insert()
                    .values(
                        id=uuid.uuid4(),
                        key=key,
                        name=key,
                        icon="x",
                        color="#112233",
                        is_standard=True,
                        is_locked=False,
                        is_hidden=False,
                        sort_order=0,
                    )
                )
            legacy_id = uuid.uuid4()
            scope = dict(card_type_key="Application", card_subtype_key=subtype)
            conn.execute(
                tables[names[2]]
                .insert()
                .values(id=legacy_id, enterprise_object_key="Device", **scope)
            )
            migration.upgrade()
        current = reflect(conn, names[2])[names[2]]
        assert (
            conn.scalar(sa.select(current.c.is_ldv_default).where(current.c.id == legacy_id))
            is False
        )
        conn.execute(current.update().where(current.c.id == legacy_id).values(is_ldv_default=True))
        with pytest.raises(IntegrityError), conn.begin_nested():
            conn.execute(
                current.insert().values(
                    id=uuid.uuid4(), enterprise_object_key="Node", is_ldv_default=True, **scope
                )
            )

    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            await conn.run_sync(exercise)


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


@pytest.mark.parametrize("subtype", [None, "server"])
@pytest.mark.parametrize("second_writer", ["combined", "default"])
async def test_two_writers_one_scope(test_engine, subtype, second_writer):
    import asyncio

    from fastapi import HTTPException
    from sqlalchemy import select

    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.archimate_ldv import LdvDefaultUpdate
    from app.schemas.metamodel_type import ArchimateShapeChoice
    from app.services.archimate.ldv_mapping import apply_type_shape_choice, replace_ldv_default

    async with _committed_scope(test_engine, subtype) as (sessions, actor_id, key, ids):
        async with sessions() as setup:
            card_type = await setup.scalar(select(CardType).where(CardType.key == key))
            card_type.subtypes = [{"key": "server", "label": "Server"}]
            await setup.commit()

        async def writer(element):
            async with sessions() as session:
                actor = await session.get(User, actor_id)
                card_type = await session.scalar(
                    select(CardType).where(CardType.key == key).with_for_update()
                )
                try:
                    if element == "Node" and second_writer == "default":
                        await replace_ldv_default(
                            session,
                            actor,
                            LdvDefaultUpdate(
                                card_type_key=key,
                                card_subtype_key=subtype,
                                mapping_id=ids[1],
                                expected_mapping_id=None,
                            ),
                        )
                    else:
                        await apply_type_shape_choice(
                            session,
                            actor,
                            card_type,
                            ArchimateShapeChoice(
                                subtype_key=subtype,
                                element_key=element,
                                expected_default_mapping_id=None,
                            ),
                        )
                    await session.commit()
                    return element
                except HTTPException as error:
                    assert error.status_code == 409
                    assert error.detail["card_type_key"] == key
                    assert error.detail["card_subtype_key"] == subtype
                    assert error.detail["default_mapping_id"] in {str(i) for i in ids}
                    await session.rollback()
                    return "stale"

        results = await asyncio.wait_for(
            asyncio.gather(writer("Device"), writer("Node")), timeout=15
        )
        assert results.count("stale") == 1
        async with sessions() as check:
            mappings = (
                await check.scalars(
                    select(EnterpriseObjectCardMapping).where(
                        EnterpriseObjectCardMapping.card_type_key == key
                    )
                )
            ).all()
            assert len(mappings) == 2
            assert sum(m.is_ldv_default for m in mappings) == 1


async def test_combined_choice_reuses_concurrent_association(test_engine):
    import asyncio

    from sqlalchemy import delete, select

    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.metamodel_type import ArchimateShapeChoice
    from app.services.archimate.ldv_mapping import apply_type_shape_choice

    async with _committed_scope(test_engine) as (sessions, actor_id, key, ids):
        async with sessions() as setup:
            await setup.execute(
                delete(EnterpriseObjectCardMapping).where(EnterpriseObjectCardMapping.id == ids[0])
            )
            await setup.commit()
        inserted = asyncio.Event()
        ready = asyncio.Event()

        async def association_writer():
            async with sessions() as session:
                row = EnterpriseObjectCardMapping(enterprise_object_key="Device", card_type_key=key)
                session.add(row)
                await session.flush()
                inserted.set()
                await ready.wait()
                await session.commit()
                return row.id

        async def combined_writer():
            await inserted.wait()
            async with sessions() as session:
                actor = await session.get(User, actor_id)
                # Announce the competing transaction before requesting its type lock.
                ready.set()
                card_type = await session.scalar(
                    select(CardType).where(CardType.key == key).with_for_update()
                )
                audits = await apply_type_shape_choice(
                    session,
                    actor,
                    card_type,
                    ArchimateShapeChoice(
                        subtype_key=None, element_key="Device", expected_default_mapping_id=None
                    ),
                )
                assert len(audits) == 1
                await session.commit()

        mapping_id, _ = await asyncio.wait_for(
            asyncio.gather(association_writer(), combined_writer()), timeout=15
        )
        async with sessions() as check:
            mappings = (
                await check.scalars(
                    select(EnterpriseObjectCardMapping).where(
                        EnterpriseObjectCardMapping.card_type_key == key,
                        EnterpriseObjectCardMapping.enterprise_object_key == "Device",
                    )
                )
            ).all()
            assert len(mappings) == 1
            assert mappings[0].id == mapping_id
            assert mappings[0].is_ldv_default is True


async def test_generic_mapping_insert_during_combined_write(test_engine, monkeypatch):
    import asyncio

    from sqlalchemy import delete, select
    from sqlalchemy.sql.dml import Insert

    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.metamodel_type import ArchimateShapeChoice
    from app.services.archimate.ldv_mapping import apply_type_shape_choice

    async with _committed_scope(test_engine) as (sessions, actor_id, key, ids):
        async with sessions() as setup:
            await setup.execute(
                delete(EnterpriseObjectCardMapping).where(EnterpriseObjectCardMapping.id == ids[0])
            )
            await setup.commit()
        insertion_started = asyncio.Event()
        combined_insert_started = asyncio.Event()
        async with sessions() as combined:
            actor = await combined.get(User, actor_id)
            # Match the common lock used by both explicit-default entry points.
            card_type = await combined.scalar(
                select(CardType).where(CardType.key == key).with_for_update(key_share=True)
            )

            scalar = combined.scalar

            async def observe_combined_insert(statement, *args, **kwargs):
                if isinstance(statement, Insert):
                    combined_insert_started.set()
                return await scalar(statement, *args, **kwargs)

            monkeypatch.setattr(combined, "scalar", observe_combined_insert)

            async def generic_writer():
                async with sessions() as generic:
                    row = EnterpriseObjectCardMapping(
                        enterprise_object_key="Device", card_type_key=key
                    )
                    generic.add(row)
                    await generic.flush()
                    insertion_started.set()
                    # Keep the inserted row uncommitted until the competing insert.
                    await combined_insert_started.wait()
                    await generic.commit()
                    return row.id

            async def choose():
                await insertion_started.wait()
                await apply_type_shape_choice(
                    combined,
                    actor,
                    card_type,
                    ArchimateShapeChoice(
                        subtype_key=None, element_key="Device", expected_default_mapping_id=None
                    ),
                )
                await combined.commit()

            mapping_id, _ = await asyncio.wait_for(
                asyncio.gather(generic_writer(), choose()), timeout=15
            )
        async with sessions() as check:
            row = await check.get(EnterpriseObjectCardMapping, mapping_id)
            assert row.is_ldv_default is True


@pytest.mark.parametrize("command", ["shape", "color", "fields"])
async def test_initiative_combined_edit_serializes_with_timeline_settings(
    test_engine, monkeypatch, command
):
    import asyncio

    from sqlalchemy import delete, select

    from app.api.v1.metamodel import update_type
    from app.models.app_settings import AppSettings
    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.metamodel_type import MetamodelTypePatchRequest
    from app.schemas.ppm_timeline import PmlTimelineUpdate
    from app.services.ppm_timeline import save_timeline_mapping
    from tests.conftest import auth_headers, create_card_type

    fields = [
        {
            "section": "Timeline",
            "fields": [
                {"key": key, "type": "date", "label": key} for key in ("actualStart", "actualEnd")
            ],
        }
    ]
    async with _committed_scope(test_engine) as (sessions, actor_id, key, ids):
        async with sessions() as setup:
            await create_card_type(setup, key="Initiative", fields_schema=fields, color="#aabbcc")
            setup.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
            await setup.commit()
        try:
            async with sessions() as timeline, sessions() as combined:
                actor = await combined.get(User, actor_id)
                await timeline.execute(
                    select(AppSettings.id).where(AppSettings.id == "default").with_for_update()
                )
                settings_requested = asyncio.Event()
                execute = combined.execute

                async def observe_settings_lock(statement, *args, **kwargs):
                    if "app_settings" in str(statement) and "FOR UPDATE" in str(statement):
                        settings_requested.set()
                    return await execute(statement, *args, **kwargs)

                monkeypatch.setattr(combined, "execute", observe_settings_lock)
                body = {"fields_schema": fields}
                if command == "shape":
                    body["archimate_shape_choice"] = dict(
                        subtype_key=None, element_key="Device", expected_default_mapping_id=None
                    )
                elif command == "color":
                    body.update(color="#112233", expected_color="#aabbcc")

                async def settings_writer():
                    await settings_requested.wait()
                    await save_timeline_mapping(
                        timeline,
                        PmlTimelineUpdate(
                            actual_start_key="actualStart", actual_end_key="actualEnd"
                        ),
                    )
                    await timeline.commit()

                result, timeline_result = await asyncio.wait_for(
                    asyncio.gather(
                        update_type(
                            key="Initiative",
                            http_request=Request(
                                {
                                    "type": "http",
                                    "query_string": b"",
                                    "headers": [
                                        (key.lower().encode(), value.encode())
                                        for key, value in auth_headers(actor).items()
                                    ],
                                }
                            ),
                            request=MetamodelTypePatchRequest.model_validate(body),
                            db=combined,
                            user=actor,
                        ),
                        settings_writer(),
                        return_exceptions=True,
                    ),
                    timeout=15,
                )
                assert timeline_result is None, repr(timeline_result)
                assert not isinstance(result, BaseException), repr(result)
                assert result["key"] == "Initiative"
                if command == "color":
                    assert result["color"] == "#112233"
                elif command == "shape":
                    mapping = await combined.scalar(
                        select(EnterpriseObjectCardMapping).where(
                            EnterpriseObjectCardMapping.card_type_key == "Initiative"
                        )
                    )
                    assert mapping.is_ldv_default is True
        finally:
            async with sessions() as cleanup:
                await cleanup.execute(
                    delete(EnterpriseObjectCardMapping).where(
                        EnterpriseObjectCardMapping.card_type_key == "Initiative"
                    )
                )
                await cleanup.execute(delete(CardType).where(CardType.key == "Initiative"))
                await cleanup.execute(delete(AppSettings).where(AppSettings.id == "default"))
                await cleanup.commit()
