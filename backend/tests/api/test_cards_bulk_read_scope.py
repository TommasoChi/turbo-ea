"""Explicit ID lookups report permission denials. Bulk edits treat denied cards as missing."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.core.permissions import MEMBER_PERMISSIONS
from app.models.card import Card
from app.models.card_type import CardType
from app.models.event import Event
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="member", label="Member", permissions=MEMBER_PERMISSIONS)
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(
        db,
        key="Initiative",
        label="Initiative",
        has_hierarchy=True,
        role_permissions={"member": {"inventory.view": False}},
    )
    readable = await create_card(db, card_type="Application", name="Readable")
    hidden = await create_card(db, card_type="Initiative", name="Hidden Secret")
    admin = await create_user(db, email="admin@t.com", role="admin")
    member = await create_user(db, email="member@t.com", role="member")
    PermissionService.invalidate_type_permission_cache()
    return {"readable": readable, "hidden": hidden, "admin": admin, "member": member}


async def _bulk(client, user, ids, updates=None):
    return await client.patch(
        "/api/v1/cards/bulk",
        json={"ids": [str(i) for i in ids], "updates": updates or {"description": "bulk"}},
        headers=auth_headers(user),
    )


async def _events_for(db, card_id) -> int:
    return await db.scalar(select(func.count()).select_from(Event).where(Event.card_id == card_id))


async def test_explicit_archived_ids_distinguish_denial_from_missing_or_hidden_type(
    client, db, env
):
    await create_card_type(db, key="Retired", built_in=True, is_hidden=True)
    omitted = await create_card(db, card_type="Retired")
    readable, denied = env["readable"], env["hidden"]
    readable.status = denied.status = "ARCHIVED"
    await db.flush()

    resp = await client.get(
        "/api/v1/cards",
        params={"ids": f"{readable.id},{denied.id},{uuid.uuid4()},{omitted.id}"},
        headers=auth_headers(env["member"]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert [(c["id"], c["status"]) for c in body["items"]] == [(str(readable.id), "ARCHIVED")]
    assert body["total"] == 1
    assert body["withheld_ids"] == [str(denied.id)]
    assert denied.name not in resp.text


async def test_withheld_parent_by_subtype_does_not_hide_readable_child(client, db, env):
    await create_card_type(
        db,
        key="Tree",
        has_hierarchy=True,
        subtypes=[{"key": "Private", "label": "Private"}],
        role_permissions={"member": {"inventory.view": {"value": False, "subtypes": ["Private"]}}},
    )
    parent = await create_card(db, card_type="Tree", subtype="Private", name="Restricted parent")
    child = await create_card(db, card_type="Tree", parent_id=parent.id)
    PermissionService.invalidate_type_permission_cache()

    resp = await client.get(
        "/api/v1/cards",
        params={"ids": f"{child.id},{parent.id}"},
        headers=auth_headers(env["member"]),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert [c["id"] for c in body["items"]] == [str(child.id)]
    assert body["withheld_ids"] == [str(parent.id)]
    assert parent.name not in resp.text


class TestHiddenCardIsAMissingId:
    async def test_mixed_call_matches_the_missing_id_call(self, client, db, env):
        before = await _events_for(db, env["hidden"].id)
        missing = await _bulk(client, env["member"], [env["readable"].id, uuid.uuid4()])
        hidden = await _bulk(client, env["member"], [env["readable"].id, env["hidden"].id])
        assert missing.status_code == 200
        assert hidden.status_code == missing.status_code
        assert hidden.json() == missing.json()
        assert [c["id"] for c in hidden.json()] == [str(env["readable"].id)]
        await db.refresh(env["readable"])
        await db.refresh(env["hidden"])
        assert env["readable"].description == "bulk"
        assert env["hidden"].description != "bulk"
        assert await _events_for(db, env["hidden"].id) == before

    async def test_only_hidden_matches_only_missing(self, client, db, env):
        missing = await _bulk(client, env["member"], [uuid.uuid4()])
        hidden = await _bulk(client, env["member"], [env["hidden"].id])
        assert hidden.status_code == missing.status_code
        assert hidden.json() == missing.json()
        assert "Initiative" not in hidden.text
        assert "Hidden Secret" not in hidden.text

    async def test_dry_run_matches_the_dry_run_on_a_missing_id(self, client, env):
        async def dry_run(card_id):
            return await client.patch(
                "/api/v1/cards/bulk",
                json={"ids": [str(card_id)], "updates": {"description": "bulk"}, "dry_run": True},
                headers=auth_headers(env["member"]),
            )

        missing = await dry_run(uuid.uuid4())
        hidden = await dry_run(env["hidden"].id)
        assert hidden.status_code == missing.status_code == 200
        assert hidden.json() == missing.json()
        assert hidden.json()["results"] == []

    async def test_hidden_new_parent_matches_a_missing_parent(self, client, db, env):
        missing = await _bulk(
            client, env["member"], [env["readable"].id], {"parent_id": str(uuid.uuid4())}
        )
        hidden = await _bulk(
            client, env["member"], [env["readable"].id], {"parent_id": str(env["hidden"].id)}
        )
        assert hidden.status_code == missing.status_code == 404
        assert hidden.json() == missing.json()
        await db.refresh(env["readable"])
        assert env["readable"].parent_id is None

    async def test_malformed_new_parent_is_refused_by_the_schema(self, client, env):
        resp = await _bulk(client, env["member"], [env["readable"].id], {"parent_id": "nope"})
        assert resp.status_code == 422


class TestUnchangedBehaviour:
    async def test_unrestricted_caller_edits_every_card(self, client, db, env):
        resp = await _bulk(client, env["admin"], [env["readable"].id, env["hidden"].id])
        assert resp.status_code == 200
        assert len(resp.json()) == 2
        count = await db.scalar(
            select(func.count()).select_from(Card).where(Card.description == "bulk")
        )
        assert count == 2

    async def test_readable_type_with_edit_deny_is_still_403(self, client, db, env):
        ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
        ct.role_permissions = {"member": {"inventory.edit": False}}
        await db.flush()
        PermissionService.invalidate_type_permission_cache()
        resp = await _bulk(client, env["member"], [env["readable"].id])
        assert resp.status_code == 403
        assert "Application" in resp.text

    async def test_without_bulk_edit_permission_is_403(self, client, db, env):
        await create_role(
            db, key="plain", label="Plain", permissions={"inventory.view": True}, is_system=False
        )
        plain = await create_user(db, email="plain@t.com", role="plain")
        resp = await _bulk(client, plain, [env["readable"].id])
        assert resp.status_code == 403


async def test_malformed_id_is_a_400_not_a_500(client, env):
    resp = await _bulk(client, env["member"], ["not-a-uuid"])
    assert resp.status_code == 400
