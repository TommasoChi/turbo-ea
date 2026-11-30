"""Migration 211 adds ppm_cost_lines.erp and the Initiative ``costErp`` field."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, select

from app.models.app_settings import AppSettings
from app.models.card_type import CardType
from app.services.seed import seed_metamodel


def _load():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/211_cost_line_erp.py"
    assert path.exists(), "migration 211 is missing"
    spec = importlib.util.spec_from_file_location("cost_line_erp_211", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def _fields(card_type):
    return [f for s in card_type.fields_schema for f in s.get("fields", [])]


async def test_upgrade_adds_the_column_and_downgrade_drops_it(db):
    migration = _load()
    assert (migration.revision, migration.down_revision) == ("211", "210")
    connection = await db.connection()

    def run(sync_connection, step):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            getattr(migration, step)()
        finally:
            migration.op = original

    def columns(sync_connection):
        return {c["name"]: c for c in inspect(sync_connection).get_columns("ppm_cost_lines")}

    await connection.run_sync(run, "downgrade")
    assert "erp" not in await connection.run_sync(columns)
    await connection.run_sync(run, "upgrade")
    erp = (await connection.run_sync(columns))["erp"]
    assert erp["nullable"] is False
    assert str(erp["default"]).startswith("'0'")


async def _without_cost_erp(db):
    await seed_metamodel(db)
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    initiative_type.fields_schema = [
        {**section, "fields": [f for f in section["fields"] if f["key"] != "costErp"]}
        for section in initiative_type.fields_schema
    ]
    await db.flush()
    return initiative_type


async def _set_cost_item_config(db, config):
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"pml.financial_fields.cost_item": config}
    await db.flush()


async def test_the_field_is_added_once_beside_cost_actual(db):
    migration = _load()
    await _without_cost_erp(db)
    connection = await db.connection()

    for _ in range(2):
        await connection.run_sync(migration._add_field)
        db.expire_all()
        initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
        added = [f for f in _fields(initiative_type) if f["key"] == "costErp"]
        assert len(added) == 1
        assert (added[0]["type"], added[0]["label"]) == ("cost", "Cost ERP")
        sibling = next(
            s
            for s in initiative_type.fields_schema
            if any(f["key"] == "costActual" for f in s["fields"])
        )
        assert added[0] in sibling["fields"]


async def test_the_migration_has_no_backfill():
    migration = _load()
    assert not hasattr(migration, "backfill_cost_erp")
    assert not hasattr(migration, "_backfill_totals")


async def test_no_initiative_type_does_nothing(db):
    migration = _load()
    connection = await db.connection()
    await connection.run_sync(migration._add_field)


async def test_an_existing_non_cost_field_fails_the_migration(db):
    migration = _load()
    initiative_type = await _without_cost_erp(db)
    schema = [dict(s) for s in initiative_type.fields_schema]
    schema[0] = {
        **schema[0],
        "fields": [*schema[0]["fields"], {"key": "costErp", "label": "x", "type": "text"}],
    }
    initiative_type.fields_schema = schema
    await db.flush()
    connection = await db.connection()
    with pytest.raises(RuntimeError, match="costErp"):
        await connection.run_sync(migration._add_field)


async def test_a_custom_erp_cost_item_field_fails_the_migration(db):
    migration = _load()
    await _without_cost_erp(db)
    await _set_cost_item_config(db, {"fields": [{"key": "erp", "label": "ERP"}]})
    await db.flush()
    connection = await db.connection()
    with pytest.raises(RuntimeError, match="rename"):
        await connection.run_sync(migration._add_field)


async def test_another_cost_item_field_does_not_block_the_migration(db):
    migration = _load()
    await _without_cost_erp(db)
    await _set_cost_item_config(db, {"fields": [{"key": "vendor", "label": "V"}]})
    await db.flush()
    connection = await db.connection()
    await connection.run_sync(migration._add_field)


async def test_the_seeded_field_is_built_in_like_the_migration_adds_it(db):
    await seed_metamodel(db)
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    seeded = next(f for f in _fields(initiative_type) if f["key"] == "costErp")
    assert seeded["built_in"] is True


async def _run_step(db, migration, step):
    connection = await db.connection()

    def run(sync_connection):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            getattr(migration, step)()
        finally:
            migration.op = original

    await connection.run_sync(run)
    db.expire_all()


async def test_downgrade_removes_the_field_and_the_stored_values(db):
    from tests.conftest import create_card, create_card_type, create_user

    migration = _load()
    await seed_metamodel(db)
    user = await create_user(db, email="m@211.com")
    initiative = await create_card(
        db,
        card_type="Initiative",
        name="P",
        user_id=user.id,
        attributes={"costErp": 5, "costActual": 3},
    )
    await create_card_type(db, key="Other", label="Other")
    other = await create_card(
        db, card_type="Other", name="O", user_id=user.id, attributes={"costErp": 9}
    )
    await _run_step(db, migration, "downgrade")
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    assert "costErp" not in {f["key"] for f in _fields(initiative_type)}
    assert "costActual" in {f["key"] for f in _fields(initiative_type)}
    await db.refresh(initiative)
    await db.refresh(other)
    assert initiative.attributes == {"costActual": 3}
    assert other.attributes == {"costErp": 9}


async def test_downgrade_keeps_a_costerp_field_that_is_not_a_cost_field(db):
    migration = _load()
    initiative_type = await _without_cost_erp(db)
    schema = [dict(s) for s in initiative_type.fields_schema]
    schema[0] = {
        **schema[0],
        "fields": [*schema[0]["fields"], {"key": "costErp", "label": "x", "type": "text"}],
    }
    initiative_type.fields_schema = schema
    await db.flush()
    await _run_step(db, migration, "downgrade")
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    assert any(f["key"] == "costErp" for f in _fields(initiative_type))


async def test_downgrade_then_upgrade_restores_the_field(db):
    migration = _load()
    await seed_metamodel(db)
    await _run_step(db, migration, "downgrade")
    await _run_step(db, migration, "upgrade")
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    assert [f["key"] for f in _fields(initiative_type)].count("costErp") == 1
