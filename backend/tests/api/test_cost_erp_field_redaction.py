"""The Initiative ``costErp`` field and ``card_comparison.erp`` obey cost access."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_cost_line,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

SECRET_ERP = 987654
COST_ERP_SCHEMA = [
    {
        "section": "Cost & Timeline",
        "fields": [{"key": "costErp", "label": "Cost ERP", "type": "cost", "weight": 0}],
    }
]


async def _stakeholder_roles(db):
    for key, costs in (("responsible", True), ("observer", False)):
        await create_stakeholder_role_def(
            db,
            card_type_key="Initiative",
            key=key,
            label=key,
            permissions={"card.view": True, "card.view_costs": costs},
        )


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_card_type(db, key="Initiative", label="Initiative", fields_schema=COST_ERP_SCHEMA)
    await _stakeholder_roles(db)
    admin = await create_user(db, email="a@erp.com", role="admin")
    plain = await create_user(db, email="p@erp.com", role="viewer")
    holder = await create_user(db, email="h@erp.com", role="viewer")
    card = await create_card(
        db,
        card_type="Initiative",
        name="Project",
        user_id=admin.id,
        attributes={"costErp": SECRET_ERP},
    )
    db.add(Stakeholder(card_id=card.id, user_id=holder.id, role="responsible"))
    await db.flush()
    return {"admin": admin, "plain": plain, "holder": holder, "card": card}


async def test_cost_erp_is_withheld_from_a_reader_without_cost_access(client, env):
    headers = auth_headers(env["plain"])
    card_id = env["card"].id
    single = await client.get(f"/api/v1/cards/{card_id}", headers=headers)
    bulk = await client.get(f"/api/v1/cards?ids={card_id}", headers=headers)
    assert single.status_code == bulk.status_code == 200
    assert "costErp" not in single.json()["attributes"]
    [item] = bulk.json()["items"]
    assert "costErp" not in item["attributes"]
    assert str(SECRET_ERP) not in single.text + bulk.text


async def test_cost_erp_is_returned_to_a_stakeholder_with_view_costs(client, env):
    headers = auth_headers(env["holder"])
    card_id = env["card"].id
    single = await client.get(f"/api/v1/cards/{card_id}", headers=headers)
    bulk = await client.get(f"/api/v1/cards?ids={card_id}", headers=headers)
    assert single.json()["attributes"]["costErp"] == SECRET_ERP
    assert bulk.json()["items"][0]["attributes"]["costErp"] == SECRET_ERP


@pytest.fixture
async def tree(db):
    PermissionService.invalidate_type_permission_cache()
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(
        db,
        key="reader",
        label="Reader",
        permissions={"ppm.view": True, "inventory.view": True},
    )
    initiative = await create_card_type(db, key="Initiative", label="Initiative")
    await _stakeholder_roles(db)
    admin = await create_user(db, email="a@cmp.com", role="admin")
    reader = await create_user(db, email="r@cmp.com", role="reader")
    parent = await create_card(db, card_type="Initiative", name="Parent", user_id=admin.id)
    no_costs = await create_card(
        db, card_type="Initiative", name="NoCosts", user_id=admin.id, parent_id=parent.id
    )
    hidden = await create_card(
        db, card_type="Initiative", name="Hidden", user_id=admin.id, parent_id=parent.id
    )
    await create_cost_line(db, initiative_id=no_costs.id, category="opex", erp=111111)
    await create_cost_line(db, initiative_id=hidden.id, category="capex", erp=222222)
    db.add(Stakeholder(card_id=parent.id, user_id=reader.id, role="responsible"))
    db.add(Stakeholder(card_id=no_costs.id, user_id=reader.id, role="observer"))
    initiative.role_permissions = {"reader": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    yield {"reader": reader, "parent": parent}
    PermissionService.invalidate_type_permission_cache()


async def test_derived_erp_leaves_out_children_the_reader_cannot_cost_or_see(client, tree):
    resp = await client.get(
        f"/api/v1/ppm/initiatives/{tree['parent'].id}/financials",
        headers=auth_headers(tree["reader"]),
    )
    assert resp.status_code == 200, resp.text
    erp = resp.json()["card_comparison"]["erp"]
    assert Decimal(erp["total"]) == 0
    assert erp["derived"] is False
    assert "111111" not in resp.text
    assert "222222" not in resp.text


async def test_derived_erp_counts_a_visible_child_the_reader_may_cost(client, db, tree):
    from sqlalchemy import select

    from app.models.stakeholder_role_definition import StakeholderRoleDefinition

    observer = (
        await db.execute(
            select(StakeholderRoleDefinition).where(StakeholderRoleDefinition.key == "observer")
        )
    ).scalar_one()
    observer.permissions = {"card.view": True, "card.view_costs": True}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    resp = await client.get(
        f"/api/v1/ppm/initiatives/{tree['parent'].id}/financials",
        headers=auth_headers(tree["reader"]),
    )
    erp = resp.json()["card_comparison"]["erp"]
    assert (Decimal(erp["opex"]), Decimal(erp["capex"])) == (111111, 0)
    assert "222222" not in resp.text
