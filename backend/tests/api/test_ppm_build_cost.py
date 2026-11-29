"""Integration tests for the Build cost report's Initiative scope source."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.card_type import CardType
from app.models.stakeholder import Stakeholder
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

URL = "/api/v1/reports/ppm/initiative-scope"


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions={**VIEWER_PERMISSIONS})
    await create_role(
        db, key="noppm", label="No PPM", permissions={**VIEWER_PERMISSIONS, "ppm.view": False}
    )
    await create_card_type(db, key="Initiative", label="Initiative")
    await create_card_type(db, key="Provider", label="Provider")
    await create_card_type(db, key="Organization", label="Organization")
    return {
        "admin": await create_user(db, email="admin@test.com", role="admin"),
        "viewer": await create_user(db, email="viewer@test.com", role="viewer"),
        "noppm": await create_user(db, email="noppm@test.com", role="noppm"),
    }


class TestInitiativeScope:
    async def test_scope_requires_ppm_view(self, client, env):
        resp = await client.get(URL, headers=auth_headers(env["noppm"]))
        assert resp.status_code == 403

    async def test_scope_lists_initiatives_without_cost_access(self, client, db, env):
        await create_card(db, card_type="Initiative", name="Alpha")
        await create_card(db, card_type="Initiative", name="Beta")
        await create_card(db, card_type="Provider", name="Vendor")
        resp = await client.get(URL, headers=auth_headers(env["viewer"]))
        assert resp.status_code == 200
        data = resp.json()
        assert [i["name"] for i in data["items"]] == ["Alpha", "Beta"]
        assert data["total"] == 2

    async def test_scope_omits_hidden_and_archived(self, client, db, env):
        viewer = env["viewer"]
        await create_stakeholder_role_def(
            db, card_type_key="Initiative", key="watcher", permissions={"card.view": True}
        )
        hidden = await create_card(db, card_type="Initiative", name="Secret")
        archived = await create_card(db, card_type="Initiative", name="Gone", status="ARCHIVED")
        child = await create_card(db, card_type="Initiative", name="Child", parent_id=hidden.id)
        for card in (child, archived):
            db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="watcher"))
        ct = (await db.execute(select(CardType).where(CardType.key == "Initiative"))).scalar_one()
        ct.role_permissions = {"viewer": {"inventory.view": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()

        resp = await client.get(URL, headers=auth_headers(viewer))
        assert resp.status_code == 200
        for card in (hidden, archived):
            assert str(card.id) not in resp.text
            assert card.name not in resp.text
        items = {i["name"]: i for i in resp.json()["items"]}
        assert set(items) == {"Child"}
        assert items["Child"]["parent_id"] is None

    async def test_scope_rejects_another_type(self, client, env):
        resp = await client.get(f"{URL}?type=Application", headers=auth_headers(env["admin"]))
        assert resp.status_code == 422

    async def test_scope_pages_and_searches(self, client, db, env):
        await create_card(db, card_type="Initiative", name="Alpha")
        await create_card(db, card_type="Initiative", name="Beta")
        headers = auth_headers(env["admin"])
        paged = (await client.get(f"{URL}?page_size=1", headers=headers)).json()
        assert len(paged["items"]) == 1
        assert paged["total"] == 2
        second = (await client.get(f"{URL}?page=2&page_size=1", headers=headers)).json()
        assert [i["name"] for i in second["items"]] == ["Beta"]
        found = (await client.get(f"{URL}?search=Alp", headers=headers)).json()
        assert [i["name"] for i in found["items"]] == ["Alpha"]
