"""Malformed legacy stakeholder grants must not break inventory or grant access."""

import pytest
from sqlalchemy import select

from app.models.card_type import CardType
from app.models.stakeholder import Stakeholder
from app.services.card_read_scope import CardReadScope
from app.services.permission_service import PermissionService
from tests.conftest import auth_headers, create_stakeholder_role_def
from tests.services import test_card_read_scope as scope_tests


@pytest.fixture(name="legacy_cone_world")
async def legacy_cone_fixture(db):
    return await scope_tests.cone_world.__wrapped__(db)


@pytest.mark.parametrize("permissions", [["legacy"], {"card.approval_status": "false"}])
@pytest.mark.parametrize("inherited", [False, True])
async def test_inventory_ignores_non_object_approval_grants(
    client, db, legacy_cone_world, inherited, permissions
):
    w = legacy_cone_world
    definition = await create_stakeholder_role_def(
        db, card_type_key="ConeSecret", key="malformed", permissions={}
    )
    definition.permissions = permissions
    card_type = await db.scalar(select(CardType).where(CardType.key == "ConeSecret"))
    card_type.role_permissions = {}
    target = w.cards["hidden"]
    db.add(
        Stakeholder(
            card_id=target.id, user_id=(w.report if inherited else w.manager).id, role="malformed"
        )
    )
    await db.flush()
    response = await client.get("/api/v1/cards", headers=auth_headers(w.manager))
    assert response.status_code == 200, response.text
    rows = response.json()["items"]
    row = next(r for r in rows if r["id"] == str(target.id))
    assert row["approval_actions"] == []
    for fresh in (False, True):
        assert not await PermissionService.has_card_permission(
            db, w.manager, target.id, "card.approval_status", fresh=fresh
        )


@pytest.mark.parametrize("permissions", [["legacy"], {"card.view": "false"}])
@pytest.mark.parametrize("fresh", [False, True])
async def test_scope_ignores_non_object_view_grant(db, legacy_cone_world, fresh, permissions):
    w = legacy_cone_world
    definition = await create_stakeholder_role_def(
        db, card_type_key="ConeSecret", key="malformed", permissions={}
    )
    definition.permissions = permissions
    target = w.cards["hidden"]
    db.add(Stakeholder(card_id=target.id, user_id=w.manager.id, role="malformed"))
    await db.flush()
    scope = await CardReadScope.load(db, w.manager, fresh=fresh)
    assert not scope.readable(target.id, target.type, mode="inventory")
