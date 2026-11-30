"""Migration 208 adds ppm_cost_lines.erp and the Initiative ``costErp`` field, backfilled."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, select

from app.models.card_type import CardType
from app.services.seed import seed_metamodel
from tests.conftest import create_card, create_cost_line


def _load():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/208_cost_line_erp.py"
    assert path.exists(), "migration 208 is missing"
    spec = importlib.util.spec_from_file_location("cost_line_erp_208", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def _fields(card_type):
    return [f for s in card_type.fields_schema for f in s.get("fields", [])]


async def test_upgrade_adds_the_column_and_downgrade_drops_it(db):
    migration = _load()
    assert (migration.revision, migration.down_revision) == ("208", "207")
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


async def test_backfill_adds_the_field_and_the_total_and_is_idempotent(db):
    migration = _load()
    await seed_metamodel(db)
    initiative_type = await db.scalar(select(CardType).where(CardType.key == "Initiative"))
    initiative_type.fields_schema = [
        {**section, "fields": [f for f in section["fields"] if f["key"] != "costErp"]}
        for section in initiative_type.fields_schema
    ]
    with_erp = await create_card(db, card_type="Initiative", name="With ERP")
    without = await create_card(db, card_type="Initiative", name="Without")
    await create_cost_line(db, initiative_id=with_erp.id, erp=5)
    await create_cost_line(db, initiative_id=with_erp.id, erp=7.5)
    await create_cost_line(db, initiative_id=without.id, actual=3)
    await db.flush()
    connection = await db.connection()

    for _ in range(2):
        await connection.run_sync(migration.backfill_cost_erp)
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
        await db.refresh(with_erp)
        await db.refresh(without)
        assert with_erp.attributes["costErp"] == 12.5
        assert "costErp" not in (without.attributes or {})


async def test_backfill_without_an_initiative_type_does_nothing(db):
    migration = _load()
    connection = await db.connection()
    await connection.run_sync(migration.backfill_cost_erp)
