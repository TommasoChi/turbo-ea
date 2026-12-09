"""Another user's e-mail address reaches only a caller holding ``stakeholders.view``
(``GET /users`` also honours ``admin.users``); a caller always sees their own."""

from __future__ import annotations

import csv
import io

import pytest
from sqlalchemy import select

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

BASE = {
    "inventory.view": True,
    "inventory.create": True,
    "inventory.edit": True,
    "inventory.export": True,
    "stakeholders.manage": True,
    "inventory.bulk_edit": True,
}
OWNER_EMAIL = "owner.person@example.com"
READER_EMAIL = "reader.person@example.com"
BLIND_EMAIL = "blind.person@example.com"


@pytest.fixture(autouse=True)
def _fresh_caches():
    def clear():
        PermissionService.invalidate_role_cache()
        PermissionService.invalidate_srd_cache()
        PermissionService.invalidate_type_permission_cache()

    clear()
    yield
    clear()


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="blind", label="Blind", permissions=dict(BASE))
    await create_role(db, key="seer", label="Seer", permissions={**BASE, "stakeholders.view": True})
    await create_role(db, key="peer", label="Peer", permissions={"inventory.view": True})
    admin = await create_user(db, email="admin@test.com", role="admin", display_name="Admin")
    blind = await create_user(db, email=BLIND_EMAIL, role="blind", display_name="Blind One")
    seer = await create_user(db, email=READER_EMAIL, role="seer", display_name="Seer One")
    owner = await create_user(db, email=OWNER_EMAIL, role="peer", display_name="Owner One")
    await create_card_type(db, key="Application", label="Application")
    role_def = await create_stakeholder_role_def(
        db, card_type_key="Application", key="responsible", label="Responsible"
    )
    role_def.is_required = True  # only a required role is nominated at creation
    card = await create_card(db, card_type="Application", name="Billing")
    db.add(Stakeholder(card_id=card.id, user_id=owner.id, role="responsible"))
    await db.flush()
    return {"admin": admin, "blind": blind, "seer": seer, "owner": owner, "card": card}


def _by_id(rows):
    return {r["id"]: r for r in rows}


class TestUsersList:
    async def test_without_permission_others_have_null_email_and_own_is_kept(self, client, env):
        r = await client.get("/api/v1/users", headers=auth_headers(env["blind"]))
        assert r.status_code == 200
        rows = _by_id(r.json())
        assert "email" in rows[str(env["owner"].id)]
        assert rows[str(env["owner"].id)]["email"] is None
        assert rows[str(env["seer"].id)]["email"] is None
        assert rows[str(env["blind"].id)]["email"] == BLIND_EMAIL
        assert rows[str(env["owner"].id)]["display_name"] == "Owner One"

    async def test_with_permission_all_emails(self, client, env):
        r = await client.get("/api/v1/users", headers=auth_headers(env["seer"]))
        rows = _by_id(r.json())
        assert rows[str(env["owner"].id)]["email"] == OWNER_EMAIL
        assert rows[str(env["blind"].id)]["email"] == BLIND_EMAIL

    async def test_admin_keeps_full_payload(self, client, env):
        r = await client.get("/api/v1/users", headers=auth_headers(env["admin"]))
        row = _by_id(r.json())[str(env["owner"].id)]
        assert row["email"] == OWNER_EMAIL
        assert row["role"] == "peer"

    async def test_stakeholder_candidates_still_work(self, client, env):
        r = await client.get(
            "/api/v1/users?eligible_for_stakeholder=true", headers=auth_headers(env["blind"])
        )
        assert r.status_code == 200
        names = {row["display_name"] for row in r.json()}
        assert "Owner One" in names
        assert OWNER_EMAIL not in r.text


class TestUserDetail:
    async def test_own_email_with_uppercase_id(self, client, env):
        r = await client.get(
            f"/api/v1/users/{str(env['blind'].id).upper()}", headers=auth_headers(env["blind"])
        )
        assert r.status_code == 200
        assert r.json()["email"] == BLIND_EMAIL

    async def test_other_user_email_hidden(self, client, env):
        r = await client.get(f"/api/v1/users/{env['owner'].id}", headers=auth_headers(env["blind"]))
        assert r.status_code == 200
        assert "email" in r.json()
        assert r.json()["email"] is None
        assert r.json()["display_name"] == "Owner One"

    async def test_with_permission_email_present(self, client, env):
        r = await client.get(f"/api/v1/users/{env['owner'].id}", headers=auth_headers(env["seer"]))
        assert r.json()["email"] == OWNER_EMAIL

    async def test_own_email_present(self, client, env):
        r = await client.get(f"/api/v1/users/{env['blind'].id}", headers=auth_headers(env["blind"]))
        assert r.json()["email"] == BLIND_EMAIL

    async def test_admin_full_payload(self, client, env):
        r = await client.get(f"/api/v1/users/{env['owner'].id}", headers=auth_headers(env["admin"]))
        assert r.json()["email"] == OWNER_EMAIL
        assert r.json()["role"] == "peer"


def _refs(card_json):
    return {s["user_display_name"]: s for s in card_json["stakeholders"]}


class TestCardStakeholderRefs:
    def _assert_masked(self, card_json):
        ref = _refs(card_json)["Owner One"]
        assert ref["role"] == "responsible"
        assert ref["user_email"] is None
        assert OWNER_EMAIL not in str(card_json)

    async def test_list_masked_without_permission(self, client, env):
        r = await client.get("/api/v1/cards", headers=auth_headers(env["blind"]))
        self._assert_masked(r.json()["items"][0])

    async def test_list_visible_with_permission(self, client, env):
        r = await client.get("/api/v1/cards", headers=auth_headers(env["seer"]))
        assert _refs(r.json()["items"][0])["Owner One"]["user_email"] == OWNER_EMAIL

    async def test_detail_masked_without_permission(self, client, env):
        r = await client.get(f"/api/v1/cards/{env['card'].id}", headers=auth_headers(env["blind"]))
        self._assert_masked(r.json())

    async def test_detail_visible_with_permission(self, client, env):
        r = await client.get(f"/api/v1/cards/{env['card'].id}", headers=auth_headers(env["seer"]))
        assert _refs(r.json())["Owner One"]["user_email"] == OWNER_EMAIL

    async def test_own_stakeholder_row_keeps_email(self, client, env, db):
        db.add(Stakeholder(card_id=env["card"].id, user_id=env["blind"].id, role="responsible"))
        await db.flush()
        r = await client.get(f"/api/v1/cards/{env['card'].id}", headers=auth_headers(env["blind"]))
        refs = _refs(r.json())
        assert refs["Blind One"]["user_email"] == BLIND_EMAIL
        assert refs["Owner One"]["user_email"] is None

    async def test_my_stakeholder_masked_and_visible(self, client, env, db):
        r = await client.get("/api/v1/cards/my-stakeholder", headers=auth_headers(env["owner"]))
        assert r.status_code == 200
        item = r.json()["items"][0]
        assert _refs(item)["Owner One"]["user_email"] == OWNER_EMAIL
        db.add(Stakeholder(card_id=env["card"].id, user_id=env["blind"].id, role="responsible"))
        await db.flush()
        r = await client.get("/api/v1/cards/my-stakeholder", headers=auth_headers(env["blind"]))
        refs = _refs(r.json()["items"][0])
        assert refs["Owner One"]["user_email"] is None
        r = await client.get("/api/v1/cards/my-stakeholder", headers=auth_headers(env["seer"]))
        assert r.json()["items"] == []
        r = await client.get(
            f"/api/v1/cards/my-stakeholder?user_id={env['owner'].id}",
            headers=auth_headers(env["seer"]),
        )
        assert _refs(r.json()["items"][0])["Owner One"]["user_email"] == OWNER_EMAIL

    async def test_update_response_masked_and_visible(self, client, env):
        for who, expected in (("blind", None), ("seer", OWNER_EMAIL)):
            r = await client.patch(
                f"/api/v1/cards/{env['card'].id}",
                json={"description": f"by {who}"},
                headers=auth_headers(env[who]),
            )
            assert r.status_code == 200, r.text
            ref = _refs(r.json())["Owner One"]
            assert ref["role"] == "responsible"
            assert ref["user_email"] == expected

    async def test_create_response_never_carries_the_nominee_email(self, client, env):
        # The create response currently lists no stakeholders at all (the card's
        # collection is already loaded empty in the session); this keeps the
        # e-mail out of it should that ever be fixed.
        r = await client.post(
            "/api/v1/cards",
            json={
                "type": "Application",
                "name": "New one",
                "stakeholders": [{"role": "responsible", "user_id": str(env["owner"].id)}],
            },
            headers=auth_headers(env["blind"]),
        )
        assert r.status_code == 201, r.text
        assert OWNER_EMAIL not in r.text


class TestOtherCardSurfaces:
    async def test_my_created_masks_other_users_email(self, client, env, db):
        card = env["card"]
        card.created_by = env["blind"].id
        await db.flush()
        r = await client.get("/api/v1/cards/my-created", headers=auth_headers(env["blind"]))
        assert r.status_code == 200, r.text
        self._assert_masked(r.json()["items"][0])

    async def test_bulk_update_response_never_carries_another_users_email(self, client, env):
        # The bulk response currently lists no stakeholders (the cards' collections are
        # already loaded empty in the session); this keeps the e-mail out should that
        # ever be fixed.
        r = await client.patch(
            "/api/v1/cards/bulk",
            json={"ids": [str(env["card"].id)], "updates": {"description": "bulk"}},
            headers=auth_headers(env["blind"]),
        )
        assert r.status_code == 200, r.text
        assert OWNER_EMAIL not in r.text

    _assert_masked = TestCardStakeholderRefs._assert_masked


class TestExports:
    async def test_json_owner_email(self, client, env):
        url = "/api/v1/cards/export/json?types=Application&include_stakeholders=true"
        r = await client.get(url, headers=auth_headers(env["blind"]))
        item = r.json()[0]
        assert item["owner"] == "Owner One"
        assert "owner_email" in item
        assert item["owner_email"] is None
        r = await client.get(url, headers=auth_headers(env["seer"]))
        assert r.json()[0]["owner"] == "Owner One"
        assert r.json()[0]["owner_email"] == OWNER_EMAIL

    async def _own_card(self, db, env):
        mine = await create_card(db, card_type="Application", name="Mine")
        db.add(Stakeholder(card_id=mine.id, user_id=env["blind"].id, role="responsible"))
        await db.flush()

    async def test_json_own_email_kept_without_permission(self, client, env, db):
        await self._own_card(db, env)
        url = "/api/v1/cards/export/json?types=Application&include_stakeholders=true"
        r = await client.get(url, headers=auth_headers(env["blind"]))
        owners = {i["name"]: i["owner_email"] for i in r.json()}
        assert owners == {"Mine": BLIND_EMAIL, "Billing": None}

    async def test_csv_own_email_kept_without_permission(self, client, env, db):
        await self._own_card(db, env)
        r = await client.get("/api/v1/cards/export/csv", headers=auth_headers(env["blind"]))
        cells = {row["id"]: row["stakeholders"] for row in csv.DictReader(io.StringIO(r.text))}
        assert set(cells.values()) == {f"Responsible: {BLIND_EMAIL}", "Responsible: Owner One"}

    async def test_csv_cell_has_no_address_without_permission(self, client, env):
        r = await client.get("/api/v1/cards/export/csv", headers=auth_headers(env["blind"]))
        row = list(csv.DictReader(io.StringIO(r.text)))[0]
        assert row["stakeholders"] == "Responsible: Owner One"
        assert "@" not in row["stakeholders"]

    async def test_csv_cell_has_email_with_permission(self, client, env):
        r = await client.get("/api/v1/cards/export/csv", headers=auth_headers(env["seer"]))
        row = list(csv.DictReader(io.StringIO(r.text)))[0]
        assert row["stakeholders"] == f"Responsible: {OWNER_EMAIL}"


class TestBulkByEmail:
    """``POST /stakeholders/bulk`` must not confirm that an address belongs to a user
    to a caller who may manage stakeholders but not view them."""

    KNOWN = "target.person@example.com"
    UNKNOWN = "nobody.here@example.com"

    async def _post(self, client, env, who, email, *, dry_run, by="user_email"):
        op = {"action": "add", "card_id": str(env["card"].id), "role": "responsible"}
        op[by] = email
        return await client.post(
            "/api/v1/stakeholders/bulk",
            json={"operations": [op], "dry_run": dry_run},
            headers=auth_headers(env[who]),
        )

    async def _holders(self, db, env):
        rows = await db.scalars(
            select(Stakeholder.user_id).where(Stakeholder.card_id == env["card"].id)
        )
        return set(rows)

    @pytest.fixture
    async def target(self, db):
        return await create_user(db, email=self.KNOWN, role="peer", display_name="Target")

    @pytest.mark.parametrize("dry_run", [True, False])
    async def test_known_and_unknown_address_answer_the_same(
        self, client, env, db, target, dry_run
    ):
        before = await self._holders(db, env)
        known = await self._post(client, env, "blind", self.KNOWN, dry_run=dry_run)
        unknown = await self._post(client, env, "blind", self.UNKNOWN, dry_run=dry_run)
        assert known.status_code == unknown.status_code == 200
        k, u = known.json()["results"][0], unknown.json()["results"][0]
        assert k == u
        assert k["status"] == "error"
        assert self.KNOWN not in known.text and self.UNKNOWN not in unknown.text
        assert await self._holders(db, env) == before

    async def test_uppercase_address_is_refused_too(self, client, env, db, target):
        r = await self._post(client, env, "blind", self.KNOWN.upper(), dry_run=False)
        assert r.json()["results"][0]["status"] == "error"
        assert target.id not in await self._holders(db, env)

    async def test_own_address_still_works(self, client, env, db):
        r = await self._post(client, env, "blind", BLIND_EMAIL.upper(), dry_run=False)
        assert r.json()["results"][0]["status"] == "added", r.text
        assert env["blind"].id in await self._holders(db, env)

    async def test_user_id_op_works_without_view(self, client, env, db, target):
        r = await self._post(client, env, "blind", str(target.id), dry_run=False, by="user_id")
        assert r.json()["results"][0]["status"] == "added", r.text
        assert target.id in await self._holders(db, env)

    async def test_with_view_known_added_unknown_not_found(self, client, env, db, target):
        known = await self._post(client, env, "seer", self.KNOWN, dry_run=False)
        assert known.json()["results"][0]["status"] == "added", known.text
        assert target.id in await self._holders(db, env)
        unknown = await self._post(client, env, "seer", self.UNKNOWN, dry_run=False)
        assert unknown.json()["results"][0]["error"] == f"User not found: {self.UNKNOWN}"
