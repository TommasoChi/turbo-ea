"""An older bundle must not bring Application's retired fields back (migration 209)."""

from __future__ import annotations

from sqlalchemy import delete, select

from app.models.card import Card
from app.models.card_type import CardType
from app.services.workspace_io import apply_bundle, build_bundle, parse_bundle
from tests.conftest import create_card, create_card_type, create_user


def _field(key: str) -> dict:
    return {"key": key, "label": key, "type": "text", "weight": 0}


def _section(name: str, *keys: str) -> dict:
    return {"section": name, "fields": [_field(k) for k in keys]}


def _shape(schema: list) -> list:
    return [(s["section"], [f["key"] for f in s["fields"]]) for s in schema]


async def _roundtrip(db, email: str, schema: list):
    user = await create_user(db, email=email, role="admin")
    await create_card_type(db, key="Application", fields_schema=schema)
    await create_card_type(db, key="ITComponent", fields_schema=schema)
    await create_card(
        db,
        card_type="Application",
        name="Billing",
        user_id=user.id,
        attributes={"numberOfUsers": 3, "productName": "P", "keep": 1},
    )
    await create_card(
        db,
        card_type="ITComponent",
        name="Itc",
        user_id=user.id,
        attributes={"productName": "keep"},
    )
    bundle = parse_bundle(await build_bundle(db))
    await db.execute(delete(Card))
    for ct in (await db.execute(select(CardType))).scalars():
        ct.fields_schema = []
    await db.flush()
    result = await apply_bundle(db, bundle, user)
    assert result.total_failed == 0, result.as_dict()
    db.expire_all()
    return {ct.key: ct for ct in (await db.execute(select(CardType))).scalars()}


async def test_an_old_bundle_does_not_bring_the_two_application_fields_back(db):
    schema = [
        _section("Application Information", "hostingType", "numberOfUsers"),
        _section("Cost & Ownership", "numberOfUsers", "productName"),
        _section("Cost", "costTotalAnnual"),
    ]
    types = await _roundtrip(db, "retired-schema@test.com", schema)
    assert _shape(types["Application"].fields_schema) == [
        ("Application Information", ["hostingType"]),
        ("Cost", ["costTotalAnnual"]),
    ]
    assert ("Cost & Ownership", ["numberOfUsers", "productName"]) in _shape(
        types["ITComponent"].fields_schema
    )


async def test_an_old_bundle_application_cards_lose_the_two_attributes(db):
    await _roundtrip(db, "retired-attrs@test.com", [_section("Cost", "costTotalAnnual")])
    cards = {c.name: c.attributes for c in (await db.execute(select(Card))).scalars()}
    assert cards["Billing"] == {"keep": 1}
    assert cards["Itc"] == {"productName": "keep"}
