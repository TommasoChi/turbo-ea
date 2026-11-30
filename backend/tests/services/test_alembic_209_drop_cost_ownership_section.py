"""Migration 209 removes Application's "Cost & Ownership" section and its two data fields."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select

from app.models.card import Card
from app.models.card_type import CardType
from app.models.survey import Survey, SurveyResponse
from tests.conftest import create_card, create_card_type, create_user

COST_TRANSLATIONS = {
    "en": "Cost",
    "de": "Kosten",
    "fr": "Coûts",
    "es": "Costes",
    "it": "Costi",
    "pt": "Custos",
    "zh": "成本",
    "ru": "Стоимость",
    "da": "Omkostninger",
    "ar": "التكلفة",
}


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
    old = _section("Cost & Ownership", "costTotalAnnual", "numberOfUsers", "productName")
    old["translations"] = {"en": "Cost & Ownership", "it": "Costi e proprietà"}
    app = await _application(db, [old])
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [("Cost", ["costTotalAnnual"])]
    assert app.fields_schema[0]["translations"] == COST_TRANSLATIONS


async def test_rename_keeps_the_custom_flag_under_the_new_index(db):
    app = await _application(
        db,
        [
            _section("A", "a"),
            _section("Cost & Ownership", "costTotalAnnual", "numberOfUsers"),
        ],
        {"custom:1": {"defaultExpanded": False}, "__order": ["custom:1", "custom:0"]},
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema)[-1] == ("Cost", ["costTotalAnnual"])
    assert app.section_config == {
        "custom:1": {"defaultExpanded": False},
        "__order": ["custom:1", "custom:0"],
    }


async def test_an_extra_field_of_cost_and_ownership_moves_into_the_existing_cost_once(db):
    app = await _application(
        db,
        [
            _section("Cost & Ownership", "numberOfUsers", "budgetCode", "ownerNote"),
            _section("Cost", "costTotalAnnual", "budgetCode"),
        ],
    )
    await _upgrade(db)
    await db.refresh(app)
    assert _shape(app.fields_schema) == [("Cost", ["costTotalAnnual", "budgetCode", "ownerNote"])]


async def test_malformed_and_out_of_range_custom_keys_are_dropped(db):
    app = await _application(
        db,
        [_section("A", "a"), _section("Cost & Ownership", "numberOfUsers")],
        {
            "custom:0": {"defaultExpanded": True},
            "custom:x": {"defaultExpanded": True},
            "custom:9": {"defaultExpanded": True},
            "other": 1,
            "__order": ["custom:x", "custom:9", "custom:0", "other"],
        },
    )
    await _upgrade(db)
    await db.refresh(app)
    assert app.section_config == {
        "custom:0": {"defaultExpanded": True},
        "other": 1,
        "__order": ["custom:0", "other"],
    }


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
    await create_card_type(db, key="ITComponent", fields_schema=[_section("Cost", "productName")])
    user = await create_user(db, email="noapp209@test.com", role="admin")
    itc = await create_card(
        db, card_type="ITComponent", name="Itc", user_id=user.id, attributes={"productName": "k"}
    )
    itc_id = itc.id
    before = (await db.execute(select(CardType.key, CardType.fields_schema))).all()
    await _upgrade(db)
    assert (await db.execute(select(CardType.key, CardType.fields_schema))).all() == before
    assert (await db.get(Card, itc_id)).attributes == {"productName": "k"}


async def test_surveys_and_responses_of_applications_lose_the_two_fields(db):
    await _application(db, [_section("Cost", "costTotalAnnual")])
    await create_card_type(db, key="ITComponent")
    user = await create_user(db, email="survey209@test.com", role="admin")
    card = await create_card(db, card_type="Application", name="A", user_id=user.id)
    itc = await create_card(db, card_type="ITComponent", name="I", user_id=user.id)
    fields = [{"key": k} for k in ("numberOfUsers", "hostingType", "productName", "other")]
    app_survey = Survey(name="a", target_type_key="Application", fields=fields)
    itc_survey = Survey(name="i", target_type_key="ITComponent", fields=fields)
    db.add_all([app_survey, itc_survey])
    await db.flush()
    answers = {"numberOfUsers": {"new_value": 1}, "other": {"new_value": 2}}
    app_resp = SurveyResponse(
        survey_id=app_survey.id, card_id=card.id, user_id=user.id, responses=answers
    )
    itc_resp = SurveyResponse(
        survey_id=itc_survey.id, card_id=itc.id, user_id=user.id, responses=answers
    )
    db.add_all([app_resp, itc_resp])
    await db.flush()
    await _upgrade(db)
    for obj in (app_survey, itc_survey, app_resp, itc_resp):
        await db.refresh(obj)
    assert [f["key"] for f in app_survey.fields] == ["hostingType", "other"]
    assert [f["key"] for f in itc_survey.fields] == [f["key"] for f in fields]
    assert app_resp.responses == {"other": {"new_value": 2}}
    assert itc_resp.responses == answers
