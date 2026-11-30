"""The ERP value of a PPM cost line: written, read, rolled up and withheld."""

from __future__ import annotations

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from tests.conftest import (
    auth_headers,
    create_budget_line,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

BASE = "/api/v1/ppm"


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions={**VIEWER_PERMISSIONS})
    await create_card_type(db, key="Initiative", label="Initiative")
    admin = await create_user(db, email="admin@test.com", role="admin")
    viewer = await create_user(db, email="viewer@test.com", role="viewer")
    card = await create_card(db, card_type="Initiative", name="Project", user_id=admin.id)
    budget = await create_budget_line(db, initiative_id=card.id)
    return {"admin": admin, "viewer": viewer, "card": card, "budget": str(budget.id)}


async def _create(client, env, **extra):
    return await client.post(
        f"{BASE}/initiatives/{env['card'].id}/costs",
        json={"budget_line_id": env["budget"], "description": "L", "category": "opex", **extra},
        headers=auth_headers(env["admin"]),
    )


async def _attrs(client, env):
    resp = await client.get(f"/api/v1/cards/{env['card'].id}", headers=auth_headers(env["admin"]))
    return resp.json()["attributes"]


async def test_erp_defaults_to_zero_and_is_stored_when_given(client, env):
    assert (await _create(client, env)).json()["erp"] == 0
    resp = await _create(client, env, erp=12.5)
    assert resp.status_code == 200
    assert resp.json()["erp"] == 12.5
    listed = await client.get(
        f"{BASE}/initiatives/{env['card'].id}/costs", headers=auth_headers(env["admin"])
    )
    assert sorted(row["erp"] for row in listed.json()) == [0, 12.5]


async def test_erp_can_be_updated(client, env):
    cost_id = (await _create(client, env, erp=1)).json()["id"]
    resp = await client.patch(
        f"{BASE}/costs/{cost_id}", json={"erp": 7}, headers=auth_headers(env["admin"])
    )
    assert resp.status_code == 200
    assert resp.json()["erp"] == 7


@pytest.mark.parametrize("value", ["abc", "NaN", "Infinity"])
async def test_a_non_number_erp_is_rejected(client, env, value):
    assert (await _create(client, env, erp=value)).status_code == 422


async def test_a_null_erp_update_is_rejected(client, env):
    cost_id = (await _create(client, env, erp=1)).json()["id"]
    resp = await client.patch(
        f"{BASE}/costs/{cost_id}", json={"erp": None}, headers=auth_headers(env["admin"])
    )
    assert resp.status_code == 422


async def test_a_reader_without_cost_write_cannot_set_erp(client, env):
    resp = await client.post(
        f"{BASE}/initiatives/{env['card'].id}/costs",
        json={"budget_line_id": env["budget"], "description": "L", "category": "opex", "erp": 5},
        headers=auth_headers(env["viewer"]),
    )
    assert resp.status_code == 403


async def test_initiative_cost_erp_follows_the_cost_lines(client, env):
    first = (await _create(client, env, erp=5, actual=1)).json()["id"]
    second = (await _create(client, env, erp=7.5)).json()["id"]
    assert (await _attrs(client, env))["costErp"] == 12.5
    await client.patch(f"{BASE}/costs/{first}", json={"erp": 0}, headers=auth_headers(env["admin"]))
    assert (await _attrs(client, env))["costErp"] == 7.5
    await client.delete(f"{BASE}/costs/{second}", headers=auth_headers(env["admin"]))
    attrs = await _attrs(client, env)
    assert attrs["costErp"] is None
    assert attrs["costActual"] == 1


async def test_erp_is_absent_for_a_reader_without_cost_access(client, env):
    await _create(client, env, erp=5)
    resp = await client.get(
        f"{BASE}/initiatives/{env['card'].id}/costs", headers=auth_headers(env["viewer"])
    )
    assert resp.status_code in (200, 404)
    assert "erp" not in resp.text
