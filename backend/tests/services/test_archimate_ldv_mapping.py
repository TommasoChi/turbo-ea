import json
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


@pytest.mark.parametrize("subtype", [None, "server"])
async def test_competing_default_writers_serialize_empty_scope(test_engine, subtype):
    import asyncio
    import uuid

    from fastapi import HTTPException
    from sqlalchemy import delete, select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.models.audit_log import AuditLogEntry
    from app.models.card_type import CardType
    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
    from app.models.user import User
    from app.schemas.archimate_ldv import LdvDefaultUpdate
    from app.services.archimate.ldv_mapping import replace_ldv_default
    from tests.conftest import create_card_type, create_role, create_user

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    key = "LdvRace" + uuid.uuid4().hex[:12]
    async with sessions() as setup:
        from app.models.role import Role

        had_role = await setup.scalar(select(Role.id).where(Role.key == "admin"))
        if not had_role:
            await create_role(setup)
        await create_card_type(setup, key=key)
        actor = await create_user(setup, email=key + "@test.com")
        # Eligible native keys can already exist when another committed test seeded them.
        for native in ("Device", "Node"):
            if not await setup.scalar(
                select(EnterpriseObject.id).where(EnterpriseObject.key == native)
            ):
                setup.add(EnterpriseObject(key=native, name=native))
        mappings = [
            EnterpriseObjectCardMapping(
                enterprise_object_key=k, card_type_key=key, card_subtype_key=subtype
            )
            for k in ("Device", "Node")
        ]
        setup.add_all(mappings)
        await setup.commit()
        actor_id = actor.id
        ids = [m.id for m in mappings]

    async def writer(mapping_id):
        async with sessions() as session:
            user = await session.get(User, actor_id)
            try:
                result = await replace_ldv_default(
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

    try:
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
                delete(EnterpriseObject).where(EnterpriseObject.key.in_(("Device", "Node")))
            )
            await cleanup.execute(delete(CardType).where(CardType.key == key))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            if not had_role:
                await cleanup.execute(delete(Role).where(Role.key == "admin"))
            await cleanup.commit()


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
