"""cards_with_cost: the one selection rule behind the cost endpoints."""

from __future__ import annotations

import pytest
from sqlalchemy import event, select

from app.models.card import Card
from app.models.card_cost_history import CardCostHistory
from app.models.card_type import CardType
from app.models.user import User
from app.services.card_read_scope import CardReadScope
from app.services.cost_report import cards_with_cost, cards_with_cost_for_types, parse_type_keys
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.conftest import create_card, create_card_type, create_role, create_user

FY = current_fiscal_year(1)
FIELD = "costTotalAnnual"


def _d(year: int, month: int = 6, day: int = 15) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}"


async def _admin(db) -> User:
    await create_role(db, key="admin", permissions={"*": True})
    await create_card_type(db, key="Workload")
    return await create_user(db, email="admin@test.com", role="admin")


async def _app(db, name, cost=None, lifecycle=None, status="ACTIVE"):
    attrs = {} if cost is None else {FIELD: cost}
    return await create_card(
        db,
        card_type="Workload",
        name=name,
        attributes=attrs,
        lifecycle=lifecycle or {},
        status=status,
    )


async def _hist(db, card, year, value, field=FIELD):
    db.add(CardCostHistory(card_id=card.id, fiscal_year=year, field_key=field, value=value))
    await db.flush()


async def _run(db, user, year, field=FIELD):
    scope = await CardReadScope.load(db, user)
    rows = await cards_with_cost(db, scope, "Workload", field, year, FY, 1)
    return {c.name: v for c, v in rows}


async def test_current_year_uses_live_attributes_of_cards_live_now(db):
    admin = await _admin(db)
    await _app(db, "Running", 200)
    await _app(db, "No cost")
    stale = await _app(db, "History only")
    await _hist(db, stale, FY, 999)  # history is ignored for the current year

    assert await _run(db, admin, FY) == {"Running": 200}


async def test_current_query_loads_only_cards_with_a_present_or_recorded_cost(db):
    admin = await _admin(db)
    for name, value in (("Present", 0), ("Text", "12.5"), ("None", None)):
        await _app(db, name, value)
    null = await _app(db, "Null")
    null.attributes = {FIELD: None}
    for name, year in (("Past", FY - 1), ("Future", FY + 1)):
        card = await _app(db, name)
        await _hist(db, card, year, 0)
    await db.flush()
    scope = await CardReadScope.load(db, admin)
    db.expunge_all()
    loaded = []

    def remember_card(session, instance):
        if isinstance(instance, Card):
            loaded.append(instance.name)

    event.listen(db.sync_session, "loaded_as_persistent", remember_card)
    try:
        rows = await cards_with_cost(db, scope, "Workload", FIELD, FY, FY, 1)
    finally:
        event.remove(db.sync_session, "loaded_as_persistent", remember_card)
    assert set(loaded) == {"Past", "Present", "Future", "Text"}
    assert [(card.name, value) for card, value in rows] == [("Text", 12.5)]


async def test_current_year_leaves_out_a_card_retired_before_it(db):
    admin = await _admin(db)
    await _app(db, "Retired", 1000, {"endOfLife": _d(FY - 1)})
    await _app(db, "Running", 5)

    assert await _run(db, admin, FY) == {"Running": 5}


async def test_past_year_includes_a_card_retired_since_if_it_has_a_cost_for_that_year(db):
    admin = await _admin(db)
    retired = await _app(db, "Retired", 0, {"endOfLife": _d(FY - 1)})
    await _hist(db, retired, FY - 2, 700)

    assert await _run(db, admin, FY - 2) == {"Retired": 700}


async def test_forecast_year_includes_a_card_that_becomes_active_next_year(db):
    admin = await _admin(db)
    upcoming = await _app(db, "Upcoming", 0, {"active": _d(FY + 1, 1, 1)})
    await _hist(db, upcoming, FY + 1, 300)

    assert await _run(db, admin, FY + 1) == {"Upcoming": 300}


async def test_a_year_without_a_row_or_with_value_zero_lists_nothing(db):
    admin = await _admin(db)
    await _app(db, "No row", 50)
    zero = await _app(db, "Zero", 50)
    await _hist(db, zero, FY - 1, 0)

    assert await _run(db, admin, FY - 1) == {}


async def test_archived_cards_never_appear(db):
    admin = await _admin(db)
    gone = await _app(db, "Gone", 10, status="ARCHIVED")
    await _hist(db, gone, FY - 1, 10)
    await _hist(db, gone, FY, 10)

    assert await _run(db, admin, FY - 1) == {}
    assert await _run(db, admin, FY) == {}


async def test_a_card_the_reader_may_not_see_is_left_out(db):
    await _admin(db)
    await create_role(db, key="viewer", permissions={"inventory.view": True}, is_system=False)
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    card = await _app(db, "Secret", 10)
    await _hist(db, card, FY - 1, 10)

    assert await _run(db, viewer, FY - 1) == {"Secret": 10}

    ct = (await db.execute(select(CardType).where(CardType.key == "Workload"))).scalar_one()
    ct.role_permissions = {"viewer": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()

    assert await _run(db, viewer, FY - 1) == {}
    assert await _run(db, viewer, FY) == {}


async def test_only_the_requested_field_counts(db):
    admin = await _admin(db)
    card = await _app(db, "Two fields", 10)
    await _hist(db, card, FY - 1, 40, field="costTotalAnnual")
    await _hist(db, card, FY - 1, 90, field="costLicense")

    assert await _run(db, admin, FY - 1, field="costLicense") == {"Two fields": 90}
    assert await _run(db, admin, FY - 1) == {"Two fields": 40}


async def _two_types(db):
    admin = await _admin(db)
    await create_card_type(db, key="Asset", label="IT Component")
    await _app(db, "App", 10)
    await create_card(db, card_type="Asset", name="Comp", attributes={FIELD: 20}, lifecycle={})
    return admin


async def test_cards_with_cost_for_types_joins_two_types(db):
    admin = await _two_types(db)
    scope = await CardReadScope.load(db, admin)

    rows = await cards_with_cost_for_types(db, scope, ["Workload", "Asset"], FIELD, FY, FY, 1)

    assert [(c.name, v) for c, v in rows] == [("App", 10), ("Comp", 20)]


async def test_hidden_type_is_omitted(db):
    await _two_types(db)
    await create_role(db, key="viewer", permissions={"inventory.view": True}, is_system=False)
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    ct = (await db.execute(select(CardType).where(CardType.key == "Asset"))).scalar_one()
    ct.role_permissions = {"viewer": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    scope = await CardReadScope.load(db, viewer)

    rows = await cards_with_cost_for_types(db, scope, ["Workload", "Asset"], FIELD, FY, FY, 1)

    assert [c.name for c, _ in rows] == ["App"]


@pytest.mark.parametrize("raw", ["Workload,", "", "Workload,,Asset", " , "])
def test_parse_type_keys_rejects_empty_entry(raw):
    with pytest.raises(ValueError):
        parse_type_keys(raw)


def test_parse_type_keys_rejects_duplicate():
    with pytest.raises(ValueError):
        parse_type_keys("Workload,Workload")


def test_parse_type_keys_splits_and_strips():
    assert parse_type_keys("Workload, Asset") == ["Workload", "Asset"]


def test_parse_type_keys_accepts_the_cap():
    assert parse_type_keys("a,b,c,d,e") == ["a", "b", "c", "d", "e"]


def test_parse_type_keys_refuses_more_than_the_cap():
    with pytest.raises(ValueError, match="at most 5"):
        parse_type_keys("a,b,c,d,e,f")


# --- provider splits -------------------------------------------------------------------


async def _provider_env(db):
    from app.services import cost_item_types

    await create_card_type(db, key="Application")
    await create_card_type(db, key="Initiative")
    await create_card_type(db, key="Provider")
    await cost_item_types.create_item(db, "lic", "Licences")
    await cost_item_types.create_item(db, "sup", "Support")
    return await create_card(db, card_type="Application", name="ERP")


async def _costs(db, card, **items):
    from app.models.card_cost import CardCost

    db.add(CardCost(card_id=card.id, fiscal_year=FY, items=items))
    await db.flush()


def _line(amount, provider=None):
    return {
        "amount": amount,
        "renewal_date": None,
        **({"provider_id": str(provider)} if provider else {}),
    }


async def _splits(db, card, cost_field="costTotalAnnual", scope=None):
    from app.services.cost_report import provider_splits

    return await provider_splits(
        db, scope or CardReadScope.everything(), [card.id], cost_field, FY, 1
    )


async def test_provider_splits_group_items_by_provider_and_keep_the_total(db):
    from app.services.cost_grouping import OTHER_GROUP

    app = await _provider_env(db)
    p1 = await create_card(db, card_type="Provider", name="P1")
    p2 = await create_card(db, card_type="Provider", name="P2")
    await _costs(
        db, app, lic=_line(10, p1.id), sup=_line(5, p2.id), extra=_line(3), zero=_line(0, p1.id)
    )
    splits, names = await _splits(db, app)
    assert splits[app.id] == {
        str(p1.id): {"lic": 10.0},
        str(p2.id): {"sup": 5.0},
        OTHER_GROUP: {"extra": 3.0},
    }
    assert names == {str(p1.id): "P1", str(p2.id): "P2"}
    assert sum(a for g in splits[app.id].values() for a in g.values()) == 18


async def test_provider_splits_same_name_two_providers_stay_apart(db):
    app = await _provider_env(db)
    a = await create_card(db, card_type="Provider", name="Same")
    b = await create_card(db, card_type="Provider", name="Same", status="ARCHIVED")
    await _costs(db, app, lic=_line(1, a.id), sup=_line(2, b.id))
    splits, names = await _splits(db, app)
    assert set(splits[app.id]) == {str(a.id), str(b.id)}
    assert names[str(b.id)] == "Same"


async def test_provider_splits_unreadable_or_deleted_provider_is_other(db):
    import uuid

    from app.services.cost_grouping import OTHER_GROUP

    app = await _provider_env(db)
    hidden = await create_card(db, card_type="Provider", name="Hidden")
    notprov = await create_card(db, card_type="Initiative", name="NotAProvider")
    scope = CardReadScope(
        role_key="x",
        wildcard=False,
        base_view=True,
        denied_types=frozenset({"Provider"}),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(),
    )
    await _costs(
        db,
        app,
        lic=_line(1, hidden.id),
        sup=_line(2, uuid.uuid4()),
        a=_line(4, notprov.id),
    )
    splits, names = await _splits(db, app, scope=scope)
    assert splits[app.id] == {OTHER_GROUP: {"lic": 1.0, "sup": 2.0, "a": 4.0}}
    assert names == {}


async def test_provider_splits_single_item_cost_field_counts_only_that_item(db):
    app = await _provider_env(db)
    p = await create_card(db, card_type="Provider", name="P")
    await _costs(db, app, lic=_line(10, p.id), sup=_line(5, p.id))
    splits, _ = await _splits(db, app, cost_field="sup")
    assert splits[app.id] == {str(p.id): {"sup": 5.0}}


async def test_require_item_grouping_refuses_other_types_and_plain_fields(db):
    from app.services.cost_report import require_item_grouping

    await _provider_env(db)
    await require_item_grouping(db, ["Application"], "costTotalAnnual")
    await require_item_grouping(db, ["Application"], "lic")
    for types, field in ((["Initiative"], "costTotalAnnual"), (["Application"], "plainField")):
        with pytest.raises(ValueError, match=f"cannot group {types[0]!r} / {field!r}"):
            await require_item_grouping(db, types, field)


async def _provider_sankey(db):
    from app.services.cost_grouping import GroupBy
    from app.services.cost_report import build_cost_sankey

    await create_role(db, key="admin", permissions={"*": True})
    user = await create_user(db, email="sankey@test.com", role="admin")
    scope = await CardReadScope.load(db, user)
    return await build_cost_sankey(
        db, scope, ["Application"], FIELD, GroupBy("provider", ""), FY, FY, 1, user
    )


def _card_inflow(sankey, card_name):
    idx = next(i for i, n in enumerate(sankey["nodes"]) if n["name"] == card_name)
    return sum(link["value"] for link in sankey["links"] if link["target"] == idx)


async def test_provider_sankey_sums_items_outside_the_catalogue_into_other(db):
    app = await _provider_env(db)
    p = await create_card(db, card_type="Provider", name="P")
    await _costs(db, app, lic=_line(10, p.id), x1=_line(3, p.id), x2=_line(4, p.id))
    sankey = await _provider_sankey(db)
    node = next(n for n in sankey["nodes"] if n["name"] == "ERP")
    assert node["costs"] == {"lic": 10.0, "__other__": 7.0}
    assert _card_inflow(sankey, "ERP") == node["cost"] == 17.0


async def test_provider_sankey_with_an_empty_catalogue_keeps_the_total(db):
    await create_card_type(db, key="Application")
    await create_card_type(db, key="Provider")
    app = await create_card(db, card_type="Application", name="ERP")
    p = await create_card(db, card_type="Provider", name="P")
    await _costs(db, app, lic=_line(10, p.id), sup=_line(5, p.id))
    sankey = await _provider_sankey(db)
    assert _card_inflow(sankey, "ERP") == 15.0
    assert sankey["total"] == 15.0


async def _treemap_items(db, card, cost_field):
    from app.services.cost_report import provider_treemap_items

    items = [{"id": str(card.id), "name": card.name, "cost": 0}]
    return await provider_treemap_items(db, CardReadScope.everything(), items, cost_field, FY, 1)


async def test_provider_treemap_items_single_item_shares_carry_the_whole_group_in_costs(db):
    app = await _provider_env(db)
    p1 = await create_card(db, card_type="Provider", name="P1")
    p2 = await create_card(db, card_type="Provider", name="P2")
    await _costs(db, app, lic=_line(10, p1.id), sup=_line(5, p1.id), x=_line(3, p2.id))
    items, names = await _treemap_items(db, app, "lic")
    assert [(i["group"], i["cost"], i["costs"]) for i in items] == [
        (str(p1.id), 10.0, {"lic": 10.0, "sup": 5.0})
    ]
    assert names == {str(p1.id): "P1"}


async def test_provider_treemap_items_total_lists_every_share_biggest_first(db):
    from app.services.cost_grouping import OTHER_GROUP

    app = await _provider_env(db)
    p = await create_card(db, card_type="Provider", name="P")
    await _costs(db, app, lic=_line(2, p.id), sup=_line(5))
    items, names = await _treemap_items(db, app, "costTotalAnnual")
    assert [(i["group"], i["cost"]) for i in items] == [(OTHER_GROUP, 5.0), (str(p.id), 2.0)]
    assert names == {str(p.id): "P"}


async def test_provider_sankey_on_a_single_item(db):
    from app.services.cost_grouping import GroupBy
    from app.services.cost_report import build_cost_sankey

    user = await _admin(db)
    app = await _provider_env(db)
    await _costs(db, app, lic=_line(10), sup=_line(5))
    scope = await CardReadScope.load(db, user)
    sankey = await build_cost_sankey(
        db, scope, ["Application"], "lic", GroupBy("provider", ""), FY, FY, 1, user
    )
    assert sankey["total"] == 10


async def test_item_based_costs_leave_out_a_hidden_type(db):
    await create_role(db, key="viewer", permissions={"inventory.view": True}, is_system=False)
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    app = await _provider_env(db)
    await _costs(db, app, lic=_line(10))
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.role_permissions = {"viewer": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    scope = await CardReadScope.load(db, viewer)

    everything = CardReadScope.everything()
    assert await cards_with_cost(db, everything, "Application", FIELD, FY, FY, 1)
    assert await cards_with_cost(db, scope, "Application", FIELD, FY, FY, 1) == []


async def test_past_year_sankey_splits_each_total_into_its_recorded_components(db):
    from app.models.calculation import Calculation
    from app.services.cost_report import build_cost_sankey

    admin = await _admin(db)
    workload = (await db.execute(select(CardType).where(CardType.key == "Workload"))).scalar_one()
    workload.fields_schema = [
        {"section": "c", "fields": [{"key": k, "type": "cost"} for k in "ab"]}
    ]
    db.add(
        Calculation(
            name="total",
            target_type_key="Workload",
            target_field_key=FIELD,
            formula="data.a + data.b",
            is_active=True,
        )
    )
    # total, a, b per card: remainders of exactly 1 and of 2, an item worth 1, a zero item
    for name, total, a, b in (("Small", 3, 1, 0), ("Big", 10, 9, None)):
        card = await _app(db, name)
        await _hist(db, card, FY - 1, total)
        await _hist(db, card, FY - 1, a, field="a")
        if b is not None:
            await _hist(db, card, FY - 1, b, field="b")
    gone = await _app(db, "Gone", status="ARCHIVED")
    await _hist(db, gone, FY - 1, 7, field="a")
    scope = await CardReadScope.load(db, admin)

    sankey = await build_cost_sankey(db, scope, ["Workload"], FIELD, None, FY - 1, FY, 1, admin)

    cards = [(n["name"], n["costs"]) for n in sankey["nodes"] if n["type"] == "Workload"]
    assert cards == [
        ("Big", {"a": 9, "__other__": 1}),
        ("Small", {"a": 1, "__other__": 2}),
    ]
