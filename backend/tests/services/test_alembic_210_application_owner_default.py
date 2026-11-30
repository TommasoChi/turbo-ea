"""Migration 210 gives existing installs the Application Owner field and its calculation."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.models.app_settings import AppSettings
from app.models.calculation import Calculation
from app.models.card_type import CardType
from app.services.default_calculations import APPLICATION_OWNER_FORMULA, APPLICATION_OWNER_MARKER
from app.services.seed_markers import demo_seed_completed
from tests.conftest import create_card_type


def _migration():
    path = Path(__file__).resolve().parents[2] / "alembic/versions/210_application_owner_default.py"
    spec = importlib.util.spec_from_file_location("application_owner_210", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _upgrade(db) -> None:
    migration = _migration()
    connection = await db.connection()

    def go(sync_connection):
        original = migration.op
        migration.op = Operations(MigrationContext.configure(sync_connection))
        try:
            migration.upgrade()
        finally:
            migration.op = original

    await connection.run_sync(go)
    db.expire_all()


def _section(name: str, *keys: str) -> dict:
    return {
        "section": name,
        "fields": [{"key": k, "label": k, "type": "text", "weight": 0} for k in keys],
    }


async def _calcs(db) -> list[Calculation]:
    return list(
        (
            await db.execute(
                select(Calculation).where(Calculation.target_field_key == "applicationOwner")
            )
        ).scalars()
    )


def test_revision_chain():
    migration = _migration()
    assert (migration.revision, migration.down_revision) == ("210", "209")


async def test_the_field_lands_in_application_information_once(db):
    app = await create_card_type(
        db,
        key="Application",
        fields_schema=[_section("Application Information", "hostingType"), _section("Cost")],
    )
    await _upgrade(db)
    await _upgrade(db)
    await db.refresh(app)
    info = app.fields_schema[0]["fields"]
    assert [f["key"] for f in info] == ["hostingType", "applicationOwner"]
    new = info[1]
    assert (new["label"], new["type"], new["weight"]) == ("Application Owner", "text", 0)
    assert app.fields_schema[1]["fields"] == []


async def test_an_existing_field_is_kept_as_it_is(db):
    section = _section("Application Information", "applicationOwner")
    section["fields"][0]["label"] = "Owner (mine)"
    app = await create_card_type(db, key="Application", fields_schema=[section])
    await _upgrade(db)
    await db.refresh(app)
    assert app.fields_schema == [section]
    assert await _calcs(db) == []


async def test_a_field_in_another_section_is_not_duplicated(db):
    app = await create_card_type(
        db,
        key="Application",
        fields_schema=[
            _section("Application Information", "a"),
            _section("Ownership", "applicationOwner"),
        ],
    )
    await _upgrade(db)
    await db.refresh(app)
    keys = [f["key"] for s in app.fields_schema for f in s["fields"]]
    assert keys.count("applicationOwner") == 1


async def test_a_missing_section_gets_the_field_in_a_new_one(db):
    app = await create_card_type(db, key="Application", fields_schema=[_section("Other", "x")])
    await _upgrade(db)
    await db.refresh(app)
    assert [s["section"] for s in app.fields_schema] == ["Other", "Application Information"]
    assert app.fields_schema[1]["fields"][0]["key"] == "applicationOwner"


async def test_the_calculation_is_created_inactive_and_the_marker_set(db):
    await create_card_type(db, key="Application", fields_schema=[])
    db.add(AppSettings(id="default", general_settings={"x": 1}))
    await db.flush()
    await _upgrade(db)
    await _upgrade(db)
    (calc,) = await _calcs(db)
    assert (calc.target_type_key, calc.is_active, calc.formula) == (
        "Application",
        False,
        APPLICATION_OWNER_FORMULA,
    )
    assert await demo_seed_completed(db, APPLICATION_OWNER_MARKER)
    row = await db.get(AppSettings, "default")
    assert row.general_settings["x"] == 1


async def test_an_existing_calculation_of_that_target_is_left_alone(db):
    await create_card_type(db, key="Application", fields_schema=[])
    db.add(
        Calculation(
            name="Mine",
            target_type_key="Application",
            target_field_key="applicationOwner",
            formula="1",
            is_active=False,
        )
    )
    await db.flush()
    await _upgrade(db)
    (calc,) = await _calcs(db)
    assert (calc.name, calc.formula) == ("Mine", "1")


async def test_no_application_type_is_a_no_op(db):
    other = await create_card_type(db, key="ITComponent", fields_schema=[_section("X", "y")])
    await _upgrade(db)
    await db.refresh(other)
    assert other.fields_schema == [_section("X", "y")]
    assert await _calcs(db) == []
    assert (await db.execute(select(CardType.key))).scalars().all() == ["ITComponent"]
