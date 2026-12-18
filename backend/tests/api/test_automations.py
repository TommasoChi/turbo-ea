"""The Automations REST API: vocabulary, rules, enabling, holds, settings and audit entries."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLogEntry
from app.services.automations import repository as repo
from tests.api.automations_support import (  # noqa: F401 - fixtures
    automation_rule_sessions,
    automation_world,
    hide_secret_from,
    rule_body,
    stakeholder_actions,
)
from tests.conftest import create_card, create_user

URL = "/api/v1/automations"
PROBLEMS_ONLY = ["actions_required"]


async def make_rule(client, world, who="admin", **changes) -> dict:
    resp = await client.post(f"{URL}/rules", json=rule_body(**changes), headers=world.headers[who])
    assert resp.status_code == 201, resp.text
    return resp.json()


async def audit_actions(db) -> list[str]:
    rows = await db.execute(select(AuditLogEntry.action).order_by(AuditLogEntry.created_at))
    return [a for a in rows.scalars() if a.startswith("admin.automation.")]


# --- vocabulary ----------------------------------------------------------------


async def test_vocabulary_lists_fields_and_actions(client, world):
    resp = await client.get(
        f"{URL}/vocabulary", params={"type": "Application"}, headers=world.headers["viewer"]
    )
    assert resp.status_code == 200
    body = resp.json()
    kinds = {a["kind"] for a in body["actions"]}
    assert "set_field" in kinds and "assign_stakeholder" not in kinds  # the viewer cannot grant
    assert "attributes.notes" in {f["path"] for f in body["fields"]}


async def test_vocabulary_offers_stakeholder_actions_to_a_role_granter(client, world):
    resp = await client.get(
        f"{URL}/vocabulary", params={"type": "Application"}, headers=world.headers["granter"]
    )
    assert "assign_stakeholder" in {a["kind"] for a in resp.json()["actions"]}


async def test_vocabulary_needs_the_view_permission(client, world):
    resp = await client.get(
        f"{URL}/vocabulary", params={"type": "Application"}, headers=world.headers["nobody"]
    )
    assert resp.status_code == 403


async def test_vocabulary_rejects_a_missing_or_unknown_type(client, world):
    headers = world.headers["viewer"]
    assert (await client.get(f"{URL}/vocabulary", headers=headers)).status_code == 422
    assert (
        await client.get(f"{URL}/vocabulary", params={"type": "Nope"}, headers=headers)
    ).status_code == 404


# --- rules: create, read ---------------------------------------------------------


async def test_create_rule_saves_it_paused(client, world):
    created = await make_rule(client, world, "manager")
    assert created["enabled"] is False and created["problems"] == []
    assert created["trigger"] == {"kind": "card.created"}
    assert created["created_by"] == str(world.users["manager"].id)
    got = await client.get(f"{URL}/rules/{created['id']}", headers=world.headers["viewer"])
    assert got.status_code == 200 and got.json()["name"] == "Mark new applications"


async def test_a_rule_with_problems_is_saved_paused_and_reports_them(client, world):
    created = await make_rule(client, world, actions=[])
    assert [p["code"] for p in created["problems"]] == PROBLEMS_ONLY
    assert created["problems"][0] == {"code": "actions_required", "path": "actions", "params": {}}


async def test_creating_an_enabled_rule_with_problems_is_422_and_saves_nothing(client, world, db):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(actions=[], enabled=True), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json() == {
        "detail": {"problems": [{"code": "actions_required", "path": "actions", "params": {}}]}
    }
    assert await repo.list_rules(db) == []


async def test_creating_an_enabled_valid_rule_turns_it_on(client, world):
    created = await make_rule(client, world, enabled=True)
    assert created["enabled"] is True


async def test_list_rules_carries_problems_and_warnings(client, world):
    await make_rule(client, world, name="B", actions=[])
    await make_rule(client, world, name="A")
    resp = await client.get(f"{URL}/rules", headers=world.headers["viewer"])
    assert [r["name"] for r in resp.json()] == ["A", "B"]
    assert resp.json()[1]["problems"] and resp.json()[0]["warnings"] == []


async def test_rules_need_the_right_permission(client, world):
    rule = await make_rule(client, world)
    assert (await client.get(f"{URL}/rules", headers=world.headers["nobody"])).status_code == 403
    assert (
        await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["nobody"])
    ).status_code == 403
    assert (
        await client.post(f"{URL}/rules", json=rule_body(), headers=world.headers["viewer"])
    ).status_code == 403
    assert (
        await client.put(
            f"{URL}/rules/{rule['id']}", json=rule_body(), headers=world.headers["viewer"]
        )
    ).status_code == 403
    assert (
        await client.delete(f"{URL}/rules/{rule['id']}", headers=world.headers["viewer"])
    ).status_code == 403


@pytest.mark.parametrize("name", ["", "x" * 201])
async def test_create_rejects_a_bad_name(client, world, name):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(name=name), headers=world.headers["admin"]
    )
    assert resp.status_code == 422


async def test_unknown_rule_is_404(client, world):
    missing = uuid.uuid4()
    headers = world.headers["admin"]
    assert (await client.get(f"{URL}/rules/{missing}", headers=headers)).status_code == 404
    assert (
        await client.put(f"{URL}/rules/{missing}", json=rule_body(), headers=headers)
    ).status_code == 404
    assert (await client.delete(f"{URL}/rules/{missing}", headers=headers)).status_code == 404
    assert (
        await client.post(f"{URL}/rules/{missing}/enabled", json={"enabled": True}, headers=headers)
    ).status_code == 404


async def test_malformed_id_is_422(client, world):
    headers = world.headers["admin"]
    assert (await client.get(f"{URL}/rules/not-a-uuid", headers=headers)).status_code == 422
    assert (
        await client.put(f"{URL}/rules/not-a-uuid", json=rule_body(), headers=headers)
    ).status_code == 422
    assert (
        await client.delete(f"{URL}/rules/not-a-uuid/holds", headers=headers)
    ).status_code == 422
    assert (await client.get(f"{URL}/runs/not-a-uuid", headers=headers)).status_code == 422
    assert (
        await client.get(f"{URL}/runs", params={"rule_id": "x"}, headers=headers)
    ).status_code == 422


# --- rules: update, delete -------------------------------------------------------


async def test_update_replaces_the_definition(client, world):
    rule = await make_rule(client, world)
    body = rule_body(
        name="Renamed",
        trigger={"kind": "schedule", "cron": "0 4 * * *"},
        actions=[{"kind": "stop"}],
    )
    resp = await client.put(
        f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["manager"]
    )
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert out["name"] == "Renamed" and out["trigger"]["cron"] == "0 4 * * *"
    assert out["actions"] == [{"kind": "stop"}] and out["updated_by"] == str(
        world.users["manager"].id
    )


async def test_update_enabling_a_rule_with_problems_is_422(client, world):
    rule = await make_rule(client, world)
    resp = await client.put(
        f"{URL}/rules/{rule['id']}",
        json=rule_body(actions=[], enabled=True),
        headers=world.headers["admin"],
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "actions_required"
    stored = await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["admin"])
    assert stored.json()["actions"] != []


async def test_delete_removes_the_rule(client, world):
    rule = await make_rule(client, world)
    resp = await client.delete(f"{URL}/rules/{rule['id']}", headers=world.headers["manager"])
    assert resp.status_code == 204
    assert (
        await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["admin"])
    ).status_code == 404


# --- stakeholder actions need their own permission -------------------------------


async def test_stakeholder_rule_needs_grant_roles(client, world):
    assign = stakeholder_actions(world.users["manager"].id)
    resp = await client.post(
        f"{URL}/rules", json=rule_body(actions=assign), headers=world.headers["manager"]
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "role_permission_required"

    granted = await make_rule(client, world, "granter", actions=assign)
    put = await client.put(
        f"{URL}/rules/{granted['id']}",
        json=rule_body(actions=assign),
        headers=world.headers["manager"],
    )
    assert put.status_code == 403 and put.json()["detail"]["code"] == "role_permission_required"
    ok = await client.put(
        f"{URL}/rules/{granted['id']}",
        json=rule_body(actions=assign),
        headers=world.headers["granter"],
    )
    assert ok.status_code == 200

    enable = {"enabled": True}
    denied = await client.post(
        f"{URL}/rules/{granted['id']}/enabled", json=enable, headers=world.headers["manager"]
    )
    assert (
        denied.status_code == 403 and denied.json()["detail"]["code"] == "role_permission_required"
    )
    allowed = await client.post(
        f"{URL}/rules/{granted['id']}/enabled", json=enable, headers=world.headers["granter"]
    )
    assert allowed.status_code == 200 and allowed.json()["enabled"] is True

    run = await client.post(
        f"{URL}/rules/{granted['id']}/run", json={}, headers=world.headers["manager"]
    )
    assert run.status_code == 403 and run.json()["detail"]["code"] == "role_permission_required"


async def test_a_manager_may_switch_a_role_granting_rule_off(client, world):
    granted = await make_rule(
        client,
        world,
        "granter",
        actions=stakeholder_actions(world.users["granter"].id),
        enabled=True,
    )
    resp = await client.post(
        f"{URL}/rules/{granted['id']}/enabled",
        json={"enabled": False},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 200 and resp.json()["enabled"] is False


# --- enabling ----------------------------------------------------------------------


async def test_enable_and_disable_a_rule(client, world):
    rule = await make_rule(client, world)
    on = await client.post(
        f"{URL}/rules/{rule['id']}/enabled",
        json={"enabled": True},
        headers=world.headers["manager"],
    )
    assert on.status_code == 200 and on.json()["enabled"] is True
    off = await client.post(
        f"{URL}/rules/{rule['id']}/enabled",
        json={"enabled": False},
        headers=world.headers["manager"],
    )
    assert off.json()["enabled"] is False


async def test_enable_with_problems_is_422(client, world):
    rule = await make_rule(client, world, actions=[])
    resp = await client.post(
        f"{URL}/rules/{rule['id']}/enabled", json={"enabled": True}, headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json() == {
        "detail": {"problems": [{"code": "actions_required", "path": "actions", "params": {}}]}
    }


async def test_enable_needs_manage_and_a_boolean(client, world):
    rule = await make_rule(client, world)
    url = f"{URL}/rules/{rule['id']}/enabled"
    assert (
        await client.post(url, json={"enabled": True}, headers=world.headers["viewer"])
    ).status_code == 403
    assert (
        await client.post(url, json={"enabled": "maybe"}, headers=world.headers["admin"])
    ).status_code == 422
    assert (await client.post(url, json={}, headers=world.headers["admin"])).status_code == 422


# --- holds --------------------------------------------------------------------------


async def test_clearing_holds_lets_the_rule_act_again(client, world, db):
    rule = await make_rule(client, world)
    for name in ("one", "two"):
        card = await create_card(db, card_type="Application", name=name)
        await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    resp = await client.delete(f"{URL}/rules/{rule['id']}/holds", headers=world.headers["manager"])
    assert resp.status_code == 200 and resp.json() == {"cleared": 2}
    assert await repo.held_subject_ids(db, rule["id"]) == set()


async def test_holds_unknown_rule_is_404(client, world):
    resp = await client.delete(f"{URL}/rules/{uuid.uuid4()}/holds", headers=world.headers["admin"])
    assert resp.status_code == 404


async def test_clearing_holds_needs_manage(client, world):
    rule = await make_rule(client, world)
    resp = await client.delete(f"{URL}/rules/{rule['id']}/holds", headers=world.headers["viewer"])
    assert resp.status_code == 403


# --- a definition never shows a card the reader cannot read -------------------------


async def hidden_ref_rule(client, world, secret) -> dict:
    return await make_rule(
        client,
        world,
        conditions={
            "mode": "all",
            "members": [{"field": "parent_id", "op": "is", "value": str(secret.id)}],
        },
        actions=[
            {
                "kind": "link_relation",
                "relation_type": "app_to_secret",
                "target": {"kind": "card", "card_id": str(secret.id)},
            }
        ],
    )


async def test_a_reader_with_access_sees_the_real_card_id(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    got = await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["manager"])
    assert got.json()["actions"][0]["target"] == {"kind": "card", "card_id": str(secret.id)}


async def test_a_reader_without_access_sees_a_token_and_never_the_id(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]
    for resp in (
        await client.get(f"{URL}/rules/{rule['id']}", headers=headers),
        await client.get(f"{URL}/rules", headers=headers),
    ):
        assert str(secret.id) not in resp.text
        assert "Vault" not in resp.text
    detail = (await client.get(f"{URL}/rules/{rule['id']}", headers=headers)).json()
    token = detail["actions"][0]["target"]["hidden"]
    assert detail["actions"][0]["target"] == {"kind": "card", "hidden": token}
    assert detail["conditions"]["members"][0]["value"] == f"hidden:{token}"
    again = (await client.get(f"{URL}/rules/{rule['id']}", headers=headers)).json()
    assert again["actions"][0]["target"]["hidden"] == token


async def test_sending_the_token_back_keeps_the_stored_id(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]
    detail = (await client.get(f"{URL}/rules/{rule['id']}", headers=headers)).json()
    body = rule_body(
        name="Edited by someone who cannot see the card",
        conditions=detail["conditions"],
        actions=detail["actions"],
    )
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    assert str(secret.id) not in resp.text
    stored = await repo.get_rule(db, rule["id"])
    assert stored["name"] == "Edited by someone who cannot see the card"
    assert stored["definition"]["actions"][0]["target"] == {
        "kind": "card",
        "card_id": str(secret.id),
    }
    assert stored["definition"]["conditions"]["members"][0]["value"] == str(secret.id)


async def test_an_unknown_token_is_refused(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    forged = {"kind": "card", "hidden": "0" * 32}
    body = rule_body(
        actions=[{"kind": "link_relation", "relation_type": "app_to_secret", "target": forged}]
    )
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "actions[0].target", "params": {}}
    ]
    created = await client.post(f"{URL}/rules", json=body, headers=world.headers["admin"])
    assert created.status_code == 422
    assert created.json()["detail"]["problems"][0]["code"] == "card_ref_unknown"


async def test_a_card_that_no_longer_exists_reads_as_a_token(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    await db.delete(secret)
    await db.flush()
    got = await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["admin"])
    assert "hidden" in got.json()["actions"][0]["target"]
    assert str(secret.id) not in got.text


# --- settings -------------------------------------------------------------------------


async def test_settings_round_trip(client, world, db):
    user = await create_user(db, display_name="Fallback Person")
    headers = world.headers["manager"]
    first = await client.get(f"{URL}/settings", headers=headers)
    assert first.json() == {"fallback_user_id": None, "max_cards_per_scan": 2000}
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": str(user.id), "max_cards_per_scan": 500},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"fallback_user_id": str(user.id), "max_cards_per_scan": 500}
    assert (await client.get(f"{URL}/settings", headers=headers)).json() == resp.json()


async def test_settings_need_manage(client, world):
    assert (await client.get(f"{URL}/settings", headers=world.headers["viewer"])).status_code == 403
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": None, "max_cards_per_scan": 500},
        headers=world.headers["viewer"],
    )
    assert resp.status_code == 403


@pytest.mark.parametrize("cap", [99, 20001])
async def test_settings_refuse_a_cap_out_of_range(client, world, cap):
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": None, "max_cards_per_scan": cap},
        headers=world.headers["admin"],
    )
    assert resp.status_code == 422


async def test_settings_refuse_an_inactive_or_unknown_fallback_user(client, world, db):
    user = await create_user(db)
    user.is_active = False
    await db.flush()
    headers = world.headers["admin"]
    for fallback in (str(user.id), str(uuid.uuid4())):
        resp = await client.put(
            f"{URL}/settings",
            json={"fallback_user_id": fallback, "max_cards_per_scan": 500},
            headers=headers,
        )
        assert resp.status_code == 422


# --- the Security & admin log ------------------------------------------------------------


async def test_every_mutation_records_an_admin_log_entry(client, world, db):
    admin = world.headers["admin"]
    rule = await make_rule(client, world)
    await client.put(f"{URL}/rules/{rule['id']}", json=rule_body(name="Second name"), headers=admin)
    await client.post(f"{URL}/rules/{rule['id']}/enabled", json={"enabled": True}, headers=admin)
    await client.post(f"{URL}/rules/{rule['id']}/enabled", json={"enabled": False}, headers=admin)
    await client.delete(f"{URL}/rules/{rule['id']}/holds", headers=admin)
    await client.put(
        f"{URL}/settings", json={"fallback_user_id": None, "max_cards_per_scan": 300}, headers=admin
    )
    await client.delete(f"{URL}/rules/{rule['id']}", headers=admin)
    assert await audit_actions(db) == [
        "admin.automation.created",
        "admin.automation.updated",
        "admin.automation.enabled",
        "admin.automation.disabled",
        "admin.automation.holds_cleared",
        "admin.automation.settings_changed",
        "admin.automation.deleted",
    ]
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.created")
        )
    ).scalar_one()
    assert (entry.target_type, entry.target_id, entry.target_label) == (
        "automation",
        rule["id"],
        "Mark new applications",
    )


async def test_a_refused_save_leaves_no_log_entry(client, world, db):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(actions=[], enabled=True), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert await audit_actions(db) == []


async def test_the_update_entry_describes_what_changed_in_words(client, world, db):
    rule = await make_rule(client, world)
    body = rule_body(
        trigger={"kind": "card.updated"},
        conditions={"mode": "all", "members": [{"field": "attributes.notes", "op": "is_empty"}]},
        actions=[{"kind": "set_field", "field": "notes", "value": "seen"}, {"kind": "stop"}],
        options={"once_per_subject": False, "reconcile": True},
    )
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.updated")
        )
    ).scalar_one()
    items = entry.details["items"]
    kinds = {i["kind"] for i in items}
    assert kinds == {
        "automation.trigger_changed",
        "automation.condition_added",
        "automation.action_added",
        "automation.option_changed",
    }
    condition = next(i for i in items if i["kind"] == "automation.condition_added")
    assert condition["field"] == "Notes"  # the field's label, not attributes.notes
