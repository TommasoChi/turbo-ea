"""The cost history chart reads one cost-sankey answer per year instead of one cost-treemap
answer per year and item: the Sankey's per-item amounts must equal the treemap totals."""

from __future__ import annotations

import pytest

from app.models.card_cost import CardCost
from app.services import cost_item_types
from app.services.fiscal_year import current_fiscal_year
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)

CUR = current_fiscal_year(1)
OTHER = "__other__"
CATALOGUE = ["lic", "sup", "old"]  # `old` is archived
FIELDS = [
    {
        "section": "Cost",
        "fields": [
            {"key": "costTotalAnnual", "type": "cost", "weight": 0},
            {"key": "tier", "type": "single_select"},
        ],
    }
]
REL = "app_itc_one"
OFFSETS = [-1, None, 1]  # None: no fiscal_year parameter (the current year)
GROUPINGS = [None, "field:tier", f"rel:{REL}", "provider"]


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    admin = await create_user(db, email="a@trend-parity.com", role="admin")
    for key in ("Application", "ITComponent"):
        await create_card_type(db, key=key, fields_schema=FIELDS)
    await create_card_type(db, key="Provider")
    await cost_item_types.create_item(db, "lic", "Licences")
    await cost_item_types.create_item(db, "sup", "Support")
    await cost_item_types.create_item(db, "old", "Old")
    await cost_item_types.update_item(db, "old", archived=True)
    await create_relation_type(
        db,
        key=REL,
        source_type_key="Application",
        target_type_key="ITComponent",
        cardinality="1:1",
    )
    p1 = await create_card(db, card_type="Provider", name="Acme")
    p2 = await create_card(db, card_type="Provider", name="Globex")

    # two providers on different items of one card
    erp = await create_card(db, card_type="Application", name="ERP", attributes={"tier": "gold"})
    crm = await create_card(db, card_type="Application", name="CRM", attributes={"tier": "silver"})
    # no row for the current year: it falls back to the earlier one
    legacy = await create_card(db, card_type="Application", name="Legacy")
    # retired long ago: not counted in the current year, by either report
    retired = await create_card(
        db,
        card_type="Application",
        name="Retired",
        lifecycle={"endOfLife": "2010-01-01"},
        attributes={"tier": "gold"},
    )
    db1 = await create_card(db, card_type="ITComponent", name="DB", attributes={"tier": "gold"})
    await create_relation(db, type_key=REL, source_id=erp.id, target_id=db1.id)
    await create_relation(db, type_key=REL, source_id=retired.id, target_id=db1.id)

    await _costs(db, erp, CUR - 1, lic=(10, p1.id), sup=(5, p2.id))
    await _costs(db, erp, CUR, lic=(100, p1.id), sup=(50, p2.id))
    await _costs(db, erp, CUR + 1, lic=(120, p1.id), sup=(60, p2.id))
    await _costs(db, crm, CUR - 1, lic=(7, p1.id))
    await _costs(db, crm, CUR, lic=(30, p1.id), old=(4, None))
    await _costs(db, crm, CUR + 1, sup=(9, None))
    await _costs(db, legacy, CUR - 3, lic=(40, None))
    await _costs(db, retired, CUR, lic=(1000, None))
    await _costs(db, db1, CUR - 1, sup=(3, None))
    await _costs(db, db1, CUR, lic=(11, p2.id), sup=(22, None))
    await _costs(db, db1, CUR + 1, lic=(1, None))
    return admin


async def _costs(db, card, year, **items):
    db.add(
        CardCost(
            card_id=card.id,
            fiscal_year=year,
            items={
                k: {"amount": a, "renewal_date": None, **({"provider_id": str(p)} if p else {})}
                for k, (a, p) in items.items()
            },
        )
    )
    await db.flush()


async def _get(client, admin, report, **params):
    params = {"type": "Application,ITComponent", **params}
    resp = await client.get(f"/api/v1/reports/{report}", params=params, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _is_card(node):
    return node["type"] not in ("CostItem", "Group")


def _sankey_sum(sankey, item, group=None, by_provider=False):
    nodes, links = sankey["nodes"], sankey["links"]
    if by_provider:
        return sum(
            link["costs"].get(item, 0)
            for link in links
            if group in (None, nodes[link["source"]]["id"].removeprefix("group:"))
            and nodes[link["source"]]["type"] == "Group"
        )
    if group is None:
        return sum(n.get("costs", {}).get(item, 0) for n in nodes if _is_card(n))
    members = {
        link["target"]
        for link in links
        if nodes[link["source"]]["type"] == "Group"
        and nodes[link["source"]]["id"] == f"group:{group}"
    }
    return sum(nodes[i].get("costs", {}).get(item, 0) for i in members)


@pytest.mark.parametrize("group_by", GROUPINGS, ids=["plain", "field", "relation", "provider"])
@pytest.mark.parametrize("offset", OFFSETS, ids=["past", "current", "forecast"])
async def test_sankey_item_amounts_equal_the_per_item_treemap(client, env, offset, group_by):
    extra = {} if offset is None else {"fiscal_year": CUR + offset}
    if group_by:
        extra["group_by"] = group_by
    by_provider = group_by == "provider"
    sankey = await _get(client, env, "cost-sankey", cost_field="costTotalAnnual", **extra)
    groups = {n["id"].removeprefix("group:") for n in sankey["nodes"] if n["type"] == "Group"}
    assert bool(groups) == bool(group_by)
    seen = 0.0
    for c in CATALOGUE:
        tree = await _get(client, env, "cost-treemap", cost_field=c, **extra)
        seen += tree["total"]
        assert _sankey_sum(sankey, c, by_provider=by_provider) == pytest.approx(tree["total"])
        for g in groups | {i["group"] for i in tree["items"] if "group" in i}:
            expected = sum(i["cost"] for i in tree["items"] if i.get("group") == g)
            assert _sankey_sum(sankey, c, group=g, by_provider=by_provider) == pytest.approx(
                expected
            ), (c, g)
    assert seen > 0  # the case is not vacuous
