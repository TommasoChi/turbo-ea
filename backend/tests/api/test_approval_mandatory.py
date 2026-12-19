"""Approval gate: mandatory relations + mandatory tag groups must be
satisfied before a card can be approved.

Each test operates in its own transaction (savepoint rollback pattern
established in conftest). Admin users have
`inventory.approval_status: True` which maps to `card.approval_status`.
"""

from __future__ import annotations

import pytest

from app.core.permissions import VIEWER_PERMISSIONS
from app.models.stakeholder import Stakeholder
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)


@pytest.fixture
async def approval_env(db):
    """Admin user + Application/Organization card types + one draft card."""
    await create_role(db, key="admin", label="Admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions=VIEWER_PERMISSIONS)
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="Organization", label="Organization")

    admin = await create_user(db, email="admin@test.com", role="admin")
    card = await create_card(db, card_type="Application", name="My App", user_id=admin.id)
    return {"admin": admin, "card": card}


class TestApprovalMandatoryRelation:
    async def test_blocked_when_source_mandatory_relation_missing(self, client, db, approval_env):
        admin = approval_env["admin"]
        card = approval_env["card"]

        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.source_mandatory = True
        await db.flush()

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "approval_blocked_mandatory_missing"
        assert len(detail["missing_relations"]) == 1
        missing = detail["missing_relations"][0]
        assert missing["key"] == "app_operated_by_org"
        assert missing["side"] == "source"
        assert missing["other_type_key"] == "Organization"

    async def test_approve_succeeds_once_relation_present(self, client, db, approval_env):
        admin = approval_env["admin"]
        card = approval_env["card"]

        org = await create_card(db, card_type="Organization", name="Acme", user_id=admin.id)
        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.source_mandatory = True
        await db.flush()
        await create_relation(
            db, type_key="app_operated_by_org", source_id=card.id, target_id=org.id
        )

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["approval_status"] == "APPROVED"

    async def test_target_mandatory_enforced_on_incoming_side(self, client, db, approval_env):
        admin = approval_env["admin"]
        app_card = approval_env["card"]
        org = await create_card(db, card_type="Organization", name="Acme", user_id=admin.id)

        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.target_mandatory = True
        await db.flush()

        # Org has no incoming relation yet — approving it should 400.
        resp = await client.post(
            f"/api/v1/cards/{org.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400, resp.text
        missing = resp.json()["detail"]["missing_relations"][0]
        assert missing["side"] == "target"

        # Link any Application to the Org → approve succeeds.
        await create_relation(
            db, type_key="app_operated_by_org", source_id=app_card.id, target_id=org.id
        )
        resp2 = await client.post(
            f"/api/v1/cards/{org.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp2.status_code == 200, resp2.text


class TestApprovalMandatoryRelationLifecycle:
    """A planned relation satisfies a mandatory relation side — for the
    approval gate, its readiness read and the data-quality score — and an
    ended one does not (discussion #1429)."""

    async def _card_with_only(self, db, approval_env, window: str):
        from tests.relation_windows import WINDOWS

        admin = approval_env["admin"]
        card = approval_env["card"]
        org = await create_card(db, card_type="Organization", name="Acme", user_id=admin.id)
        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.source_mandatory = True
        await db.flush()
        await create_relation(
            db,
            type_key="app_operated_by_org",
            source_id=card.id,
            target_id=org.id,
            lifecycle=WINDOWS[window],
        )
        return admin, card

    @staticmethod
    def _relation_slot(breakdown: dict) -> dict:
        (slot,) = [
            f
            for f in breakdown["factors"]
            if f["kind"] == "relation" and f["key"] == "app_operated_by_org"
        ]
        return slot

    async def test_a_planned_relation_meets_the_mandatory_side(self, client, db, approval_env):
        admin, card = await self._card_with_only(db, approval_env, "planned")

        ready = await client.get(
            f"/api/v1/cards/{card.id}/approval-readiness", headers=auth_headers(admin)
        )
        assert ready.status_code == 200, ready.text
        assert ready.json()["blockers"]["missing_relations"] == []

        dq = await client.get(f"/api/v1/cards/{card.id}/data-quality", headers=auth_headers(admin))
        assert dq.status_code == 200, dq.text
        assert self._relation_slot(dq.json())["filled"] is True

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["approval_status"] == "APPROVED"

    async def test_an_ended_relation_leaves_the_mandatory_side_missing(
        self, client, db, approval_env
    ):
        admin, card = await self._card_with_only(db, approval_env, "ended")

        ready = await client.get(
            f"/api/v1/cards/{card.id}/approval-readiness", headers=auth_headers(admin)
        )
        assert ready.status_code == 200, ready.text
        body = ready.json()
        assert body["can_approve"] is False
        assert [m["key"] for m in body["blockers"]["missing_relations"]] == ["app_operated_by_org"]

        dq = await client.get(f"/api/v1/cards/{card.id}/data-quality", headers=auth_headers(admin))
        assert dq.status_code == 200, dq.text
        assert self._relation_slot(dq.json())["filled"] is False

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400, resp.text
        detail = resp.json()["detail"]
        assert detail["code"] == "approval_blocked_mandatory_missing"
        assert [m["key"] for m in detail["missing_relations"]] == ["app_operated_by_org"]

    async def test_an_ended_relation_meets_the_side_on_a_card_past_its_end_of_life(
        self, client, db, approval_env
    ):
        """A retired card's relation history is the complete record (#1429,
        15 Dec 2026): its ended relations hold the mandatory side."""
        admin, card = await self._card_with_only(db, approval_env, "ended")
        card.lifecycle = {"active": "2000-01-01", "endOfLife": "2001-01-01"}
        await db.flush()

        ready = await client.get(
            f"/api/v1/cards/{card.id}/approval-readiness", headers=auth_headers(admin)
        )
        assert ready.status_code == 200, ready.text
        assert ready.json()["blockers"]["missing_relations"] == []

        dq = await client.get(f"/api/v1/cards/{card.id}/data-quality", headers=auth_headers(admin))
        assert dq.status_code == 200, dq.text
        assert self._relation_slot(dq.json())["filled"] is True

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["approval_status"] == "APPROVED"


class TestApprovalMandatoryRelationPerSubtype:
    """A subtype's ``optional_relations`` lifts the gate for that subtype only (#1296)."""

    async def _setup(self, db):
        from sqlalchemy import select

        from app.models.card_type import CardType

        ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
        ct.subtypes = [
            {"key": "saas", "label": "SaaS", "optional_relations": ["app_operated_by_org"]},
            {"key": "inhouse", "label": "In-house", "optional_relations": []},
        ]
        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.source_mandatory = True
        await db.flush()

    async def test_exempted_subtype_can_be_approved(self, client, db, approval_env):
        admin = approval_env["admin"]
        await self._setup(db)
        card = await create_card(
            db, card_type="Application", name="CRM", subtype="saas", user_id=admin.id
        )
        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["approval_status"] == "APPROVED"

    async def test_other_subtype_and_no_subtype_stay_blocked(self, client, db, approval_env):
        admin = approval_env["admin"]
        await self._setup(db)
        inhouse = await create_card(
            db, card_type="Application", name="ERP", subtype="inhouse", user_id=admin.id
        )
        for card in (inhouse, approval_env["card"]):
            resp = await client.post(
                f"/api/v1/cards/{card.id}/approval-status?action=approve",
                headers=auth_headers(admin),
            )
            assert resp.status_code == 400, resp.text
            detail = resp.json()["detail"]
            assert detail["code"] == "approval_blocked_mandatory_missing"
            assert [m["key"] for m in detail["missing_relations"]] == ["app_operated_by_org"]


class TestApprovalMandatoryTagGroup:
    async def _make_group_and_tag(self, client, admin, *, name="Env", restrict=None):
        group_resp = await client.post(
            "/api/v1/tag-groups",
            json={"name": name, "mandatory": True},
            headers=auth_headers(admin),
        )
        assert group_resp.status_code == 201, group_resp.text
        group_id = group_resp.json()["id"]
        if restrict is not None:
            await client.patch(
                f"/api/v1/tag-groups/{group_id}",
                json={"restrict_to_types": restrict},
                headers=auth_headers(admin),
            )
        tag_resp = await client.post(
            f"/api/v1/tag-groups/{group_id}/tags",
            json={"name": "Prod"},
            headers=auth_headers(admin),
        )
        assert tag_resp.status_code == 201, tag_resp.text
        return group_id, tag_resp.json()["id"]

    async def test_blocked_when_mandatory_tag_group_unsatisfied(self, client, db, approval_env):
        admin = approval_env["admin"]
        card = approval_env["card"]

        # Mandatory group scoped to Application
        _, _tag_id = await self._make_group_and_tag(
            client, admin, name="Env", restrict=["Application"]
        )

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 400, resp.text
        assert len(resp.json()["detail"]["missing_tag_groups"]) == 1
        assert resp.json()["detail"]["missing_tag_groups"][0]["name"] == "Env"

    async def test_approve_succeeds_when_tag_assigned(self, client, db, approval_env):
        admin = approval_env["admin"]
        card = approval_env["card"]
        _, tag_id = await self._make_group_and_tag(
            client, admin, name="Env", restrict=["Application"]
        )

        await client.post(
            f"/api/v1/cards/{card.id}/tags",
            json=[tag_id],
            headers=auth_headers(admin),
        )
        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text

    async def test_mandatory_group_restricted_to_other_type_is_ignored(
        self, client, db, approval_env
    ):
        """A card of type X doesn't need tags from a mandatory group that
        restricts to Y only."""
        admin = approval_env["admin"]
        card = approval_env["card"]
        await self._make_group_and_tag(client, admin, name="OrgTheme", restrict=["Organization"])

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text

    async def test_empty_mandatory_group_is_vacuous(self, client, db, approval_env):
        """A mandatory group with zero tags shouldn't hard-block approval."""
        admin = approval_env["admin"]
        card = approval_env["card"]

        group_resp = await client.post(
            "/api/v1/tag-groups",
            json={"name": "Empty", "mandatory": True},
            headers=auth_headers(admin),
        )
        assert group_resp.status_code == 201
        # No tags added — should be skipped by the gate.

        resp = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve",
            headers=auth_headers(admin),
        )
        assert resp.status_code == 200, resp.text

    async def test_reject_and_reset_are_not_gated(self, client, db, approval_env):
        admin = approval_env["admin"]
        card = approval_env["card"]
        await self._make_group_and_tag(client, admin, name="Env", restrict=["Application"])

        # Reject should still work even with unsatisfied mandatory groups.
        reject = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=reject",
            headers=auth_headers(admin),
        )
        assert reject.status_code == 200
        assert reject.json()["approval_status"] == "REJECTED"

        reset = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=reset",
            headers=auth_headers(admin),
        )
        assert reset.status_code == 200
        assert reset.json()["approval_status"] == "DRAFT"


class TestDataQualityWithMandatory:
    async def test_data_quality_drops_when_mandatory_missing(self, client, db, approval_env):
        """Introducing a new mandatory requirement the card doesn't satisfy
        should lower its data_quality score on the next PATCH."""
        admin = approval_env["admin"]
        card = approval_env["card"]

        # Baseline PATCH so data_quality is computed with no mandatory items.
        baseline = await client.patch(
            f"/api/v1/cards/{card.id}",
            json={"description": "seed"},
            headers=auth_headers(admin),
        )
        assert baseline.status_code == 200, baseline.text
        baseline_dq = baseline.json()["data_quality"]

        # Introduce a mandatory relation that this card can't satisfy yet.
        rt = await create_relation_type(
            db,
            key="app_operated_by_org",
            label="operated by",
            source_type_key="Application",
            target_type_key="Organization",
        )
        rt.source_mandatory = True
        await db.flush()

        # Any PATCH recomputes data_quality.
        after = await client.patch(
            f"/api/v1/cards/{card.id}",
            json={"description": "seed 2"},
            headers=auth_headers(admin),
        )
        assert after.status_code == 200
        assert after.json()["data_quality"] < baseline_dq


async def _actions(client, user, card):
    resp = await client.get(f"/api/v1/cards/{card.id}", headers=auth_headers(user))
    assert resp.status_code == 200, resp.text
    return resp.json()["approval_actions"]


async def _status(client, user, card, action="approve"):
    return await client.post(
        f"/api/v1/cards/{card.id}/approval-status?action={action}", headers=auth_headers(user)
    )


async def test_ready_designer_needs_an_independent_assignment(client, db, approval_env):
    from app.core.permissions import DEFAULT_CARD_PERMISSIONS_BY_ROLE

    viewer = await create_user(db, role="viewer")
    await create_card_type(db, key="BusinessProcess")
    for role in ("processDesign", "responsible"):
        await create_stakeholder_role_def(
            db,
            card_type_key="BusinessProcess",
            key=role,
            permissions=DEFAULT_CARD_PERMISSIONS_BY_ROLE[role],
        )
    card = await create_card(db, card_type="BusinessProcess", data_quality=100)
    db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="processDesign"))
    await db.flush()
    ready = await client.get(
        f"/api/v1/cards/{card.id}/approval-readiness", headers=auth_headers(viewer)
    )
    assert ready.json()["can_approve"] is True
    assert await _actions(client, viewer, card) == []
    before = card.approval_status
    designer_response = await _status(client, viewer, card)
    await db.refresh(card)
    assert designer_response.status_code == 403 and before == card.approval_status
    db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="responsible"))
    await db.flush()
    assert await _actions(client, viewer, card) == ["approve", "reject", "reset"]
    assert (await _status(client, viewer, card)).json() == {"approval_status": "APPROVED"}


async def test_organization_only_responsible_can_approve_without_admin(
    client, db, approval_env, patched_async_session
):
    await create_role(
        db,
        key="custom",
        permissions={
            "inventory.view": True,
            "inventory.approval_status": True,
            "inventory.edit": True,
        },
    )
    user = await create_user(db, role="custom")
    admin = approval_env["admin"]
    card = await create_card(db, card_type="Organization")
    for role in ("custom", "responsible"):
        await create_stakeholder_role_def(
            db, card_type_key="Organization", key=role, permissions={"card.approval_status": True}
        )
        db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role))
        await db.flush()
        if role == "custom":
            assert await _actions(client, user, card) == []
            assert (await _status(client, user, card)).status_code == 403
    assert await _actions(client, user, card) == ["approve"]
    assert (await _status(client, user, card)).json() == {"approval_status": "APPROVED"}
    for action in ("reject", "reset"):
        assert (await _status(client, user, card, action)).status_code == 403
    assert (await _status(client, user, card, "break")).status_code == 422
    edit = await client.patch(
        f"/api/v1/cards/{card.id}", headers=auth_headers(user), json={"name": "No"}
    )
    assert edit.status_code == 403
    await db.refresh(card)
    assert card.approval_status == "APPROVED"
    db.add(Stakeholder(card_id=card.id, user_id=admin.id, role="responsible"))
    await db.flush()
    assert await _actions(client, admin, card) == ["approve", "reject", "reset"]
    for action, target in (("reject", "REJECTED"), ("reset", "DRAFT"), ("approve", "APPROVED")):
        assert (await _status(client, admin, card, action)).json() == {"approval_status": target}


async def test_bulk_order(client, db, approval_env, monkeypatch):
    from unittest.mock import AsyncMock

    from sqlalchemy import delete, event

    from app.services import notification_service

    viewer = await create_user(db, role="viewer")
    await create_stakeholder_role_def(
        db, card_type_key="Organization", permissions={"card.approval_status": True}
    )
    cards = []
    for i in range(10):
        card = await create_card(db, card_type="Organization", name=f"Org {i}")
        cards.append(card)
        if i < 7:
            db.add(Stakeholder(card_id=card.id, user_id=viewer.id, role="responsible"))
    db.add(Stakeholder(card_id=cards[0].id, user_id=approval_env["admin"].id, role="responsible"))
    await db.flush()

    async def by_id(order, size=10):
        response = await client.get(
            f"/api/v1/cards?type=Organization&sort_by=name&sort_dir={order}&page_size={size}",
            headers=auth_headers(viewer),
        )
        assert response.status_code == 200, response.text
        return {r["id"]: r["approval_actions"] for r in response.json()["items"]}

    forward = await by_id("asc")
    reverse = await by_id("desc")
    assert list(forward) == list(reversed(reverse))
    assert (
        forward == reverse == {str(c.id): ["approve"] if i < 7 else [] for i, c in enumerate(cards)}
    )

    # Both pages include an assigned card. Authorization must not query per row.
    statements = []
    bind = db.sync_session.get_bind()

    def count_query(_conn, _cursor, statement, *_args):
        statements.append(statement)

    event.listen(bind, "before_cursor_execute", count_query)
    try:
        assert len(await by_id("asc", 2)) == 2
        small = len(statements)
        statements.clear()
        assert await by_id("asc") == forward
        assert len(statements) == small
    finally:
        event.remove(bind, "before_cursor_execute", count_query)

    execute = db.execute

    async def revoke_on_lock(statement, *args, **kwargs):
        if getattr(statement, "_for_update_arg", None) is not None:
            await execute(
                delete(Stakeholder).where(
                    Stakeholder.user_id == viewer.id, Stakeholder.card_id == cards[0].id
                )
            )
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", revoke_on_lock)
    notify = AsyncMock()
    monkeypatch.setattr(notification_service, "deliver_notification_batch", notify)
    outcomes = []
    for card in cards:
        if not forward[str(card.id)]:
            outcomes.append("skip")
            continue
        response = await _status(client, viewer, card)
        outcomes.append(response.status_code)
        await db.refresh(card)
        if card is cards[0]:
            assert response.status_code == 403 and card.approval_status == "DRAFT"
            notify.assert_not_awaited()
        else:
            assert card.approval_status == "APPROVED"
    assert (outcomes.count(200), outcomes.count("skip"), outcomes.count(403)) == (6, 3, 1)


@pytest.mark.parametrize("operation", ["approve", "bulk-create"])
async def test_approval_rechecks_mcp_session_after_lock(
    client, db, approval_env, monkeypatch, operation
):
    from datetime import UTC, datetime

    from sqlalchemy import select, update

    from app.core.security import create_access_token
    from app.models.card import Card
    from app.models.mcp_session import McpSession
    from app.services import mcp_session_service

    actor = approval_env["admin"]
    card = approval_env["card"]
    session, _ = await mcp_session_service.create(
        db, actor.id, client_name="Test", scope="mcp:write"
    )
    token = create_access_token(actor.id, actor.role, mcp_session_id=session.id)
    headers = {"Authorization": f"Bearer {token}"}
    execute = db.execute

    async def revoke_on_lock(statement, *args, **kwargs):
        if getattr(statement, "_for_update_arg", None) is not None:
            # Leave the cached connection live, as when another transaction revokes it.
            await execute(
                update(McpSession)
                .where(McpSession.id == session.id)
                .values(revoked_at=datetime.now(UTC))
                .execution_options(synchronize_session=False)
            )
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", revoke_on_lock)
    if operation == "approve":
        result = await client.post(
            f"/api/v1/cards/{card.id}/approval-status?action=approve", headers=headers
        )
    else:
        row = {"type": "Application", "row_index": 1, "name": "Late", "approval_status": "APPROVED"}
        result = await client.post(
            "/api/v1/cards/bulk-create", json={"cards": [row]}, headers=headers
        )

    assert result.status_code == 401
    assert result.json()["detail"] == "MCP connection ended"
    await db.refresh(card)
    assert card.approval_status == "DRAFT"
    assert not await db.scalar(select(Card.id).where(Card.name == "Late"))


@pytest.mark.parametrize("change", ["role", "inactive", "expired"])
async def test_approval_rechecks_actor_role_after_lock(
    client, db, approval_env, monkeypatch, change
):
    from datetime import UTC, datetime

    from sqlalchemy import update

    from app.models.user import User

    actor = approval_env["admin"]
    card = approval_env["card"]
    execute = db.execute

    changed = {
        "role": {"role": "viewer"},
        "inactive": {"is_active": False},
        "expired": {"access_expires_at": datetime(2000, 1, 1, tzinfo=UTC)},
    }

    async def demote_on_lock(statement, *args, **kwargs):
        if getattr(statement, "_for_update_arg", None) is not None:
            await execute(
                update(User)
                .where(User.id == actor.id)
                .values(**changed[change])
                .execution_options(synchronize_session=False)
            )
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", demote_on_lock)
    assert (await _status(client, actor, card)).status_code == 403
    await db.refresh(card)
    assert card.approval_status == "DRAFT"


@pytest.mark.parametrize(
    ("kind", "subtype", "role", "assignment", "expected"),
    [
        ("BusinessContext", "process", "bpm_admin", None, ["approve", "reject", "reset"]),
        ("BusinessContext", "process", "viewer", "businessOwner", []),
        ("Organization", None, "viewer", "responsible", ["approve"]),
        ("Initiative", None, "ppm_manager", None, []),
        ("Initiative", None, "ppm_manager", "itProjectManager", ["approve", "reject", "reset"]),
    ],
)
async def test_legacy_switch_only_grants_all_actions(
    client, db, approval_env, kind, subtype, role, assignment, expected
):
    if role != "viewer":
        await create_role(db, key=role, permissions={"inventory.view": True, "ppm.view": True})
    if kind != "Organization":
        await create_card_type(db, key=kind)
    user = await create_user(db, role=role)
    card = await create_card(db, card_type=kind, subtype=subtype)
    if assignment:
        await create_stakeholder_role_def(
            db, card_type_key=kind, key=assignment, permissions={"card.approval_status": True}
        )
        db.add(Stakeholder(card_id=card.id, user_id=user.id, role=assignment))
        await db.flush()
    assert await _actions(client, user, card) == expected
    result = await client.get(f"/api/v1/cards/{card.id}/my-permissions", headers=auth_headers(user))
    assert result.json()["effective"]["can_approval_status"] is (len(expected) == 3)
    response = await _status(client, user, card)
    assert response.status_code == (200 if expected else 403)
    await db.refresh(card)
    assert card.approval_status == ("APPROVED" if expected else "DRAFT")


async def test_readiness_and_actions_honor_new_subtype_denial(client, db, approval_env):
    from sqlalchemy import select

    from app.models.card_type import CardType

    user = await create_user(db, role="viewer")
    card = await create_card(db, subtype="restricted")
    kind = await db.scalar(select(CardType).filter_by(key="Application"))
    url = f"/api/v1/cards/{card.id}/approval-readiness"
    headers = auth_headers(user)
    assert (await client.get(url, headers=headers)).status_code == 200
    kind.role_permissions = {
        "viewer": {"inventory.view": {"value": False, "subtypes": ["restricted"]}}
    }
    await db.flush()
    assert (await client.get(url, headers=headers)).status_code == 404
    assert (await _status(client, user, card)).status_code == 404


async def test_readiness_does_not_use_a_cached_stakeholder_view(client, db, approval_env):
    await create_role(db, key="assigned", permissions={})
    user = await create_user(db, role="assigned")
    card = approval_env["card"]
    role = await create_stakeholder_role_def(db, permissions={"card.view": True})
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role=role.key))
    await db.flush()
    url = f"/api/v1/cards/{card.id}/approval-readiness"
    headers = auth_headers(user)
    assert (await client.get(url, headers=headers)).status_code == 200
    role.permissions = {}
    await db.flush()
    assert (await client.get(url, headers=headers)).status_code == 403


async def test_ppm_detail_approval_without_inventory(client, db, approval_env, monkeypatch):
    from sqlalchemy import update

    from app.models.role import Role

    grants = {"ppm.view": True, "inventory.approval_status": True}
    role = await create_role(db, key="portfolio_reviewer", permissions=grants)
    user = await create_user(db, role=role.key)
    await create_card_type(db, key="Initiative")
    card = await create_card(db, card_type="Initiative")
    headers = auth_headers(user)
    path = f"/api/v1/cards/{card.id}"
    assert (await client.get("/api/v1/cards?type=Initiative", headers=headers)).status_code == 403
    readiness = await client.get(path + "/approval-readiness", headers=headers)
    assert readiness.json()["can_approve"] is True
    assert await _actions(client, user, card) == ["approve", "reject", "reset"]
    assert (await _status(client, user, card)).json() == {"approval_status": "APPROVED"}
    assert (await _status(client, user, card, "reset")).json() == {"approval_status": "DRAFT"}

    execute = db.execute

    async def revoke_ppm_on_lock(statement, *args, **kwargs):
        if getattr(statement, "_for_update_arg", None) is not None:
            await execute(
                update(Role)
                .where(Role.key == role.key)
                .values(permissions={**grants, "ppm.view": False})
                .execution_options(synchronize_session=False)
            )
        return await execute(statement, *args, **kwargs)

    monkeypatch.setattr(db, "execute", revoke_ppm_on_lock)
    assert (await _status(client, user, card)).status_code == 403
    await db.refresh(card)
    assert card.approval_status == "DRAFT"
    assert (await client.get(path + "/approval-readiness", headers=headers)).status_code == 403
