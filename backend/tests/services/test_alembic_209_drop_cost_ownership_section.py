"""Migration 209 removes Application's "Cost & Ownership" section and its two data fields."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.models.card import Card
from app.models.card_type import CardType
from tests.conftest import create_card, create_card_type


def _migration():
    path = (
        Path(__file__).resolve().parents[2] / "alembic/versions/209_drop_cost_ownership_section.py"
    )
    spec = importlib.util.spec_from_file_location("drop_cost_ownership_209", path)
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


def _field(key: str) -> dict:
    return {"key": key, "label": key, "type": "text", "weight": 0}


def _section(name: str, *keys: str) -> dict:
    return {"section": name, "fields": [_field(k) for k in keys]}


def _shape(schema: list) -> list:
    return [(s["section"], [f["key"] for f in s["fields"]]) for s in schema]


async def _application(db, schema: list, config: dict | None = None) -> CardType:
    app = await create_card_type(db, key="Application", fields_schema=schema)
    app.section_config = config or {}
    await db.flush()
    return app


def test_revision_chain():
    migration = _migration()
    assert (migration.revision, migration.down_revision) == ("209", "208")


async def test_renamed_section_keeps_cost_total_and_loses_the_two_fields(db):
    app = await _application(
        db,
        [
            _section("Application Information", "hostingType"),
            _section("Cost", "costTotalAnnual", "numberOfUsers", "productName"),
        ],
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [
        ("Application Information", ["hostingType"]),
        ("Cost", ["costTotalAnnual"]),
    ]


async def test_cost_and_ownership_section_is_dropped_when_it_empties(db):
    app = await _application(
        db,
        [
            _section("Application Information", "hostingType"),
            _section("Cost & Ownership", "numberOfUsers", "productName"),
            _section("Cost", "costTotalAnnual"),
        ],
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [
        ("Application Information", ["hostingType"]),
        ("Cost", ["costTotalAnnual"]),
    ]


async def test_cost_and_ownership_still_holding_cost_total_becomes_cost(db):
    app = await _application(
        db,
        [
            _section("Cost & Ownership", "costTotalAnnual", "numberOfUsers", "productName"),
        ],
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [("Cost", ["costTotalAnnual"])]


async def test_fields_in_other_sections_are_removed_and_other_fields_kept(db):
    app = await _application(
        db,
        [_section("Application Information", "numberOfUsers", "hostingType", "productName")],
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [("Application Information", ["hostingType"])]


async def test_section_config_follows_the_dropped_section(db):
    app = await _application(
        db,
        [
            _section("A", "a"),
            _section("Cost & Ownership", "numberOfUsers"),
            _section("Cost", "costTotalAnnual"),
        ],
        {
            "custom:0": {"defaultExpanded": True},
            "custom:1": {"defaultExpanded": False},
            "custom:2": {"defaultExpanded": None},
            "__order": ["custom:2", "custom:1", "custom:0"],
        },
    )
    await _upgrade(db)
    await db.refresh(app)
    assert app.section_config == {
        "custom:0": {"defaultExpanded": True},
        "custom:1": {"defaultExpanded": None},
        "__order": ["custom:1", "custom:0"],
    }


async def test_card_attributes_lose_only_the_two_keys_of_applications(db):
    await _application(db, [_section("Cost", "costTotalAnnual")])
    await create_card_type(db, key="ITComponent")
    app = await create_card(
        db,
        card_type="Application",
        name="App",
        attributes={"numberOfUsers": 3, "productName": "P", "costTotalAnnual": 9, "x": 1},
    )
    other = await create_card(
        db, card_type="ITComponent", name="Itc", attributes={"productName": "keep"}
    )
    ids = [app.id, other.id]
    await _upgrade(db)
    attrs = {
        c.name: c.attributes for c in (await db.scalars(select(Card).where(Card.id.in_(ids)))).all()
    }
    assert attrs == {"App": {"costTotalAnnual": 9, "x": 1}, "Itc": {"productName": "keep"}}


async def test_is_idempotent_and_leaves_a_clean_schema_alone(db):
    schema = [_section("A", "a"), _section("Cost", "costTotalAnnual")]
    app = await _application(db, schema, {"custom:1": {"defaultExpanded": False}})
    await _upgrade(db)
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [("A", ["a"]), ("Cost", ["costTotalAnnual"])]
    assert app.section_config == {"custom:1": {"defaultExpanded": False}}


async def test_no_application_type_is_a_no_op(db):
    await _upgrade(db)
