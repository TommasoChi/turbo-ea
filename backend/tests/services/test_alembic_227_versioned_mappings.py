"""PostgreSQL integrity, migration failure recovery and one-time notation defaults."""

import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from app.models.archimate_viewpoint import ArchimateViewpointObject
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.services import seed
from app.services.archimate.ldv_mapping import load_ldv_scopes
from tests.services.legacy_archimate_schema import initialize, isolated_schema, reflect


def migration():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/227_archimate_mapping.py"
    assert path.is_file()
    spec = importlib.util.spec_from_file_location("mapping_227", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.revision, module.down_revision) == ("227", "226")
    return module


async def test_versioned_scope(db):
    from app.services.archimate.drawio4 import load_element_mappings

    await seed.seed_metamodel(db)
    mapping = EnterpriseObjectCardMapping
    query = sa.select(mapping).filter_by(card_type_key="Application", card_subtype_key=None)
    rows = {r.archimate_version: r for r in await db.scalars(query)}
    assert rows["3.2"].enterprise_object_key == "ApplicationComponent"
    assert rows["4.0"].enterprise_object_key == "application-component"
    ids_before = {
        r.id for r in await db.scalars(sa.select(mapping).filter_by(archimate_version="3.2"))
    }
    rows["3.2"].is_ldv_default = False
    db.add(
        EnterpriseObject(
            archimate_version="4.0", key="ApplicationComponent", name="Foreign", is_hidden=True
        )
    )
    await db.flush()
    db.add(
        mapping(
            archimate_version="4.0",
            card_type_key="Application",
            enterprise_object_key="ApplicationComponent",
        )
    )
    await db.flush()
    all_ids_before = set(await db.scalars(sa.select(mapping.id)))
    for item in (
        EnterpriseObject(archimate_version="4.0", key="ApplicationComponent", name="Duplicate"),
        mapping(
            archimate_version="3.2",
            card_type_key="Application",
            enterprise_object_key="ApplicationComponent",
        ),
        mapping(
            archimate_version="4.0",
            card_type_key="Application",
            enterprise_object_key="goal",
            is_ldv_default=True,
        ),
        mapping(
            archimate_version="4.0",
            card_type_key="Application",
            enterprise_object_key="BusinessActor",
        ),
        ArchimateViewpointObject(
            archimate_version="3.2", viewpoint_key="organization", enterprise_object_key="goal"
        ),
        ArchimateViewpointObject(
            archimate_version="4.0", viewpoint_key="organization", enterprise_object_key="goal"
        ),
    ):
        with pytest.raises(IntegrityError), db.no_autoflush:
            async with db.begin_nested():
                db.add(item)
                await db.flush()
    await seed.seed_metamodel(db)
    after = {r.id for r in await db.scalars(sa.select(mapping).filter_by(archimate_version="3.2"))}
    assert ids_before == after
    scope = next(
        s
        for s in await load_ldv_scopes(db)
        if s.card_type_key == "Application" and s.card_subtype_key is None
    )
    assert scope.default_mapping_id is None
    assert (await load_element_mappings(db))[("Application", None)] == "application-component"
    assert set(await db.scalars(sa.select(mapping.id))) == all_ids_before


def test_pinned_defaults_match_fresh_install():
    revision = migration()
    from app.services.archimate import drawio4

    assert revision.ELEMENTS == drawio4.ARCHIMATE_ELEMENTS
    assert revision.TYPE_ELEMENTS == drawio4.TYPE_ELEMENTS
    assert revision.SUBTYPE_ELEMENTS == drawio4.SUBTYPE_ELEMENTS
    assert revision.RELATION_MAPPING == drawio4.RELATION_MAPPING
    assert all(element in revision.ELEMENTS for element in revision.TYPE_ELEMENTS.values())
    assert all(
        element in revision.ELEMENTS
        for defaults in revision.SUBTYPE_ELEMENTS.values()
        for element in defaults.values()
    )
    assert all(
        rel in drawio4.ARCHIMATE_RELATIONSHIPS for rel, _ in revision.RELATION_MAPPING.values()
    )


def test_incompatible_engine_fails_before_ddl():
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        migration().preflight((14, 9))


def populate_legacy(tables, conn):
    def card_type(key, subtypes, built_in):
        conn.execute(
            tables["card_types"]
            .insert()
            .values(
                id=uuid4(),
                key=key,
                label=key,
                icon="x",
                color="#112233",
                has_hierarchy=False,
                has_successors=False,
                allow_card_logo=False,
                subtypes=subtypes,
                fields_schema=[],
                built_in=built_in,
                is_hidden=False,
                sort_order=0,
            )
        )

    card_type(
        "ITComponent",
        [
            {"key": "software"},
            {"key": "hardware", "ext": "vendor"},
            {"key": "service", "archimate_element": None},
        ],
        True,
    )
    card_type("Objective", [], False)
    for key, built_in, src, dst in (
        ("customSuccessor", False, "Objective", "Objective"),
        ("notSelfSuccessor", False, "Objective", "ITComponent"),
        ("relAppToITC", False, "Objective", "ITComponent"),
        ("relAppToDataObj", True, "Application", "DataObject"),
    ):
        conn.execute(
            tables["relation_types"]
            .insert()
            .values(
                id=uuid4(),
                key=key,
                label=key,
                cardinality="n:m",
                attributes_schema=[],
                built_in=built_in,
                is_hidden=False,
                sort_order=0,
                source_type_key=src,
                target_type_key=dst,
            )
        )
    conn.execute(
        tables["app_settings"]
        .insert()
        .values(id="default", general_settings={"archimateEnabled": False})
    )


@pytest.mark.parametrize("old_marker", [False, True])
async def test_upgrade_custom_successor_and_repeated_backfill(test_engine, old_marker):
    revision = migration()

    def exercise(conn):
        tables = initialize(conn, "225")
        populate_legacy(tables, conn)
        if old_marker:
            # A pre-227 bundle could contain an unrelated field with this name.
            conn.execute(
                tables["app_settings"]
                .update()
                .values(general_settings={"archimate4DefaultsApplied": True})
            )
        with Operations.context(MigrationContext.configure(conn)):
            revision.upgrade()
        current = reflect(conn, "archimate_relation_mappings", "enterprise_object_card_mappings")
        rel = current["archimate_relation_mappings"]
        kind = current["relation_types"]
        mappings = current["enterprise_object_card_mappings"]

        def relations():
            return {
                r.key: (r.relationship, r.inverse, r.access_mode)
                for r in conn.execute(
                    sa.select(kind.c.key, rel.c.relationship, rel.c.inverse, rel.c.access_mode)
                    .join(rel)
                    .where(rel.c.archimate_version == "4.0")
                )
            }

        def choices():
            return {
                (r.card_type_key, r.card_subtype_key): r.enterprise_object_key
                for r in conn.execute(
                    sa.select(mappings).where(mappings.c.archimate_version == "4.0")
                )
            }

        assert relations() == {
            "customSuccessor": ("triggering", True, None),
            "relAppToDataObj": ("access", False, "Access"),
        }
        assert choices() == {
            ("ITComponent", None): "node",
            ("ITComponent", "software"): "system-software",
        }
        conn.execute(
            rel.update()
            .where(rel.c.archimate_version == "4.0", rel.c.relationship == "triggering")
            .values(relationship=None, inverse=False)
        )
        conn.execute(
            rel.update()
            .where(rel.c.archimate_version == "4.0", rel.c.relationship == "access")
            .values(access_mode="crud", inverse=True)
        )
        conn.execute(mappings.delete().where(mappings.c.card_subtype_key == "software"))
        conn.execute(
            mappings.update()
            .where(mappings.c.card_subtype_key.is_(None))
            .values(enterprise_object_key="goal")
        )
        before = choices(), relations()
        revision.backfill(conn)
        assert (choices(), relations()) == before

    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            await conn.run_sync(exercise)


async def test_transaction_rollback_restores_pre_upgrade_schema(test_engine):
    revision = migration()
    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            tables = await conn.run_sync(initialize, "225")
            await conn.run_sync(lambda c: populate_legacy(tables, c))
            before = (
                await conn.execute(
                    sa.select(tables["relation_types"]).order_by(tables["relation_types"].c.id)
                )
            ).all()

        def upgrade(conn):
            with Operations.context(MigrationContext.configure(conn)):
                revision.upgrade()

        async with engine.connect() as conn:
            await conn.run_sync(upgrade)
            assert await conn.run_sync(
                lambda c: sa.inspect(c).has_table("archimate_relation_mappings")
            )
            await conn.rollback()
        async with engine.connect() as conn:
            restored = await conn.run_sync(
                reflect, "relation_types", "enterprise_objects", "alembic_version"
            )
            assert not await conn.run_sync(
                lambda c: sa.inspect(c).has_table("archimate_relation_mappings")
            )
            assert "archimate_version" not in restored["enterprise_objects"].c
            assert await conn.scalar(sa.select(restored["alembic_version"].c.version_num)) == "225"
            assert (
                await conn.execute(
                    sa.select(restored["relation_types"]).order_by(restored["relation_types"].c.id)
                )
            ).all() == before


async def test_new_successor_initializes_drawio_only_once(db):
    from app.api.v1.metamodel import _ensure_successor_relation_type
    from app.models.archimate_relation_mapping import ArchimateRelationMapping
    from app.models.relation_type import RelationType
    from tests.conftest import create_card_type

    await create_card_type(db, key="Local")
    await _ensure_successor_relation_type(db, "Local")
    query = sa.select(ArchimateRelationMapping).filter_by(archimate_version="4.0")
    row = (await db.scalars(query)).one()
    assert (row.relationship, row.inverse) == ("triggering", True)
    row.relationship = None
    row.inverse = False
    rt = await db.get(RelationType, row.relation_type_id)
    rt.is_hidden = True
    await db.flush()
    await _ensure_successor_relation_type(db, "Local")
    assert not rt.is_hidden
    assert (await db.scalars(query)).one().relationship is None


@pytest.mark.parametrize("corruption", ["duplicate", "orphan", "drawio_viewpoint"])
async def test_invalid_legacy_scope_aborts_upgrade(test_engine, corruption):
    revision = migration()

    def prepare(conn):
        tables = initialize(conn, "225")
        populate_legacy(tables, conn)
        if corruption == "drawio_viewpoint":
            conn.execute(
                tables["archimate_viewpoints"]
                .insert()
                .values(
                    id=uuid4(),
                    key="orphan",
                    name="Foreign",
                    icon="x",
                    layer="technology",
                    is_standard=False,
                    is_hidden=False,
                    sort_order=1,
                )
            )
            conn.execute(
                tables["diagrams"]
                .insert()
                .values(
                    id=uuid4(),
                    name="Broken",
                    kind="drawio",
                    viewpoint_key="orphan",
                    is_published=False,
                    access_mode="public",
                )
            )
            return
        mappings = tables["enterprise_object_card_mappings"]
        with Operations.context(MigrationContext.configure(conn)):
            from alembic import op

            if corruption == "orphan":
                fk = next(
                    f
                    for f in mappings.foreign_key_constraints
                    if f.column_keys == ["enterprise_object_key"]
                )
                op.drop_constraint(fk.name, mappings.name, type_="foreignkey")
            else:
                # A legacy install with a conventional UNIQUE can have duplicate NULL scopes.
                name = "uq_enterprise_object_card_mappings_eo_type_subtype"
                op.drop_constraint(name, mappings.name, type_="unique")
                op.create_unique_constraint(
                    name,
                    mappings.name,
                    ["enterprise_object_key", "card_type_key", "card_subtype_key"],
                )
                conn.execute(
                    tables["enterprise_objects"]
                    .insert()
                    .values(
                        id=uuid4(),
                        key="Device",
                        name="Device",
                        icon="x",
                        color="#112233",
                        is_standard=True,
                        is_locked=False,
                        is_hidden=False,
                        sort_order=0,
                    )
                )
        for _ in range(2 if corruption == "duplicate" else 1):
            conn.execute(
                mappings.insert().values(
                    id=uuid4(), card_type_key="ITComponent", enterprise_object_key="Device"
                )
            )

    def run(conn):
        with Operations.context(MigrationContext.configure(conn)):
            revision.upgrade()

    async with isolated_schema(test_engine) as engine:
        async with engine.begin() as conn:
            await conn.run_sync(prepare)
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.run_sync(run)
        async with engine.connect() as conn:
            assert not await conn.run_sync(
                lambda c: sa.inspect(c).has_table("archimate_relation_mappings")
            )
