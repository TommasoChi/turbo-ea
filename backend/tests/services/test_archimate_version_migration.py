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


async def test_legacy_nested_profile_upgrade_projects_export_and_detail(client, db):
    import json

    from app.services.workspace_io import apply_bundle, build_bundle, diff_bundle, parse_bundle
    from app.services.workspace_io.bundle import WorkspaceBundle
    from tests.conftest import auth_headers, create_role

    await create_role(db)
    actor = await create_user(db)
    await provision_native_transfer(db)
    row = await create_diagram(db, user_id=actor.id)
    identifier = row.id
    xml = native_bundle(identifier).assets["native.xml"].decode()
    legacy_data = {"xml": xml, "archimate_version": {"legacy": "arbitrary"}, "custom": "keep"}
    connection = await db.connection()

    def upgrade(conn):
        with Operations.context(MigrationContext.configure(conn)):
            migration().downgrade()
        legacy = sa.Table("diagrams", sa.MetaData(), autoload_with=conn)
        conn.execute(
            legacy.update()
            .where(legacy.c.id == identifier)
            .values(kind="archimate", viewpoint_key="transfer", data=legacy_data)
        )
        with Operations.context(MigrationContext.configure(conn)):
            migration().upgrade()

    await connection.run_sync(upgrade)
    await db.refresh(row)
    digest = content_digest(row, set())
    assert row.data == legacy_data and row.archimate_version == "3.2"
    detail = await client.get(f"/api/v1/diagrams/{identifier}", headers=auth_headers(actor))
    assert detail.status_code == 200, detail.text
    assert detail.json()["archimate_version"] == "3.2"
    assert detail.json()["data"] == {"xml": xml, "custom": "keep"}
    assert detail.json()["content_digest"] == digest
    with parse_bundle(await build_bundle(db)) as exported:
        record = next(r for r in exported.rows("Diagrams") if r["id"] == str(identifier))
        assert record["archimate_version"] == "3.2"
        assert json.loads(record["data__meta"]) == {"custom": "keep"}
        imported_id = uuid.uuid4()
        record["id"] = str(imported_id)
        source = WorkspaceBundle(
            manifest={},
            sheets={"Diagrams": [record]},
            assets={record["data__xml__asset"]: exported.assets.get(record["data__xml__asset"])},
        )
        await db.refresh(row)
        assert row.data == legacy_data
        assert content_digest(row, set()) == digest
        preview = await diff_bundle(db, source, actor)
        assert preview.total_failed == 0, preview.as_dict()
        result = await apply_bundle(db, source, actor, native_revisions=preview.native_revisions)
        assert result.total_failed == 0, result.as_dict()
        imported = await db.get(Diagram, imported_id)
        assert imported.archimate_version == "3.2"
        assert imported.data["custom"] == "keep"
        assert "archimate_version" not in imported.data
        await db.refresh(row)
        assert row.data == legacy_data
        assert content_digest(row, set()) == digest
        record["data__meta"] = json.dumps({"custom": "keep", "archimate_version": "3.2"})
        refused = await diff_bundle(db, source, actor)
        assert refused.total_failed == 1, refused.as_dict()
        assert "not allowed in native metadata" in str(refused.as_dict())
