"""The native profile backfill changes no existing diagram or mapping content."""

import asyncio
import importlib.util
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import main
from app.database import get_db
from app.models.app_settings import AppSettings
from app.models.base import Base
from app.models.diagram import Diagram
from app.services.archimate.sync_revision import content_digest
from tests.conftest import auth_headers, create_user
from tests.services.legacy_archimate_schema import CATALOGUES, initialize, isolated_schema, reflect
from tests.services.test_workspace_io_local_state import native_bundle


def migration():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/225_archimate_version.py"
    spec = importlib.util.spec_from_file_location("profile_migration_225", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TRACKED = (*CATALOGUES, "diagrams", "diagram_cards", "archimate_relation_mappings")
HEAD = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()


def populate(conn, revision):
    tables = initialize(conn, revision)

    def insert(table, **values):
        key = uuid.uuid4()
        conn.execute(tables[table].insert().values(id=key, **values))
        return key

    card = insert(
        "cards",
        type="Application",
        name="Historical",
        status="ACTIVE",
        approval_status="DRAFT",
        data_quality=0,
    )
    for type_key in ("Local", "Application"):
        insert(
            "card_types",
            key=type_key,
            label=type_key,
            icon="x",
            color="#112233",
            has_hierarchy=False,
            has_successors=False,
            allow_card_logo=False,
            subtypes=[],
            fields_schema=[],
            built_in=type_key == "Application",
            is_hidden=False,
            sort_order=0,
        )
    conn.execute(
        tables["app_settings"]
        .insert()
        .values(id="default", general_settings={"archimateEnabled": False})
    )
    for key in ("BusinessActor", "BusinessProcess"):
        insert(
            "enterprise_objects",
            key=key,
            name=key,
            layer="business",
            icon="icon",
            color="#112233",
            is_standard=True,
            is_locked=False,
            is_hidden=False,
            sort_order=8,
        )
    insert(
        "archimate_viewpoints",
        key="transfer",
        name="Historical",
        icon="x",
        layer="business",
        domains=["business"],
        is_standard=False,
        is_hidden=False,
        sort_order=5,
    )
    xml = native_bundle(uuid.uuid4()).assets["native.xml"].decode()
    insert(
        "archimate_viewpoint_examples",
        viewpoint_key="transfer",
        name="Historical",
        exchange_xml=xml,
    )
    insert(
        "archimate_viewpoint_tab_cards",
        viewpoint_key="transfer",
        tab_key="business",
        card_type_key="Local",
    )
    insert(
        "enterprise_object_card_mappings",
        enterprise_object_key="BusinessActor",
        card_type_key="Application",
        is_ldv_default=False,
    )
    for key in ("BusinessActor", "BusinessProcess"):
        insert("archimate_viewpoint_objects", viewpoint_key="transfer", enterprise_object_key=key)
        insert(
            "enterprise_object_card_mappings",
            enterprise_object_key=key,
            card_type_key="Local",
            is_ldv_default=False,
        )
    insert(
        "enterprise_object_card_mappings",
        enterprise_object_key="BusinessActor",
        card_type_key="Local",
        card_subtype_key="retired",
        is_ldv_default=True,
    )
    for key, relationship, access, inverse in (
        ("localAccess", "Access", "crud", True),
        ("removed", None, None, False),
        ("localSuccessor", "Serving", None, True),
    ):
        insert(
            "relation_types",
            key=key,
            label=key,
            cardinality="n:m",
            attributes_schema=[],
            built_in=False,
            is_hidden=False,
            sort_order=1,
            source_type_key="Local",
            target_type_key="Local",
            archimate_type=relationship,
            archimate_access=access,
            archimate_reversed=inverse,
        )
    for kind, viewpoint in (
        ("archimate", "transfer"),
        ("archimate", None),
        ("drawio", None),
        ("boRelationship", None),
    ):
        native = kind == "archimate"
        values = {"archimate_version": "3.2" if native else None} if revision == "225" else {}
        identifier = insert(
            "diagrams",
            name=kind,
            kind=kind,
            data={
                "xml": xml if native else "<mxGraphModel/>",
                "custom": "keep",
                "archimate_version": {"legacy": "arbitrary"},
            },
            viewpoint_key=viewpoint,
            is_published=False,
            access_mode="public",
            **values,
        )
        if viewpoint or not native:
            conn.execute(
                tables["diagram_cards"].insert().values(diagram_id=identifier, card_id=card)
            )
    return snapshot(conn, (*CATALOGUES, "diagrams", "diagram_cards", "relation_types"))


def snapshot(conn, names=TRACKED):
    tables = reflect(conn, *names)
    return {
        name: [
            dict(row)
            for row in conn.execute(
                sa.select(tables[name]).order_by(*tables[name].primary_key.columns)
            ).mappings()
        ]
        for name in names
    }


def verify_originals(before, after):
    assert before["diagram_cards"] == after["diagram_cards"]
    for table in (*CATALOGUES, "diagrams"):
        by_id = {row["id"]: row for row in after[table]}
        for original in before[table]:
            current = by_id[original["id"]]
            assert current["archimate_version"] == (
                "3.2" if original.get("kind", "archimate") == "archimate" else None
            )
            assert {k: current[k] for k in original} == original
            if table == "diagrams":
                links = {
                    row["card_id"]
                    for row in before["diagram_cards"]
                    if row["diagram_id"] == original["id"]
                }
                assert content_digest(SimpleNamespace(**original), links) == content_digest(
                    SimpleNamespace(**current), links
                )
    relations = {
        (r["relation_type_id"], r["archimate_version"]): r
        for r in after["archimate_relation_mappings"]
    }
    for original in before["relation_types"]:
        native = relations[original["id"], "3.2"]
        assert (native["relationship"], native["inverse"], native["access_mode"]) == (
            original["archimate_type"],
            original["archimate_reversed"],
            original["archimate_access"],
        )
        if original["key"] == "localSuccessor":
            other = relations[original["id"], "4.0"]
            assert (other["relationship"], other["inverse"]) == ("triggering", True)


def assert_diagram_constraints(conn):
    diagram = sa.Table("diagrams", sa.MetaData(), autoload_with=conn)
    model = Diagram.__table__.c.archimate_version
    assert diagram.c.archimate_version.nullable == model.nullable
    assert diagram.c.archimate_version.server_default is model.server_default is None
    assert diagram.c.archimate_version.type.length == model.type.length
    for kind, version in [("archimate", None), ("archimate", "4.0"), ("drawio", "3.2")]:
        with pytest.raises(IntegrityError) as failure, conn.begin_nested():
            conn.execute(
                diagram.insert().values(
                    id=uuid.uuid4(),
                    name="Invalid",
                    kind=kind,
                    archimate_version=version,
                    is_published=False,
                    access_mode="public",
                )
            )
        assert failure.value.orig.__cause__.constraint_name == "ck_diagrams_archimate_version"


async def test_only_native_rows_get_32(test_engine):
    revision = migration()
    assert (revision.revision, revision.down_revision) == ("225", "224")

    def cycle(conn):
        before = populate(conn, "224")
        with Operations.context(MigrationContext.configure(conn)):
            revision.upgrade()
            assert_diagram_constraints(conn)
            rows = snapshot(conn, ("diagrams", "diagram_cards"))
            assert rows["diagram_cards"] == before["diagram_cards"]
            for row, original in zip(rows["diagrams"], before["diagrams"], strict=True):
                assert row.pop("archimate_version") == (
                    "3.2" if row["kind"] == "archimate" else None
                )
                assert row == original
            revision.downgrade()
            assert "archimate_version" not in {
                c["name"] for c in sa.inspect(conn).get_columns("diagrams")
            }
            assert snapshot(conn, ("diagrams",))["diagrams"] == before["diagrams"]
            revision.upgrade()
            assert_diagram_constraints(conn)

    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            await conn.run_sync(cycle)


def startup(engine, monkeypatch):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr("app.database.async_session", factory)
    monkeypatch.setattr(
        "app.services.extensions.startup.initialize_extensions", AsyncMock(return_value=[])
    )
    for key in ("RESET_DB", "SEED_DEMO", "SEED_BPM", "SEED_PPM", "SEED_SECURITY"):
        monkeypatch.setattr(main.settings, key, False)
    return factory


def verify_head(conn):
    assert MigrationContext.configure(conn).get_current_revision() == HEAD
    assert_diagram_constraints(conn)
    inspector = sa.inspect(conn)
    assert inspector.has_table("diagram_versions")
    history = Base.metadata.tables["diagram_versions"]
    assert conn.scalar(sa.select(sa.func.count()).select_from(history)) == 0
    for name in (*TRACKED, "diagram_versions"):
        model = Base.metadata.tables[name]
        assert {tuple(i["constrained_columns"]) for i in inspector.get_foreign_keys(name)} == {
            tuple(c.column_keys) for c in model.foreign_key_constraints
        }
        assert {tuple(i["column_names"]) for i in inspector.get_unique_constraints(name)} == {
            tuple(c.columns.keys()) for c in model.constraints if isinstance(c, sa.UniqueConstraint)
        }
    indexes = inspector.get_indexes("enterprise_object_card_mappings")
    for name in (
        "uq_enterprise_object_ldv_default",
        "uq_enterprise_object_card_mappings_eo_type_subtype",
    ):
        index = next(i for i in indexes if i["name"] == name)
        assert index["column_names"][0] == "archimate_version"
        assert index["dialect_options"]["postgresql_nulls_not_distinct"]
    assert all(
        not next(c for c in inspector.get_columns(t) if c["name"] == "archimate_version")[
            "nullable"
        ]
        for t in (*CATALOGUES, "archimate_relation_mappings")
    )
    return snapshot(conn)


async def test_normal_initialization_and_restart_preserve_migrated_content(
    test_engine, monkeypatch
):
    from app.models.relation_type import RelationType
    from app.services.archimate import drawio4

    profiles = []
    for revision in (None, "224", "225"):
        async with isolated_schema(test_engine) as engine:
            factory = startup(engine, monkeypatch)
            async with engine.begin() as conn:
                assert not await conn.run_sync(lambda c: sa.inspect(c).get_table_names())
                before = await conn.run_sync(populate, revision) if revision else None
            await main._migrate_and_seed(None)
            async with engine.begin() as conn:
                first = await conn.run_sync(verify_head)
            if before:
                verify_originals(before, first)
            async with factory() as db:
                if revision:
                    assert (await db.get(AppSettings, "default")).general_settings[
                        "archimateEnabled"
                    ] is False
                    rt = await db.scalar(sa.select(RelationType).filter_by(key="localAccess"))
                    assert (rt.archimate_type, rt.archimate_reversed, rt.archimate_access) == (
                        "Access",
                        True,
                        "crud",
                    )
                rels = {
                    r.id: r.key
                    for r in await db.scalars(sa.select(RelationType).where(RelationType.built_in))
                }
            objects = {
                r["key"] for r in first["enterprise_objects"] if r["archimate_version"] == "4.0"
            }
            assert objects == drawio4.ARCHIMATE_ELEMENTS
            assert all(r["archimate_version"] == "3.2" for r in first["archimate_viewpoints"])
            defaults = {
                (r["card_type_key"], r["card_subtype_key"]): r["enterprise_object_key"]
                for r in first["enterprise_object_card_mappings"]
                if r["archimate_version"] == "4.0"
            }
            assert {
                k: v for (k, sub), v in defaults.items() if sub is None
            } == drawio4.TYPE_ELEMENTS
            mappings = {
                (rels[r["relation_type_id"]], r["archimate_version"]): (
                    r["relationship"],
                    r["inverse"],
                    r["access_mode"],
                )
                for r in first["archimate_relation_mappings"]
                if r["relation_type_id"] in rels
            }
            assert mappings["relAppToDataObj", "3.2"] == ("Access", False, "crud")
            assert mappings["relAppToDataObj", "4.0"] == ("access", False, "Access")
            native_scopes = {
                (r["card_type_key"], r["card_subtype_key"], r["enterprise_object_key"])
                for r in first["enterprise_object_card_mappings"]
                if r["archimate_version"] == "3.2"
            }
            assert ("Application", None, "ApplicationComponent") in native_scopes
            assert ("DataObject", None, "BusinessObject") in native_scopes
            assert defaults["ITComponent", "hardware"] == "device"
            assert defaults["BusinessContext", "valueStream"] == "value-stream"
            profiles.append((defaults, mappings))
            await engine.dispose()
            await main._migrate_and_seed(None)
            async with engine.begin() as conn:
                assert await conn.run_sync(verify_head) == first
    assert profiles[0] == profiles[1] == profiles[2]


async def test_legacy_nested_profile_upgrade_projects_export_and_detail(
    client, app, test_engine, monkeypatch
):
    async with isolated_schema(test_engine) as engine:
        factory = startup(engine, monkeypatch)
        async with engine.begin() as conn:
            before = await conn.run_sync(populate, "224")
            identifier = next(
                r["id"]
                for r in before["diagrams"]
                if r["kind"] == "archimate" and r["viewpoint_key"] is None
            )
        await main._migrate_and_seed(None)
        async with factory() as db:

            async def override():
                yield db

            monkeypatch.setitem(app.dependency_overrides, get_db, override)
            await verify_projection(client, db, identifier)


async def verify_projection(client, db, identifier):
    import json

    from app.services.workspace_io import apply_bundle, build_bundle, diff_bundle, parse_bundle
    from app.services.workspace_io.bundle import WorkspaceBundle

    actor = await create_user(db)
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {**settings.general_settings, "archimateEnabled": True}
    row = await db.get(Diagram, identifier)
    xml = native_bundle(identifier).assets["native.xml"].decode()
    legacy_data = {"xml": xml, "archimate_version": {"legacy": "arbitrary"}, "custom": "keep"}
    await db.commit()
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


@pytest.mark.parametrize(
    "general",
    [sa.JSON.NULL, sa.null(), {"currency": "EUR", "archimateEnabled": False}],
    ids=["json-null", "sql-null", "object"],
)
async def test_marker_preserves_settings_on_upgrade_and_restart(test_engine, monkeypatch, general):
    async with isolated_schema(test_engine) as engine:
        factory = startup(engine, monkeypatch)
        async with engine.begin() as conn:
            tables = await conn.run_sync(initialize, "225")
            await conn.execute(
                tables["app_settings"].insert().values(id="default", general_settings=general)
            )
        expected = general if isinstance(general, dict) else {}
        for _ in range(2):
            await main._migrate_and_seed(None)
            async with factory() as db:
                settings = (await db.get(AppSettings, "default")).general_settings
                assert settings["archimate4DefaultsApplied"] is True
                assert all(settings[key] == value for key, value in expected.items())
            await engine.dispose()


@pytest.mark.parametrize("invalid", [["legacy"], "invalid", False])
async def test_migration_rejects_non_object_settings_without_rewriting(
    test_engine, monkeypatch, invalid
):
    async with isolated_schema(test_engine) as engine:
        startup(engine, monkeypatch)
        async with engine.begin() as conn:
            tables = await conn.run_sync(initialize, "225")
            settings = tables["app_settings"]
            await conn.execute(settings.insert().values(id="default", general_settings=invalid))
        with pytest.raises(RuntimeError, match="general_settings"):
            await main._migrate_and_seed(None)
        async with engine.connect() as conn:
            assert await conn.scalar(sa.select(settings.c.general_settings)) == invalid
            assert await conn.scalar(sa.select(tables["alembic_version"].c.version_num)) == "225"
            assert not await conn.run_sync(
                lambda c: sa.inspect(c).has_table("archimate_relation_mappings")
            )


async def test_226_upgrade_and_restart_preserve_automations(test_engine, monkeypatch):
    from alembic import command

    names = ("automations_rules", "automations_runs", "automations_holds")

    def prepare(conn):
        originals = populate(conn, "225")
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "226")
        assert MigrationContext.configure(conn).get_current_revision() == "226"
        assert not sa.inspect(conn).has_table("archimate_relation_mappings")
        tables = reflect(conn, *names)
        rule_id, run_id, subject_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        conn.execute(
            tables["automations_rules"]
            .insert()
            .values(
                id=rule_id,
                name="Existing rule",
                description="",
                subject_type="Application",
                definition={"version": 1},
            )
        )
        conn.execute(
            tables["automations_runs"]
            .insert()
            .values(
                id=run_id,
                rule_id=rule_id,
                execution_id=uuid.uuid4(),
                subject_id=subject_id,
                subject_type="Application",
                trigger_kind="manual",
                state="success",
            )
        )
        conn.execute(
            tables["automations_holds"]
            .insert()
            .values(
                rule_id=rule_id,
                subject_id=subject_id,
                fingerprint="existing",
                episode="open",
                run_id=run_id,
            )
        )
        return originals, snapshot(conn, names)

    async with isolated_schema(test_engine) as engine:
        startup(engine, monkeypatch)
        async with engine.begin() as conn:
            originals, automations = await conn.run_sync(prepare)
        for _ in range(2):
            await engine.dispose()
            await main._migrate_and_seed(None)
            async with engine.begin() as conn:
                verify_originals(originals, await conn.run_sync(verify_head))
                holds = [r | {"survey_pending": False} for r in automations["automations_holds"]]
                assert await conn.run_sync(snapshot, names) == automations | {
                    "automations_holds": holds
                }


async def test_227_policy_upgrade_preserves_both_profiles_and_rescores_once(
    test_engine, monkeypatch
):
    from alembic import command
    from app.models.card import Card
    from app.models.card_type import CardType

    def prepare_227(conn):
        populate(conn, "225")
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "227")
        assert MigrationContext.configure(conn).get_current_revision() == "227"
        assert "approval_requires_fields" not in {
            column["name"] for column in sa.inspect(conn).get_columns("card_types")
        }
        conn.execute(sa.update(Card).values(data_quality=88.8, approval_status="APPROVED"))
        general = conn.scalar(sa.select(AppSettings.general_settings))
        conn.execute(
            sa.update(AppSettings).values(
                general_settings={**general, "dataQualityCanonicalRescoreDoneV8": True}
            )
        )
        return snapshot(conn)

    async with isolated_schema(test_engine) as engine:
        factory = startup(engine, monkeypatch)
        async with engine.begin() as conn:
            before = await conn.run_sync(prepare_227)
        await main._migrate_and_seed(None)
        async with engine.begin() as conn:
            first = await conn.run_sync(verify_head)
            assert all(row in first[name] for name, rows in before.items() for row in rows)
        async with factory() as db:
            types = list(await db.scalars(sa.select(CardType)))
            assert {"Local", "Application"} <= {t.key for t in types}
            assert all(
                t.approval_requires_fields is False and t.approval_min_data_quality is None
                for t in types
            )
            local = next(t for t in types if t.key == "Local")
            local.approval_requires_fields = True
            local.approval_min_data_quality = 70
            await db.commit()

        async def rescore():
            async with factory.begin() as db:
                return await main.run_dq_rescore_once(db)

        results = await asyncio.gather(rescore(), rescore())
        assert results.count(1) == 1 and results.count(None) == 1
        await engine.dispose()
        await main._migrate_and_seed(None)
        async with engine.begin() as conn:
            assert await conn.run_sync(verify_head) == first
        async with factory() as db:
            local = await db.scalar(sa.select(CardType).filter_by(key="Local"))
            assert (local.approval_requires_fields, local.approval_min_data_quality) == (True, 70)
            assert await main.run_dq_rescore_once(db) is None
            settings = (await db.get(AppSettings, "default")).general_settings
            assert settings["dataQualityCanonicalRescoreDoneV8"] is True
            assert settings["dataQualityCanonicalRescoreDoneV9"] is True
            historical = await db.scalar(sa.select(Card).filter_by(name="Historical"))
            assert historical.approval_status == "APPROVED"


async def test_227_ppm_reference_upgrade_preserves_rows_and_restart(test_engine, monkeypatch):
    from alembic import command

    def prepare(conn):
        populate(conn, "225")
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "227")
        tables = reflect(conn, "ppm_tasks", "ppm_wbs", "cards")
        initiative_id = conn.scalar(sa.select(tables["cards"].c.id))
        for name in ("ppm_wbs", "ppm_tasks"):
            values = (
                {"is_milestone": False, "completion": 0}
                if name == "ppm_wbs"
                else {"status": "todo", "priority": "medium"}
            )
            conn.execute(
                tables[name]
                .insert()
                .values(
                    id=uuid.uuid4(),
                    initiative_id=initiative_id,
                    title="Historical item",
                    sort_order=0,
                    **values,
                )
            )
        return snapshot(conn, ("ppm_tasks", "ppm_wbs"))

    def verify(conn, before):
        assert MigrationContext.configure(conn).get_current_revision() == "233"
        assert HEAD == "233"
        for name in ("ppm_tasks", "ppm_wbs"):
            columns = {c["name"]: c for c in sa.inspect(conn).get_columns(name)}
            for field, length in (("external_url", 2048), ("external_ref", 200)):
                assert columns[field]["nullable"] is True
                assert columns[field]["type"].length == length
            table = reflect(conn, name)[name]
            rows = [dict(r) for r in conn.execute(sa.select(table)).mappings()]
            assert [{k: row[k] for k in before[name][0]} for row in rows] == before[name]
            assert all(row["external_url"] is None and row["external_ref"] is None for row in rows)

    async with isolated_schema(test_engine) as engine:
        startup(engine, monkeypatch)
        async with engine.begin() as conn:
            before = await conn.run_sync(prepare)

            def upgrade(c):
                config = Config("alembic.ini")
                config.attributes["connection"] = c
                command.upgrade(config, "head")

            await conn.run_sync(upgrade)
            await conn.run_sync(verify, before)

            def cycle(c):
                config = Config("alembic.ini")
                config.attributes["connection"] = c
                command.downgrade(config, "229")
                for name in ("ppm_tasks", "ppm_wbs"):
                    assert "external_url" not in {
                        x["name"] for x in sa.inspect(c).get_columns(name)
                    }
                command.upgrade(config, "head")

            await conn.run_sync(cycle)
            await conn.run_sync(verify, before)

        await engine.dispose()
        await main._migrate_and_seed(None)
        async with engine.begin() as conn:
            await conn.run_sync(verify, before)
        await engine.dispose()
        await main._migrate_and_seed(None)
        async with engine.begin() as conn:
            await conn.run_sync(verify, before)


async def test_230_approval_upgrade_and_restart(test_engine, monkeypatch):
    from alembic import command
    from app.core.permissions import MEMBER_PERMISSIONS, TECH_APP_OWNER_CARD_PERMISSIONS
    from app.models.role import Role
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition
    from app.models.user import User

    def prepare(conn):
        populate(conn, "225")
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        command.upgrade(config, "230")
        assert MigrationContext.configure(conn).get_current_revision() == "230"

    async with isolated_schema(test_engine) as engine:
        factory = startup(engine, monkeypatch)
        async with engine.begin() as conn:
            await conn.run_sync(prepare)
        async with factory() as db:
            viewer = Role(
                key="viewer",
                label="Readers",
                permissions={"inventory.view": True, "boRelationship.view": False},
            )
            member = Role(
                key="member",
                label="Member",
                description="Standard access to create, edit, and manage cards.",
                sort_order=2,
                color="#1976d2",
                is_default=True,
                permissions={**MEMBER_PERMISSIONS, "inventory.approval_status": True},
            )
            owner = StakeholderRoleDefinition(
                card_type_key="Application",
                key="technicalApplicationOwner",
                label="Technical Application Owner",
                is_required=True,
                permissions={**TECH_APP_OWNER_CARD_PERMISSIONS, "card.approval_status": False},
            )
            db.add_all([viewer, member, owner])
            user = await create_user(db, role="member")
            await db.commit()
        for _ in range(2):
            await engine.dispose()
            await main._migrate_and_seed(None)
            async with factory() as db:
                roles = {r.key: r for r in await db.scalars(sa.select(Role))}
                assert roles["viewer"].id == viewer.id and roles["viewer"].is_system
                assert roles["viewer"].permissions == viewer.permissions
                assert {r.key for r in roles.values() if r.is_default} == {"viewer"}
                assert roles["member"].permissions["inventory.approval_status"] is False
                assert (await db.get(User, user.id)).role == "member"
                tech = await db.get(StakeholderRoleDefinition, owner.id)
                assert tech.is_required and tech.permissions["card.approval_status"] is True
                async with engine.connect() as conn:
                    assert (
                        await conn.run_sync(
                            lambda c: MigrationContext.configure(c).get_current_revision()
                        )
                        == "233"
                    )


async def test_fresh_install_keeps_revoked_technical_approval_across_migration_cycle(
    test_engine, monkeypatch
):
    from alembic import command
    from app.models.stakeholder_role_definition import StakeholderRoleDefinition

    def cycle(conn):
        config = Config("alembic.ini")
        config.attributes["connection"] = conn
        assert MigrationContext.configure(conn).get_current_revision() == HEAD
        command.downgrade(config, "230")
        assert MigrationContext.configure(conn).get_current_revision() == "230"
        command.upgrade(config, "head")
        assert MigrationContext.configure(conn).get_current_revision() == HEAD

    async with isolated_schema(test_engine) as engine:
        factory = startup(engine, monkeypatch)
        await main._migrate_and_seed(None)
        async with factory() as db:
            tech = await db.scalar(
                sa.select(StakeholderRoleDefinition).filter_by(
                    card_type_key="Application", key="technicalApplicationOwner"
                )
            )
            assert tech.permissions["card.approval_status"] is True
            tech.permissions = {**tech.permissions, "card.approval_status": False}
            await db.commit()
        async with engine.begin() as conn:
            await conn.run_sync(cycle)
        async with factory() as db:
            assert (
                await db.get(StakeholderRoleDefinition, tech.id)
            ).permissions == tech.permissions
            assert (await db.get(AppSettings, "default")).general_settings[
                "approvalDefaultsApplied231"
            ] is True
