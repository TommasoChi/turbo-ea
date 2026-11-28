"""Existing settings cannot activate cones without the new Admin review."""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Boolean, MetaData, Table, event, inspect, select

from app.models.app_settings import AppSettings


def _migration():
    path = (
        Path(__file__).resolve().parents[2] / "alembic/versions/205_visibility_cones_activation.py"
    )
    spec = importlib.util.spec_from_file_location("mig205", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _run(db, migration, operation):
    connection = await db.connection()
    writes = []

    def run(sync_connection):
        def capture(connection, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("UPDATE APP_SETTINGS") and cursor.rowcount:
                writes.append(cursor.rowcount)

        previous = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        event.listen(sync_connection, "after_cursor_execute", capture)
        try:
            operation()
        finally:
            event.remove(sync_connection, "after_cursor_execute", capture)
            migration.op = previous

    await connection.run_sync(run)
    return writes


def test_follows_phase_two():
    migration = _migration()
    assert migration.revision == "205"
    assert migration.down_revision == "204"


@pytest.mark.parametrize("stored", [True, False, "true", 1, {}, None])
async def test_upgrade_removes_only_the_pre_activation_value(db, stored):
    migration = _migration()
    unrelated = {"currency": "EUR", "ext.example.setting": {"nested": [1, 2]}}
    settings = AppSettings(
        id="default",
        general_settings={**unrelated, "organizationVisibilityCones": stored},
        email_settings={"smtp_host": "preserve.example"},
    )
    other = AppSettings(
        id="other", general_settings={"organizationVisibilityCones": True, "keep": True}
    )
    db.add_all([settings, other])
    await db.flush()

    await _run(db, migration, migration.downgrade)
    await _run(db, migration, migration.upgrade)
    await db.refresh(settings)
    assert settings.general_settings == unrelated
    assert settings.email_settings == {"smtp_host": "preserve.example"}
    await db.refresh(other)
    assert other.general_settings == {"organizationVisibilityCones": True, "keep": True}
    assert await _run(db, migration, migration.downgrade) == []
    assert (
        await db.scalar(select(AppSettings.general_settings).where(AppSettings.id == "default"))
        == unrelated
    )
    await _run(db, migration, migration.upgrade)


@pytest.mark.parametrize(
    "stored", [None, {}, {"currency": "EUR"}, ["organizationVisibilityCones"], "bad settings", 3]
)
async def test_upgrade_leaves_a_row_without_the_key_unwritten(db, stored):
    migration = _migration()
    settings = AppSettings(id="default", general_settings=stored)
    db.add(settings)
    await db.flush()
    await db.refresh(settings)
    before = settings.general_settings

    await _run(db, migration, migration.downgrade)
    assert await _run(db, migration, migration.upgrade) == []
    await db.refresh(settings)
    assert settings.general_settings == before


async def test_upgrade_does_not_create_the_settings_row(db):
    migration = _migration()
    assert await db.scalar(select(AppSettings.id)) is None
    await _run(db, migration, migration.downgrade)
    assert await _run(db, migration, migration.upgrade) == []
    assert await db.scalar(select(AppSettings.id)) is None


async def test_upgrade_creates_separate_disabled_flag_and_downgrade_never_restores_json(db):
    migration = _migration()
    db.add(AppSettings(id="default", general_settings={"organizationVisibilityCones": True}))
    await db.flush()
    await _run(db, migration, migration.downgrade)
    await _run(db, migration, migration.upgrade)
    connection = await db.connection()

    def check_upgrade(sync_connection):
        columns = {
            column["name"]: column
            for column in inspect(sync_connection).get_columns("app_settings")
        }
        assert "organization_visibility_cones" in columns
        assert isinstance(columns["organization_visibility_cones"]["type"], Boolean)
        assert columns["organization_visibility_cones"]["nullable"] is False
        table = Table("app_settings", MetaData(), autoload_with=sync_connection)
        flag = table.c.organization_visibility_cones
        assert sync_connection.scalar(select(flag).where(table.c.id == "default")) is False
        assert (
            sync_connection.scalar(table.insert().values(id="new-after-upgrade").returning(flag))
            is False
        )
        sync_connection.execute(
            table.update().where(table.c.id == "default").values(organization_visibility_cones=True)
        )

    await connection.run_sync(check_upgrade)
    await _run(db, migration, migration.downgrade)
    assert (
        await db.scalar(select(AppSettings.general_settings).where(AppSettings.id == "default"))
        == {}
    )

    def check_downgrade(sync_connection):
        assert "organization_visibility_cones" not in {
            column["name"] for column in inspect(sync_connection).get_columns("app_settings")
        }

    await connection.run_sync(check_downgrade)
    await _run(db, migration, migration.upgrade)
