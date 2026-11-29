"""Migration 207 adds calculations.only_when_empty, false on existing rows."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, select, text

from app.models.calculation import Calculation


def _load():
    path = (
        Path(__file__).resolve().parents[2] / "alembic/versions/207_calculation_only_when_empty.py"
    )
    assert path.exists(), "migration 207 is missing"
    spec = importlib.util.spec_from_file_location("only_when_empty_207", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


async def test_upgrade_defaults_existing_rows_to_false_and_downgrade_drops(db):
    migration = _load()
    assert (migration.revision, migration.down_revision) == ("207", "206")
    db.add(Calculation(name="Old", target_type_key="T", target_field_key="f", formula="1"))
    await db.flush()
    connection = await db.connection()

    def run(sync_connection, step):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            getattr(migration, step)()
        finally:
            migration.op = original

    def columns(sync_connection):
        return {c["name"] for c in inspect(sync_connection).get_columns("calculations")}

    await connection.run_sync(run, "downgrade")
    assert "only_when_empty" not in await connection.run_sync(columns)
    await connection.run_sync(run, "upgrade")
    assert "only_when_empty" in await connection.run_sync(columns)
    db.expire_all()
    assert await db.scalar(select(Calculation.only_when_empty)) is False
    assert (await db.execute(text("select 1"))).scalar() == 1
