"""The native profile backfill changes no existing diagram or mapping content."""

import importlib.util
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from app.models.diagram import Diagram, diagram_cards
from app.services.archimate.sync_revision import content_digest
from tests.conftest import create_card, create_card_type, create_diagram, create_user
from tests.services.test_workspace_io_local_state import native_bundle, provision_native_transfer


def migration():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/225_archimate_version.py"
    spec = importlib.util.spec_from_file_location("profile_migration_225", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_only_native_rows_get_32(db):
    revision = migration()
    assert (revision.revision, revision.down_revision) == ("225", "224")
    actor = await create_user(db)
    await provision_native_transfer(db)
    await create_card_type(db)
    card = await create_card(db)
    connection = await db.connection()
    rows = [await create_diagram(db, user_id=actor.id, card_ids=(card.id,)) for _ in range(3)]
    ids = [row.id for row in rows]
    xml = native_bundle(uuid.uuid4()).assets["native.xml"].decode()

    def cycle(conn):
        with Operations.context(MigrationContext.configure(conn)):
            revision.downgrade()
        legacy = sa.Table("diagrams", sa.MetaData(), autoload_with=conn)
        conn.execute(
            legacy.update()
            .where(legacy.c.id == ids[0])
            .values(kind="archimate", data={"xml": xml}, viewpoint_key=None)
        )
        conn.execute(legacy.update().where(legacy.c.id == ids[2]).values(kind="boRelationship"))
        before = conn.execute(sa.select(legacy).order_by(legacy.c.id)).all()
        links_before = conn.execute(sa.select(diagram_cards)).all()
        with Operations.context(MigrationContext.configure(conn)):
            revision.upgrade()
        migrated = sa.Table("diagrams", sa.MetaData(), autoload_with=conn)
        assert [
            conn.scalar(sa.select(migrated.c.archimate_version).where(migrated.c.id == i))
            for i in ids
        ] == ["3.2", None, None]
        assert (
            conn.execute(
                sa.select(*(migrated.c[c.name] for c in legacy.c)).order_by(migrated.c.id)
            ).all()
            == before
        )
        assert conn.execute(sa.select(diagram_cards)).all() == links_before
        column = sa.inspect(conn).get_columns("diagrams")
        profile = next(c for c in column if c["name"] == "archimate_version")
        model = Diagram.__table__.c.archimate_version
        assert profile["nullable"] == model.nullable
        assert profile["default"] is None and model.server_default is None
        assert profile["type"].length == model.type.length
        for kind, version in [("archimate", None), ("archimate", "4.0"), ("drawio", "3.2")]:
            with pytest.raises(IntegrityError) as failure, conn.begin_nested():
                conn.execute(
                    migrated.insert().values(
                        id=uuid.uuid4(),
                        name="Invalid",
                        kind=kind,
                        archimate_version=version,
                        is_published=False,
                        access_mode="public",
                    )
                )
            assert failure.value.orig.__cause__.constraint_name == "ck_diagrams_archimate_version"
        with Operations.context(MigrationContext.configure(conn)):
            revision.downgrade()
            assert "archimate_version" not in {
                c["name"] for c in sa.inspect(conn).get_columns("diagrams")
            }
            revision.upgrade()
        assert (
            conn.execute(
                sa.select(*(migrated.c[c.name] for c in legacy.c)).order_by(migrated.c.id)
            ).all()
            == before
        )

    await connection.run_sync(cycle)
    await db.refresh(rows[0])
    digest = content_digest(rows[0], {card.id})
    assert rows[0].archimate_version == "3.2"
    await db.refresh(rows[0])
    assert content_digest(rows[0], {card.id}) == digest


async def test_normal_initialization_and_restart_preserve_migrated_content(
    test_engine, monkeypatch
):
    import json
    from unittest.mock import AsyncMock

    from alembic.config import Config
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.schema import CreateSchema, DropSchema

    from alembic import command
    from app import main
    from app.models.base import Base
    from app.models.enterprise_object import EnterpriseObjectCardMapping

    schema = "profile_restart_" + uuid.uuid4().hex
    async with test_engine.begin() as conn:
        await conn.execute(CreateSchema(schema))
    engine = create_async_engine(
        test_engine.url, connect_args={"server_settings": {"search_path": schema}}
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr("app.database.async_session", factory)
    monkeypatch.setattr(
        "app.services.extensions.startup.initialize_extensions", AsyncMock(return_value=[])
    )
    for key in ("RESET_DB", "SEED_DEMO", "SEED_BPM", "SEED_PPM", "SEED_SECURITY"):
        monkeypatch.setattr(main.settings, key, False)
    try:
        await main._migrate_and_seed(None)
        async with factory() as session:
            actor = await create_user(session)
            card = await create_card(session)
            diagram = await create_diagram(session, user_id=actor.id, card_ids=(card.id,))
            diagram.data = {
                "xml": native_bundle(diagram.id).assets["native.xml"].decode(),
                "custom": "preserve",
            }
            diagram.kind = "archimate"
            diagram.archimate_version = "3.2"
            session.add(
                EnterpriseObjectCardMapping(
                    enterprise_object_key="BusinessActor",
                    card_type_key="Application",
                    card_subtype_key="preserve",
                    is_ldv_default=True,
                )
            )
            await session.commit()
            identifier, card_id = diagram.id, card.id
            digest = content_digest(diagram, {card_id})

        def at_224(conn):
            with Operations.context(MigrationContext.configure(conn)):
                migration().downgrade()
            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = conn
            command.stamp(cfg, "224")

        async with engine.begin() as conn:
            await conn.run_sync(at_224)

        async def snapshot():
            async with engine.connect() as conn:
                tables = [
                    Base.metadata.tables[name]
                    for name in ("diagrams", "diagram_cards", "enterprise_object_card_mappings")
                ]
                records = []
                for table in tables:
                    columns = [c for c in table.c if c.name != "archimate_version"]
                    # The 224 schema deliberately has no profile column yet.
                    result = await conn.execute(
                        sa.select(*columns).order_by(*table.primary_key.columns)
                    )
                    records.append(
                        json.dumps(
                            [dict(row) for row in result.mappings()], default=str, sort_keys=True
                        )
                    )
                return records

        before = await snapshot()
        await main._migrate_and_seed(None)
        assert await snapshot() == before
        async with factory() as session:
            diagram = await session.get(Diagram, identifier)
            assert diagram.archimate_version == "3.2"
            assert content_digest(diagram, {card_id}) == digest
        await engine.dispose()
        # A new pool against the same schema exercises a restart, not an identity-map refresh.
        await main._migrate_and_seed(None)
        assert await snapshot() == before
        async with factory() as session:
            diagram = await session.get(Diagram, identifier)
            assert diagram.archimate_version == "3.2"
            assert content_digest(diagram, {card_id}) == digest
    finally:
        await engine.dispose()
        async with test_engine.begin() as conn:
            await conn.execute(DropSchema(schema, cascade=True))
