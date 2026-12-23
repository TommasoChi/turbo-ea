"""The Automations REST API: vocabulary, rules, enabling, holds, settings and audit entries."""

from __future__ import annotations

import json
import logging
import uuid

import pytest
from sqlalchemy import delete, event, select, update

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.automation_rule import AutomationRule
from app.models.card_type import CardType
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services import seed
from app.services.automations import jobs, scan_jobs, subjects
from app.services.automations import repository as repo
from app.services.automations.model import MAX_NAME_LENGTH
from app.services.permission_service import PermissionService
from tests.api.automations_support import (  # noqa: F401 - fixtures
    automation_rule_sessions,
    automation_world,
    hide_secret_from,
    rule_body,
    stakeholder_actions,
)
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_user,
)

URL = "/api/v1/automations"
PROBLEMS_ONLY = ["actions_required"]
ROLE_REFUSED = {
    "detail": {
        "problems": [
            {
                "code": "role_permission_required",
                "path": "actions[0].kind",
                "params": {"kind": "assign_stakeholder"},
            }
        ]
    }
}


async def make_rule(client, world, who="admin", **changes) -> dict:
    resp = await client.post(f"{URL}/rules", json=rule_body(**changes), headers=world.headers[who])
    assert resp.status_code == 201, resp.text
    return resp.json()


async def draft(client, headers, body, rule_id=None):
    """A test run of ``body``: the path a caller who cannot read every card has left for a rule."""
    extra = {"rule_id": str(rule_id)} if rule_id else {}
    return await client.post(f"{URL}/rules/test-run", json={**body, **extra}, headers=headers)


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


async def test_vocabulary_gives_a_select_field_its_option_keys(client, world, db):
    await create_card_type(
        db,
        key="Server",
        label="Server",
        fields_schema=[
            {
                "section": "Hosting",
                "fields": [
                    {
                        "key": "hosting",
                        "type": "single_select",
                        "label": "Hosting",
                        "options": [{"key": "cloud", "label": "Cloud"}, {"key": "onprem"}],
                    }
                ],
            }
        ],
    )
    from app.services.automations import subjects

    subjects.invalidate_snapshot()
    resp = await client.get(
        f"{URL}/vocabulary", params={"type": "Server"}, headers=world.headers["viewer"]
    )
    field = next(f for f in resp.json()["fields"] if f["path"] == "attributes.hosting")
    assert field["options"] == [{"key": "cloud"}, {"key": "onprem"}]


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


UNSAVEABLE = {
    "blank_name": (
        {"name": "   "},
        {"code": "name_required", "path": "name", "params": {}},
    ),
    "empty_name": (
        {"name": ""},
        {"code": "name_required", "path": "name", "params": {}},
    ),
    "long_name": (
        {"name": "x" * (MAX_NAME_LENGTH + 1)},
        {"code": "name_too_long", "path": "name", "params": {"max": MAX_NAME_LENGTH}},
    ),
    "empty_card_type": (
        {"subject_type": ""},
        {"code": "card_type_unknown", "path": "subject_type", "params": {"subject_type": ""}},
    ),
}


@pytest.mark.parametrize("changes, problem", UNSAVEABLE.values(), ids=list(UNSAVEABLE))
async def test_creating_a_nameless_or_typeless_rule_is_worded_422_and_saves_nothing(
    client, world, db, changes, problem
):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(**changes), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json() == {"detail": {"problems": [problem]}}
    assert await repo.list_rules(db) == []


@pytest.mark.parametrize("changes, problem", UNSAVEABLE.values(), ids=list(UNSAVEABLE))
async def test_updating_to_a_nameless_or_typeless_rule_is_worded_422_and_keeps_the_rule(
    client, world, db, changes, problem
):
    rule = await make_rule(client, world)
    resp = await client.put(
        f"{URL}/rules/{rule['id']}", json=rule_body(**changes), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json() == {"detail": {"problems": [problem]}}
    got = await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["admin"])
    assert got.json()["name"] == "Mark new applications"
    assert got.json()["subject_type"] == "Application"


@pytest.mark.parametrize("changes, problem", UNSAVEABLE.values(), ids=list(UNSAVEABLE))
async def test_test_running_a_nameless_or_typeless_draft_is_worded_422(
    client, world, changes, problem
):
    resp = await client.post(
        f"{URL}/rules/test-run", json=rule_body(**changes), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json() == {"detail": {"problems": [problem]}}


async def test_a_non_empty_unknown_card_type_is_still_saved_paused(client, world):
    created = await make_rule(client, world, subject_type="Gone")
    assert [p["code"] for p in created["problems"]] == ["card_type_unknown"]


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
    assert (await client.delete(f"{URL}/rules/not-a-uuid", headers=headers)).status_code == 422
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
    assert resp.status_code == 422
    assert resp.json() == ROLE_REFUSED

    granted = await make_rule(client, world, "granter", actions=assign)
    put = await client.put(
        f"{URL}/rules/{granted['id']}",
        json=rule_body(actions=assign),
        headers=world.headers["manager"],
    )
    assert put.status_code == 422 and put.json() == ROLE_REFUSED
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
    assert denied.status_code == 422 and denied.json() == ROLE_REFUSED
    allowed = await client.post(
        f"{URL}/rules/{granted['id']}/enabled", json=enable, headers=world.headers["granter"]
    )
    assert allowed.status_code == 200 and allowed.json()["enabled"] is True

    run = await client.post(
        f"{URL}/rules/{granted['id']}/run", json={}, headers=world.headers["manager"]
    )
    assert run.status_code == 422 and run.json() == ROLE_REFUSED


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
    shown = detail["conditions"]["members"][0]["value"]
    # one card, two roles (a condition value, a link target): two tokens
    assert shown.startswith("hidden:") and shown != f"hidden:{token}"
    again = (await client.get(f"{URL}/rules/{rule['id']}", headers=headers)).json()
    assert again["actions"][0]["target"]["hidden"] == token


async def test_a_draft_sending_the_token_back_is_accepted_and_keeps_the_stored_id(
    client, world, db
):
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
    resp = await draft(client, headers, body, rule["id"])
    assert resp.status_code == 202, resp.text
    assert str(secret.id) not in resp.text
    await scan_jobs.wait(resp.json()["job_id"])
    stored = await repo.get_rule(db, rule["id"])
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
    headers = world.headers["granter"]
    first = await client.get(f"{URL}/settings", headers=headers)
    assert first.json() == {
        "fallback_user_id": None,
        "max_cards_per_scan": 2000,
        "notify_window_minutes": 15,
        "webhook_allow_hosts": [],
    }
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": str(user.id), "max_cards_per_scan": 500},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "fallback_user_id": str(user.id),
        "max_cards_per_scan": 500,
        "notify_window_minutes": 15,
        "webhook_allow_hosts": [],
    }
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
        assert resp.json()["detail"] == {
            "problems": [
                {"code": "fallback_user_invalid", "path": "fallback_user_id", "params": {}}
            ]
        }


FALLBACK_GRANT_REFUSED = {
    "detail": {
        "problems": [{"code": "fallback_grant_required", "path": "fallback_user_id", "params": {}}]
    }
}


async def test_settings_changing_the_fallback_needs_grant_roles(client, world, db):
    person = await create_user(db, display_name="Fallback Person")
    manager = world.headers["manager"]
    entries = len(await audit_actions(db))
    for fallback in (str(person.id), str(world.users["manager"].id)):
        resp = await client.put(
            f"{URL}/settings",
            json={"fallback_user_id": fallback, "max_cards_per_scan": 500},
            headers=manager,
        )
        assert resp.status_code == 422 and resp.json() == FALLBACK_GRANT_REFUSED
    assert await stored_settings(client, world) == {
        "fallback_user_id": None,
        "max_cards_per_scan": 2000,
        "notify_window_minutes": 15,
        "webhook_allow_hosts": [],
    }
    assert len(await audit_actions(db)) == entries


async def test_settings_clearing_the_fallback_needs_grant_roles(client, world, db):
    person = await create_user(db, display_name="Fallback Person")
    granter = world.headers["granter"]
    body = {"fallback_user_id": str(person.id), "max_cards_per_scan": 500}
    assert (await client.put(f"{URL}/settings", json=body, headers=granter)).status_code == 200
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": None, "max_cards_per_scan": 500},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422 and resp.json() == FALLBACK_GRANT_REFUSED
    assert (await stored_settings(client, world))["fallback_user_id"] == str(person.id)


async def test_settings_a_manager_keeps_the_fallback_and_changes_the_cap(client, world, db):
    person = await create_user(db, display_name="Fallback Person")
    body = {"fallback_user_id": str(person.id), "max_cards_per_scan": 500}
    await client.put(f"{URL}/settings", json=body, headers=world.headers["granter"])
    resp = await client.put(
        f"{URL}/settings",
        json={**body, "max_cards_per_scan": 700},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "fallback_user_id": str(person.id),
        "max_cards_per_scan": 700,
        "notify_window_minutes": 15,
        "webhook_allow_hosts": [],
    }


async def test_settings_a_holder_of_grant_roles_changes_the_fallback(client, world, db):
    person = await create_user(db, display_name="Fallback Person")
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": str(person.id), "max_cards_per_scan": 500},
        headers=world.headers["granter"],
    )
    assert resp.status_code == 200 and resp.json()["fallback_user_id"] == str(person.id)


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


async def test_the_update_entry_names_the_parts_without_their_values(client, world, db):
    rule = await make_rule(client, world)
    body = rule_body(
        conditions={
            "mode": "all",
            "members": [
                {"field": "subtype", "op": "is", "value": "web"},
                {"field": "lifecycle.phase", "op": "is", "value": "active"},
            ],
        },
        actions=[
            {
                "kind": "set_lifecycle_date",
                "phase": "active",
                "date": {"kind": "today_plus", "days": 7},
            },
            {"kind": "set_subtype", "subtype": "web"},
        ],
    )
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.updated")
        )
    ).scalar_one()
    assert entry.details["items"] == [
        {"kind": "automation.condition_added", "field_code": "subtype"},
        {"kind": "automation.condition_added", "field_code": "lifecycle.phase"},
        {"kind": "automation.action_added", "action": "set_lifecycle_date"},
        {"kind": "automation.action_added", "action": "set_subtype"},
        {"kind": "automation.action_removed", "action": "set_field"},
    ]


async def _updated_items(db) -> list[dict]:
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.updated")
        )
    ).scalar_one()
    return entry.details["items"]


async def test_a_condition_on_a_role_or_a_relation_type_is_logged_by_its_label(client, world, db):
    rule = await make_rule(client, world)
    members = [
        {"field": "stakeholders.owner", "op": "has_nobody"},
        {"field": "relations.app_to_secret", "op": "has_none"},
    ]
    body = rule_body(conditions={"mode": "all", "members": members})
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    assert await _updated_items(db) == [
        {"kind": "automation.condition_added", "field": "Owner"},
        {"kind": "automation.condition_added", "field": "uses"},
    ]


async def test_a_built_in_field_never_takes_the_label_of_an_attribute_with_its_key(
    client, world, db
):
    from app.models.card_type import CardType

    card_type = (
        await db.execute(select(CardType).where(CardType.key == "Application"))
    ).scalar_one()
    card_type.fields_schema = [
        {"section": "General", "fields": [{"key": "description", "type": "text", "label": "Blurb"}]}
    ]
    await db.flush()
    rule = await make_rule(client, world)
    members = [{"field": "description", "op": "is_empty"}]
    body = rule_body(conditions={"mode": "all", "members": members})
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    assert await _updated_items(db) == [
        {"kind": "automation.condition_added", "field_code": "description"}
    ]


async def test_definition_labels_is_exactly_the_labels_of_the_subject_type(world, db):
    from app.services.automations import rule_service
    from tests.conftest import create_relation_type, create_stakeholder_role_def
    from tests.services.automations.conftest import APPLICATION_FIELDS

    await create_relation_type(
        db,
        key="secret_to_app",
        label="feeds",
        source_type_key="Secret",
        target_type_key="Application",
    )
    await create_relation_type(
        db,
        key="secret_to_secret",
        label="mirrors",
        source_type_key="Secret",
        target_type_key="Secret",
    )
    await create_stakeholder_role_def(db, card_type_key="Secret", key="keeper", label="Keeper")
    await create_card(db, card_type="Application", name="Zeta App")
    expected = {
        **{f"attributes.{f['key']}": f["label"] for f in APPLICATION_FIELDS[0]["fields"]},
        "stakeholders.owner": "Owner",
        "relations.app_to_secret": "uses",
        "relations.secret_to_app": "feeds",
    }
    assert await rule_service.definition_labels(db, "Application") == expected


async def test_a_subject_type_change_keeps_the_labels_of_the_conditions_it_drops(client, world, db):
    members = [
        {"field": "attributes.notes", "op": "is_empty"},
        {"field": "stakeholders.owner", "op": "has_nobody"},
        {"field": "relations.app_to_secret", "op": "has_none"},
    ]
    rule = await make_rule(client, world, conditions={"mode": "all", "members": members})
    body = rule_body(subject_type="Secret", actions=[{"kind": "stop"}])
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    removed = [i for i in await _updated_items(db) if i["kind"] == "automation.condition_removed"]
    assert removed == [
        {"kind": "automation.condition_removed", "field": label}
        for label in ("Notes", "Owner", "uses")
    ]


async def test_the_update_entry_holds_no_card_name_person_name_or_id(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault Zeta")
    ada = world.users["manager"]
    actions = [
        {
            "kind": "link_relation",
            "relation_type": "app_to_secret",
            "target": {"kind": "card", "card_id": str(secret.id)},
        },
        *stakeholder_actions(ada.id),
    ]
    rule = await make_rule(client, world)
    body = rule_body(actions=actions)
    resp = await client.put(f"{URL}/rules/{rule['id']}", json=body, headers=world.headers["admin"])
    assert resp.status_code == 200, resp.text
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.updated")
        )
    ).scalar_one()
    assert entry.details["items"] == [
        {"kind": "automation.action_added", "action": "link_relation"},
        {"kind": "automation.action_added", "action": "assign_stakeholder"},
        {"kind": "automation.action_removed", "action": "set_field"},
    ]
    text = repr(entry.details["items"])
    for leaked in ("Vault Zeta", ada.display_name, str(secret.id), str(ada.id)):
        assert leaked not in text


# --- holds of a role-granting rule -----------------------------------------------------


async def test_clearing_the_holds_of_a_role_granting_rule_needs_grant_roles(client, world, db):
    assign = stakeholder_actions(world.users["granter"].id)
    rule = await make_rule(client, world, "granter", actions=assign, enabled=True)
    card = await create_card(db, card_type="Application", name="One")
    card_id = str(card.id)
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    url = f"{URL}/rules/{rule['id']}/holds"
    refused = await client.delete(url, headers=world.headers["manager"])
    assert refused.status_code == 422 and refused.json() == ROLE_REFUSED
    assert await repo.held_subject_ids(db, rule["id"]) == {card_id}
    ok = await client.delete(url, headers=world.headers["granter"])
    assert ok.status_code == 200 and ok.json() == {"cleared": 1}


# --- a card id the caller cannot read is never accepted ---------------------------------


def link_to(card_id: str) -> list[dict]:
    return [
        {
            "kind": "link_relation",
            "relation_type": "app_to_secret",
            "target": {"kind": "card", "card_id": card_id},
        }
    ]


CARD_REF_UNKNOWN = {
    "detail": {
        "problems": [{"code": "card_ref_unknown", "path": "actions[0].target", "params": {}}]
    }
}


async def test_a_raw_id_of_a_hidden_card_is_refused_like_an_unknown_one(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)  # the rule already stores that id
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]
    hidden = await draft(client, headers, rule_body(actions=link_to(str(secret.id))), rule["id"])
    unknown = await draft(
        client, headers, rule_body(actions=link_to(str(uuid.uuid4()))), rule["id"]
    )
    assert hidden.status_code == unknown.status_code == 422
    assert hidden.text == unknown.text  # nothing tells a hidden card from a missing one
    assert hidden.json() == CARD_REF_UNKNOWN
    stored = await repo.get_rule(db, rule["id"])
    assert stored["definition"]["actions"][0]["target"]["card_id"] == str(secret.id)


async def test_a_raw_hidden_id_in_a_condition_is_refused(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    await hide_secret_from(db, "manager")
    body = rule_body(
        conditions={
            "mode": "all",
            "members": [{"field": "parent_id", "op": "is", "value": str(secret.id)}],
        }
    )
    resp = await draft(client, world.headers["manager"], body)
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "conditions.members[0].value", "params": {}}
    ]


async def test_a_new_rule_with_a_raw_hidden_id_is_refused(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    await hide_secret_from(db, "manager")
    resp = await draft(client, world.headers["manager"], rule_body(actions=link_to(str(secret.id))))
    assert resp.status_code == 422 and resp.json() == CARD_REF_UNKNOWN


async def test_a_kept_token_cannot_confirm_a_guessed_id(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    await hide_secret_from(db, "manager")
    headers, url = world.headers["manager"], f"{URL}/rules/{rule['id']}"
    detail = (await client.get(url, headers=headers)).json()
    guess = link_to(str(secret.id))[0]
    body = rule_body(conditions=detail["conditions"], actions=[*detail["actions"], guess])
    resp = await draft(client, headers, body, rule["id"])
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "actions[1].target", "params": {}}
    ]


async def test_a_raw_id_the_caller_can_read_is_accepted(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    resp = await client.post(
        f"{URL}/rules",
        json=rule_body(actions=link_to(str(secret.id))),
        headers=world.headers["manager"],
    )
    assert resp.status_code == 201, resp.text


# --- a malformed definition is 422, never 500, never stored ------------------------------

MALFORMED = {
    "member_is_not_an_object": (
        {"mode": "all", "members": ["x"]},
        {"code": "condition_not_object", "path": "conditions.members[0]", "params": {}},
    ),
    "members_is_not_a_list": (
        {"mode": "all", "members": 5},
        {"code": "group_members_not_list", "path": "conditions.members", "params": {}},
    ),
}


def nested(depth: int) -> dict:
    group: dict = {"mode": "all", "members": []}
    for _ in range(depth):
        group = {"mode": "all", "members": [group]}
    return group


@pytest.mark.parametrize("case", sorted(MALFORMED))
async def test_a_malformed_condition_group_is_422(client, world, db, case):
    conditions, problem = MALFORMED[case]
    headers = world.headers["admin"]
    created = await client.post(
        f"{URL}/rules", json=rule_body(conditions=conditions), headers=headers
    )
    assert created.status_code == 422 and created.json()["detail"]["problems"] == [problem]
    rule = await make_rule(client, world)
    put = await client.put(
        f"{URL}/rules/{rule['id']}", json=rule_body(conditions=conditions), headers=headers
    )
    assert put.status_code == 422 and put.json()["detail"]["problems"] == [problem]
    draft = await client.post(
        f"{URL}/rules/test-run", json=rule_body(conditions=conditions), headers=headers
    )
    assert draft.status_code == 422 and draft.json()["detail"]["problems"] == [problem]
    assert len(await repo.list_rules(db)) == 1  # only the valid one made above


async def test_a_deeply_nested_group_is_refused_even_when_the_rule_stays_off(client, world, db):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(conditions=nested(60)), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert {p["code"] for p in resp.json()["detail"]["problems"]} == {"group_too_deep"}
    assert await repo.list_rules(db) == []
    draft = await client.post(
        f"{URL}/rules/test-run",
        json=rule_body(conditions=nested(60)),
        headers=world.headers["admin"],
    )
    assert draft.status_code == 422


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"actions": [{"kind": "stop"}] * 26}, "too_many_actions"),
        (
            {
                "conditions": {
                    "mode": "all",
                    "members": [{"field": "name", "op": "is_empty"}] * 51,
                }
            },
            "too_many_members",
        ),
        (
            {"actions": [{"kind": "set_description", "template": "x" * 4001}]},
            "template_too_long",
        ),
    ],
    ids=["actions", "members", "template"],
)
async def test_a_rule_over_a_cap_is_refused_even_when_paused(client, world, db, changes, code):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(**changes, enabled=False), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert code in {p["code"] for p in resp.json()["detail"]["problems"]}
    assert await repo.list_rules(db) == []


def deep(levels: int):
    value: object = "x"
    for _ in range(levels):
        value = [value]
    return value


def deep_cases(levels: int) -> dict:
    return {
        "action_value": (
            {"actions": [{"kind": "set_field", "field": "notes", "value": deep(levels)}]},
            "actions[0].value",
        ),
        "condition_value": (
            {
                "conditions": {
                    "mode": "all",
                    "members": [{"field": "name", "op": "is", "value": deep(levels)}],
                }
            },
            "conditions.members[0].value",
        ),
        "trigger": (
            {"trigger": {"kind": "card.created", "extra": deep(levels)}},
            "trigger.extra",
        ),
        "options": (
            {"options": {"once_per_subject": True, "reconcile": deep(levels)}},
            "options.reconcile",
        ),
    }


@pytest.mark.parametrize("levels", [4, 120, 700])
@pytest.mark.parametrize("case", sorted(deep_cases(1)))
async def test_a_value_nested_too_deep_is_refused_and_never_stored(client, world, db, case, levels):
    changes, path = deep_cases(levels)[case]
    headers = world.headers["admin"]
    problem = {"code": "value_too_deep", "path": path, "params": {"max": 3}}
    created = await client.post(
        f"{URL}/rules", json=rule_body(**changes, enabled=False), headers=headers
    )
    assert created.status_code == 422, created.text[:200]
    assert problem in created.json()["detail"]["problems"]
    rule = await make_rule(client, world)
    put = await client.put(
        f"{URL}/rules/{rule['id']}", json=rule_body(**changes, enabled=False), headers=headers
    )
    assert put.status_code == 422 and problem in put.json()["detail"]["problems"]
    draft = await client.post(f"{URL}/rules/test-run", json=rule_body(**changes), headers=headers)
    assert draft.status_code == 422 and problem in draft.json()["detail"]["problems"]
    assert len(await repo.list_rules(db)) == 1
    stored = await repo.get_rule(db, rule["id"])
    assert stored["definition"]["actions"][0]["value"] == "seen"
    assert (await client.get(f"{URL}/rules", headers=headers)).status_code == 200


async def test_a_value_nested_three_levels_is_still_accepted(client, world):
    resp = await client.post(
        f"{URL}/rules",
        json=rule_body(actions=[{"kind": "set_field", "field": "notes", "value": deep(3)}]),
        headers=world.headers["admin"],
    )
    assert resp.status_code == 201, resp.text
    assert (await client.get(f"{URL}/rules", headers=world.headers["admin"])).status_code == 200


async def test_a_cron_with_non_ascii_digits_is_invalid_not_a_server_error(client, world):
    resp = await client.post(
        f"{URL}/rules",
        json=rule_body(trigger={"kind": "schedule", "cron": "*/² * * * *"}, enabled=True),
        headers=world.headers["admin"],
    )
    assert resp.status_code == 422, resp.text[:200]
    assert "cron_invalid" in [p["code"] for p in resp.json()["detail"]["problems"]]


NOT_TEXT = [
    ({"trigger": {"kind": {"x": 1}}}, "trigger_invalid", "trigger.kind"),
    ({"trigger": {"kind": "schedule", "cron": {"x": 1}}}, "cron_required", "trigger.cron"),
    (
        {"conditions": {"mode": "all", "members": [{"field": "name", "op": {"x": 1}}]}},
        "condition_operator_invalid",
        "conditions.members[0].op",
    ),
    (
        {"conditions": {"mode": "all", "members": [{"field": ["name"], "op": "is_empty"}]}},
        "condition_field_unknown",
        "conditions.members[0].field",
    ),
    ({"actions": [{"kind": ["x"]}]}, "action_unknown", "actions[0].kind"),
    ({"conditions": {"mode": {"x": 1}, "members": []}}, "group_mode_invalid", "conditions.mode"),
]


@pytest.mark.parametrize(
    ("changes", "code", "path"),
    NOT_TEXT,
    ids=["trigger_kind", "cron", "op", "field", "action_kind", "group_mode"],
)
async def test_a_code_that_is_not_text_is_refused_and_writes_no_entry(
    client, world, db, changes, code, path
):
    headers = world.headers["admin"]
    rule = await make_rule(client, world)
    before = await audit_actions(db)
    put = await client.put(
        f"{URL}/rules/{rule['id']}", json=rule_body(**changes, enabled=False), headers=headers
    )
    assert put.status_code == 422, put.text[:200]
    assert {"code": code, "path": path} in [
        {"code": p["code"], "path": p["path"]} for p in put.json()["detail"]["problems"]
    ]
    assert await audit_actions(db) == before
    stored = await repo.get_rule(db, rule["id"])
    assert stored["definition"]["trigger"] == {"kind": "card.created"}


# --- a token is good only in the role the stored rule holds the card in -------------------


async def condition_only_rule(client, world, secret) -> dict:
    return await make_rule(
        client,
        world,
        conditions={
            "mode": "all",
            "members": [{"field": "parent_id", "op": "is", "value": str(secret.id)}],
        },
    )


@pytest.mark.parametrize(
    "moved",
    [
        {"kind": "set_parent", "target": {"kind": "card", "hidden": "TOKEN"}},
        {
            "kind": "link_relation",
            "relation_type": "app_to_secret",
            "target": {"kind": "card", "hidden": "TOKEN"},
        },
    ],
    ids=["set_parent", "link_relation"],
)
async def test_a_token_moved_from_a_condition_to_an_action_is_refused(client, world, db, moved):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await condition_only_rule(client, world, secret)
    await hide_secret_from(db, "manager")
    headers, url = world.headers["manager"], f"{URL}/rules/{rule['id']}"
    detail = (await client.get(url, headers=headers)).json()
    token = detail["conditions"]["members"][0]["value"].removeprefix("hidden:")
    action = {**moved, "target": {"kind": "card", "hidden": token}}
    resp = await draft(
        client, headers, rule_body(conditions=detail["conditions"], actions=[action]), rule["id"]
    )
    assert resp.status_code == 422 and resp.json() == CARD_REF_UNKNOWN
    stored = await repo.get_rule(db, rule["id"])
    assert stored["definition"]["conditions"]["members"][0]["value"] == str(secret.id)
    assert stored["definition"]["actions"] == rule_body()["actions"]


async def test_a_draft_reordering_actions_that_hold_tokens_is_accepted(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    held = [
        {"kind": "set_parent", "target": {"kind": "card", "card_id": str(secret.id)}},
        link_to(str(secret.id))[0],
    ]
    rule = await make_rule(client, world, actions=held)
    await hide_secret_from(db, "manager")
    headers, url = world.headers["manager"], f"{URL}/rules/{rule['id']}"
    detail = (await client.get(url, headers=headers)).json()
    assert detail["actions"][0]["target"]["hidden"] != detail["actions"][1]["target"]["hidden"]
    swapped = list(reversed(detail["actions"]))
    resp = await draft(
        client, headers, rule_body(conditions=detail["conditions"], actions=swapped), rule["id"]
    )
    assert resp.status_code == 202, resp.text
    await scan_jobs.wait(resp.json()["job_id"])
    stored = await repo.get_rule(db, rule["id"])
    assert [a["kind"] for a in stored["definition"]["actions"]] == ["set_parent", "link_relation"]


# --- ids the caller names: blank, canonical, deleted, change.parent_id ---------------------


async def test_a_blank_card_id_in_a_paused_rule_is_a_problem_not_a_refusal(client, world):
    created = await client.post(
        f"{URL}/rules",
        json=rule_body(
            conditions={
                "mode": "all",
                "members": [{"field": "parent_id", "op": "is", "value": ""}],
            },
            actions=[{"kind": "set_parent", "target": {"kind": "card", "card_id": ""}}],
        ),
        headers=world.headers["manager"],
    )
    assert created.status_code == 201, created.text
    codes = {(p["code"], p["path"]) for p in created.json()["problems"]}
    assert ("card_ref_card_required", "actions[0].target.card_id") in codes
    assert ("condition_value_required", "conditions.members[0].value") in codes


@pytest.mark.parametrize(
    "spelling", [str.upper, lambda s: s.replace("-", "")], ids=["upper", "bare"]
)
async def test_an_accepted_card_id_is_stored_in_its_canonical_form(client, world, db, spelling):
    secret = await create_card(db, card_type="Secret", name="Vault")
    written = spelling(str(secret.id))
    resp = await client.post(
        f"{URL}/rules",
        json=rule_body(
            conditions={
                "mode": "all",
                "members": [{"field": "parent_id", "op": "is", "value": written}],
            },
            actions=link_to(written),
        ),
        headers=world.headers["manager"],
    )
    assert resp.status_code == 201, resp.text
    stored = await repo.get_rule(db, resp.json()["id"])
    assert stored["definition"]["actions"][0]["target"]["card_id"] == str(secret.id)
    assert stored["definition"]["conditions"]["members"][0]["value"] == str(secret.id)


async def test_a_full_access_caller_round_trips_a_rule_that_names_a_deleted_card(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    rule = await hidden_ref_rule(client, world, secret)
    secret_id = str(secret.id)
    await db.delete(secret)
    await db.flush()
    headers, url = world.headers["admin"], f"{URL}/rules/{rule['id']}"
    detail = (await client.get(url, headers=headers)).json()
    assert "hidden" in detail["actions"][0]["target"]
    body = rule_body(conditions=detail["conditions"], actions=detail["actions"])
    resp = await client.put(url, json=body, headers=headers)
    assert resp.status_code == 200, resp.text
    stored = await repo.get_rule(db, rule["id"])
    assert stored["definition"]["actions"][0]["target"]["card_id"] == secret_id
    assert stored["definition"]["conditions"]["members"][0]["value"] == secret_id


async def test_a_raw_hidden_id_in_a_change_condition_is_refused(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    await hide_secret_from(db, "manager")
    body = rule_body(
        trigger={"kind": "card.updated"},
        conditions={
            "mode": "all",
            "members": [{"field": "change.parent_id", "op": "changed_to", "value": str(secret.id)}],
        },
    )
    resp = await draft(client, world.headers["manager"], body)
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "conditions.members[0].value", "params": {}}
    ]


# --- settings write is one transaction and only logs a change ----------------------------


async def test_a_settings_put_that_changes_nothing_writes_no_entry(client, world, db):
    headers = world.headers["manager"]
    body = {"fallback_user_id": None, "max_cards_per_scan": 500}
    assert (await client.put(f"{URL}/settings", json=body, headers=headers)).status_code == 200
    entries = await audit_actions(db)
    assert entries == ["admin.automation.settings_changed"]
    again = await client.put(f"{URL}/settings", json=body, headers=headers)
    assert again.status_code == 200 and again.json()["max_cards_per_scan"] == 500
    assert await audit_actions(db) == entries


# --- the spec shows the bodies a route answers with --------------------------------------


def test_the_spec_documents_the_problem_and_busy_bodies():
    from app.main import app

    paths = app.openapi()["paths"]

    def schema(path: str, method: str, status: str) -> str:
        body = paths[f"/api/v1/automations{path}"][method]["responses"][status]
        return body["content"]["application/json"]["schema"]["$ref"].rsplit("/", 1)[-1]

    for method, path in (
        ("post", "/rules"),
        ("put", "/rules/{rule_id}"),
        ("post", "/rules/{rule_id}/enabled"),
        ("post", "/rules/test-run"),
        ("post", "/rules/{rule_id}/test-run"),
        ("post", "/rules/{rule_id}/run"),
        ("delete", "/rules/{rule_id}/holds"),
    ):
        assert schema(path, method, "422") == "ProblemsDetail", (method, path)
    run = paths["/api/v1/automations/rules/{rule_id}/run"]["post"]["responses"]["409"]
    assert run["content"]["application/json"]["schema"]["anyOf"] == [
        {"$ref": "#/components/schemas/JobBusyDetail"},
        {"$ref": "#/components/schemas/RulePausedDetail"},
    ]
    paused = app.openapi()["components"]["schemas"]["RulePausedDetail"]
    assert paused["properties"]["detail"]["$ref"].endswith("/RulePausedBody")
    for path in ("/rules/test-run", "/rules/{rule_id}/test-run"):
        assert schema(path, "post", "409") == "JobBusyDetail", path


# --- a caller whose read scope does not cover every card ----------------------------

SCOPE_REFUSED = {
    "detail": {"problems": [{"code": "read_scope_restricted", "path": "", "params": {}}]}
}


async def hide_web_applications_from(db, role_key: str) -> None:
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.role_permissions = {role_key: {"inventory.view": {"value": False, "subtypes": ["web"]}}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()


async def test_a_restricted_caller_cannot_save_a_rule(client, world, db):
    stored = await make_rule(client, world, "admin", name="Kept")
    await hide_secret_from(db, "manager")
    created = await client.post(
        f"{URL}/rules", json=rule_body(name="New"), headers=world.headers["manager"]
    )
    assert created.status_code == 422 and created.json() == SCOPE_REFUSED
    assert [r["name"] for r in await repo.list_rules(db)] == ["Kept"]

    changed = await client.put(
        f"{URL}/rules/{stored['id']}",
        json=rule_body(name="Changed", actions=[]),
        headers=world.headers["manager"],
    )
    assert changed.status_code == 422 and changed.json() == SCOPE_REFUSED
    assert (await repo.get_rule(db, uuid.UUID(stored["id"])))["name"] == "Kept"


async def test_a_restricted_caller_cannot_switch_a_rule_on(client, world, db):
    rule = await make_rule(client, world, "admin")
    await hide_secret_from(db, "manager")
    resp = await client.post(
        f"{URL}/rules/{rule['id']}/enabled",
        json={"enabled": True},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED
    assert (await repo.get_rule(db, uuid.UUID(rule["id"])))["enabled"] is False


async def test_a_restricted_caller_may_still_switch_off_delete_and_test_run(client, world, db):
    rule = await make_rule(client, world, "admin", enabled=True)
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]
    off = await client.post(
        f"{URL}/rules/{rule['id']}/enabled", json={"enabled": False}, headers=headers
    )
    assert off.status_code == 200 and off.json()["enabled"] is False
    draft = await client.post(f"{URL}/rules/test-run", json=rule_body(), headers=headers)
    assert draft.json() != SCOPE_REFUSED
    gone = await client.delete(f"{URL}/rules/{rule['id']}", headers=headers)
    assert gone.status_code == 204


async def test_a_subtype_deny_restricts_the_caller_too(client, world, db):
    await hide_web_applications_from(db, "manager")
    resp = await client.post(f"{URL}/rules", json=rule_body(), headers=world.headers["manager"])
    assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED


async def test_a_restricted_caller_is_refused_before_the_rules_own_problems(client, world, db):
    await hide_secret_from(db, "manager")
    resp = await client.post(
        f"{URL}/rules", json=rule_body(actions=[], enabled=True), headers=world.headers["manager"]
    )
    assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED


async def test_the_same_role_without_the_deny_saves_and_switches_on(client, world, db):
    made = await client.post(f"{URL}/rules", json=rule_body(), headers=world.headers["manager"])
    assert made.status_code == 201
    on = await client.post(
        f"{URL}/rules/{made.json()['id']}/enabled",
        json={"enabled": True},
        headers=world.headers["manager"],
    )
    assert on.status_code == 200 and on.json()["enabled"] is True


# --- cost fields in a rule need the caller's cost permissions ---------------------------

COST_FIELD = "costTotalAnnual"
COST_ROW = {"field": f"attributes.{COST_FIELD}", "op": "gt", "value": 40000}


def cost_refused(path: str, *codes: str) -> dict:
    return {"detail": {"problems": [{"code": c, "path": path, "params": {}} for c in codes]}}


def cost_conditions(*members) -> dict:
    return {"mode": "all", "members": list(members or [COST_ROW])}


async def cost_caller(db, name: str, *permissions: str) -> dict:
    """A manager (inventory.view, automations.manage) who also holds ``permissions``."""
    await create_role(
        db,
        key=name,
        label=name,
        permissions={
            "automations.view": True,
            "automations.manage": True,
            "inventory.view": True,
            **{p: True for p in permissions},
        },
        is_system=False,
    )
    return auth_headers(await create_user(db, role=name, display_name=name))


async def test_a_cost_condition_needs_costs_view_on_every_way_in(client, world, db):
    stored = await make_rule(client, world, "admin", conditions=cost_conditions())
    headers = await cost_caller(db, "nocost")
    refused = cost_refused("conditions.members[0]", "cost_view_required")
    body = rule_body(conditions=cost_conditions())

    created = await client.post(f"{URL}/rules", json=body, headers=headers)
    assert created.status_code == 422 and created.json() == refused
    assert len(await repo.list_rules(db)) == 1

    updated = await client.put(f"{URL}/rules/{stored['id']}", json=body, headers=headers)
    assert updated.status_code == 422 and updated.json() == refused

    on = await client.post(
        f"{URL}/rules/{stored['id']}/enabled", json={"enabled": True}, headers=headers
    )
    assert on.status_code == 422 and on.json() == refused
    assert (await repo.get_rule(db, uuid.UUID(stored["id"])))["enabled"] is False

    draft_run = await draft(client, headers, body)
    assert draft_run.status_code == 422 and draft_run.json() == refused
    saved_run = await client.post(f"{URL}/rules/{stored['id']}/test-run", headers=headers)
    assert saved_run.status_code == 422 and saved_run.json() == refused


async def test_run_now_of_a_cost_rule_needs_costs_view_and_starts_no_job(client, world, db):
    stored = await make_rule(client, world, "admin", conditions=cost_conditions(), enabled=True)
    headers = await cost_caller(db, "nocost")
    run = await client.post(f"{URL}/rules/{stored['id']}/run", json={}, headers=headers)
    assert run.status_code == 422
    assert run.json() == cost_refused("conditions.members[0]", "cost_view_required")
    assert jobs.registry.running() == []


async def test_a_nested_and_a_change_cost_condition_are_refused_at_their_path(client, world, db):
    headers = await cost_caller(db, "nocost")
    nested = {
        "mode": "all",
        "members": [
            {"field": "name", "op": "contains", "value": "x"},
            {"mode": "any", "members": [COST_ROW]},
        ],
    }
    resp = await client.post(f"{URL}/rules", json=rule_body(conditions=nested), headers=headers)
    assert resp.json() == cost_refused("conditions.members[1].members[0]", "cost_view_required")

    change = cost_conditions(
        {"field": f"change.attributes.{COST_FIELD}", "op": "increased_above", "value": 1}
    )
    resp = await client.post(
        f"{URL}/rules",
        json=rule_body(trigger={"kind": "card.updated"}, conditions=change),
        headers=headers,
    )
    assert resp.json() == cost_refused("conditions.members[0]", "cost_view_required")


async def test_a_cost_write_needs_costs_edit_beside_costs_view(client, world, db):
    view = await cost_caller(db, "viewer_of_cost", "costs.view")
    ok = await client.post(
        f"{URL}/rules", json=rule_body(conditions=cost_conditions()), headers=view
    )
    assert ok.status_code == 201
    for action in (
        {"kind": "set_field", "field": COST_FIELD, "value": 5},
        {"kind": "clear_field", "field": COST_FIELD},
    ):
        resp = await client.post(f"{URL}/rules", json=rule_body(actions=[action]), headers=view)
        assert resp.status_code == 422
        assert resp.json() == cost_refused("actions[0]", "cost_edit_required")
        run = await draft(client, view, rule_body(actions=[action]))
        assert run.status_code == 422 and run.json() == cost_refused(
            "actions[0]", "cost_edit_required"
        )


async def test_a_caller_with_both_cost_permissions_saves_and_runs_a_cost_rule(client, world, db):
    both = await cost_caller(db, "coster", "costs.view", "costs.edit")
    body = rule_body(
        conditions=cost_conditions(),
        actions=[{"kind": "set_field", "field": COST_FIELD, "value": 5}],
    )
    created = await client.post(f"{URL}/rules", json=body, headers=both)
    assert created.status_code == 201
    rule_id = created.json()["id"]
    on = await client.post(f"{URL}/rules/{rule_id}/enabled", json={"enabled": True}, headers=both)
    assert on.status_code == 200
    for start in (
        lambda: draft(client, both, body),
        lambda: client.post(f"{URL}/rules/{rule_id}/test-run", headers=both),
        lambda: client.post(f"{URL}/rules/{rule_id}/run", json={}, headers=both),
    ):
        started = await start()
        assert started.status_code == 202
        await scan_jobs.wait(started.json()["job_id"])


async def test_a_caller_without_costs_view_still_reads_switches_off_and_deletes(client, world, db):
    stored = await make_rule(client, world, "admin", conditions=cost_conditions(), enabled=True)
    headers = await cost_caller(db, "nocost")
    got = await client.get(f"{URL}/rules/{stored['id']}", headers=headers)
    assert got.status_code == 200 and got.json()["conditions"] == cost_conditions()
    listed = await client.get(f"{URL}/rules", headers=headers)
    assert listed.status_code == 200 and len(listed.json()) == 1
    off = await client.post(
        f"{URL}/rules/{stored['id']}/enabled", json={"enabled": False}, headers=headers
    )
    assert off.status_code == 200 and off.json()["enabled"] is False
    gone = await client.delete(f"{URL}/rules/{stored['id']}", headers=headers)
    assert gone.status_code == 204


async def test_a_field_that_is_no_cost_is_never_refused_without_costs_view(client, world, db):
    headers = await cost_caller(db, "nocost")
    body = rule_body(
        conditions=cost_conditions({"field": "attributes.users", "op": "gt", "value": 1})
    )
    assert (await client.post(f"{URL}/rules", json=body, headers=headers)).status_code == 201
    assert (await draft(client, headers, body)).status_code == 202


async def test_the_cost_gate_comes_after_roles_and_before_the_rules_own_problems(client, world, db):
    headers = await cost_caller(db, "nocost")
    assign = stakeholder_actions(world.users["manager"].id)
    both = rule_body(conditions=cost_conditions(), actions=assign)
    resp = await client.post(f"{URL}/rules", json=both, headers=headers)
    assert resp.json() == ROLE_REFUSED
    broken = rule_body(
        conditions=cost_conditions(), actions=[{"kind": "set_field", "field": "nope", "value": 1}]
    )
    resp = await client.post(f"{URL}/rules", json=broken, headers=headers)
    assert resp.json() == cost_refused("conditions.members[0]", "cost_view_required")


# --- size bounds --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "code", "path"),
    [
        (
            {"actions": [{"kind": "set_field", "field": "notes", "value": "x" * 5000}]},
            "template_too_long",
            "actions[0].value",
        ),
        (
            {
                "conditions": cost_conditions(
                    {"field": "name", "op": "is_one_of", "value": ["a"] * 51}
                )
            },
            "too_many_members",
            "conditions.members[0].value",
        ),
        (
            {"trigger": {"kind": "card.created", **{f"k{i}": 1 for i in range(9)}}},
            "trigger_invalid",
            "trigger",
        ),
    ],
    ids=["text", "list", "trigger"],
)
async def test_an_oversized_value_is_refused_even_while_the_rule_stays_off(
    client, world, db, changes, code, path
):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(**changes), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert [(p["code"], p["path"]) for p in resp.json()["detail"]["problems"]] == [(code, path)]
    assert await repo.list_rules(db) == []


# --- settings and holds need a read scope over every card -------------------------------


async def stored_settings(client, world) -> dict:
    return (await client.get(f"{URL}/settings", headers=world.headers["admin"])).json()


async def test_a_restricted_caller_cannot_change_the_settings(client, world, db):
    before = await stored_settings(client, world)
    await hide_secret_from(db, "manager")
    me = (await client.get("/api/v1/auth/me", headers=world.headers["manager"])).json()["id"]
    entries = len(await audit_actions(db))
    for fallback in (me, str(uuid.uuid4()), None):
        resp = await client.put(
            f"{URL}/settings",
            json={"fallback_user_id": fallback, "max_cards_per_scan": 500},
            headers=world.headers["manager"],
        )
        assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED
    assert await stored_settings(client, world) == before
    assert len(await audit_actions(db)) == entries
    assert (
        await client.get(f"{URL}/settings", headers=world.headers["manager"])
    ).status_code == 200


async def test_a_subtype_deny_restricts_the_settings_too(client, world, db):
    await hide_web_applications_from(db, "manager")
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": None, "max_cards_per_scan": 500},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED


async def test_a_caller_who_reads_every_card_still_changes_the_settings(client, world):
    resp = await client.put(
        f"{URL}/settings",
        json={"fallback_user_id": None, "max_cards_per_scan": 500},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 200 and resp.json()["max_cards_per_scan"] == 500


async def test_a_restricted_caller_cannot_clear_holds(client, world, db):
    rule = await make_rule(client, world)
    for name in ("one", "two"):
        card = await create_card(db, card_type="Application", name=name)
        await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    await hide_secret_from(db, "manager")
    entries = len(await audit_actions(db))
    resp = await client.delete(f"{URL}/rules/{rule['id']}/holds", headers=world.headers["manager"])
    assert resp.status_code == 422 and resp.json() == SCOPE_REFUSED
    assert len(await repo.held_subject_ids(db, rule["id"])) == 2
    assert len(await audit_actions(db)) == entries


async def test_a_restricted_caller_clearing_holds_of_an_unknown_rule_is_404(client, world, db):
    await hide_secret_from(db, "manager")
    resp = await client.delete(
        f"{URL}/rules/{uuid.uuid4()}/holds", headers=world.headers["manager"]
    )
    assert resp.status_code == 404


# --- keys: a member and an action take a few, short ones ----------------------------------


@pytest.mark.parametrize(
    ("changes", "code", "path"),
    [
        (
            {
                "conditions": {
                    "mode": "all",
                    "members": [{"field": "name", "op": "eq", "value": "a", "x" * 5000: 1}],
                }
            },
            "condition_not_object",
            "conditions.members[0]",
        ),
        (
            {
                "actions": [
                    {"kind": "set_field", "field": "notes", "value": "x"}
                    | {f"k{i}": 1 for i in range(5000)}
                ]
            },
            "action_not_object",
            "actions[0]",
        ),
    ],
    ids=["member", "action"],
)
async def test_a_member_or_action_with_too_many_keys_is_refused_and_stores_nothing(
    client, world, db, changes, code, path
):
    resp = await client.post(
        f"{URL}/rules", json=rule_body(**changes), headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert [(p["code"], p["path"]) for p in resp.json()["detail"]["problems"]] == [(code, path)]
    assert await repo.list_rules(db) == []


# --- templates ------------------------------------------------------------------------


@pytest.fixture
async def seeded(db, rule_sessions):
    """The shipped metamodel, the one the templates are written for."""
    await create_role(db, key="admin", label="Admin")
    for key, permissions in {
        "viewer_only": {"automations.view": True},
        "manager": {
            "automations.view": True,
            "automations.manage": True,
            "inventory.view": True,
            "costs.view": True,
            "costs.edit": True,
        },
        "no_costs": {
            "automations.view": True,
            "automations.manage": True,
            "inventory.view": True,
        },
        "nobody": {"inventory.view": True},
    }.items():
        await create_role(db, key=key, label=key, permissions=permissions, is_system=False)
    await seed.seed_metamodel(db)
    subjects.invalidate_snapshot()
    users = {
        role: await create_user(db, role=role, display_name=role.title())
        for role in ("admin", "viewer_only", "manager", "no_costs", "nobody")
    }
    return {role: auth_headers(user) for role, user in users.items()}


async def use(client, headers, key="eol-within-180-days", **changes):
    body = {"name": "Mine", "description": "D", "texts": {}, **changes}
    return await client.post(f"{URL}/templates/{key}/use", json=body, headers=headers)


async def test_templates_are_listed_with_their_texts(client, seeded):
    resp = await client.get(f"{URL}/templates", headers=seeded["viewer_only"])
    assert resp.status_code == 200
    listed = {t["key"]: t for t in resp.json()}
    assert len(listed) == 11
    assert all(t["usable"] for t in listed.values()), listed
    hook = listed.pop("new-provider-webhook")
    assert [p["code"] for p in hook["problems"]] == ["webhook_host_not_allowed"]
    assert all(t["problems"] == [] for t in listed.values()), listed
    eol = listed["eol-within-180-days"]
    assert (eol["category"], eol["subject_type"]) == ("lifecycle", "Application")
    assert set(eol) == {
        "key",
        "category",
        "name",
        "description",
        "definition",
        "subject_type",
        "texts",
        "usable",
        "problems",
    }
    assert set(eol["definition"]) == {"trigger", "conditions", "actions", "options"}
    assert eol["texts"] == {
        "actions.0.description_template": eol["definition"]["actions"][0]["description_template"]
    }


async def test_listing_templates_needs_the_view_permission(client, seeded):
    assert (await client.get(f"{URL}/templates", headers=seeded["nobody"])).status_code == 403


async def test_a_template_whose_role_was_removed_is_not_usable_and_says_why(client, seeded, db):
    await db.execute(
        delete(StakeholderRoleDefinition).where(
            StakeholderRoleDefinition.card_type_key == "Application",
            StakeholderRoleDefinition.key == "technicalApplicationOwner",
        )
    )
    subjects.invalidate_snapshot()
    listed = (await client.get(f"{URL}/templates", headers=seeded["admin"])).json()
    eol = next(t for t in listed if t["key"] == "eol-within-180-days")
    assert eol["usable"] is False
    assert [p["code"] for p in eol["problems"]] == ["role_unknown"]
    refused = await use(client, seeded["admin"])
    assert refused.status_code == 422
    assert refused.json()["detail"]["problems"] == eol["problems"]
    assert await repo.list_rules(db) == []


async def test_using_a_template_saves_a_paused_rule_with_the_sent_texts(client, seeded, db):
    text = "Pianifica il successore di {{card.name}}"
    resp = await use(client, seeded["manager"], texts={"actions.0.description_template": text})
    assert resp.status_code == 201, resp.text
    rule = resp.json()
    assert (rule["name"], rule["description"], rule["enabled"]) == ("Mine", "D", False)
    assert rule["template_key"] == "eol-within-180-days"
    assert rule["actions"][0]["description_template"] == text
    assert rule["problems"] == []
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.created")
        )
    ).scalar_one()
    assert entry.details["context"] == {
        "card_type": "Application",
        "template": "End of life within 180 days",
    }


async def test_using_a_template_needs_manage(client, seeded, db):
    assert (await use(client, seeded["viewer_only"])).status_code == 403
    assert await repo.list_rules(db) == []


async def test_using_an_unknown_template_is_404(client, seeded):
    assert (await use(client, seeded["admin"], key="nope")).status_code == 404


async def test_using_a_template_with_an_unknown_slot_is_422(client, seeded, db):
    resp = await use(client, seeded["admin"], texts={"actions.0.category": "x"})
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {
            "code": "action_value_invalid",
            "path": "texts.actions.0.category",
            "params": {"field": "actions.0.category"},
        }
    ]
    assert await repo.list_rules(db) == []


async def test_using_a_template_with_a_blank_required_text_saves_nothing(client, seeded, db):
    resp = await use(client, seeded["admin"], texts={"actions.0.description_template": ""})
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "action_param_required"
    assert await repo.list_rules(db) == []


async def test_a_template_is_refused_to_a_restricted_reader_as_a_rule_is(client, seeded, db):
    ct = (await db.execute(select(CardType).where(CardType.key == "Provider"))).scalar_one()
    ct.role_permissions = {"manager": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    resp = await use(client, seeded["manager"])
    assert resp.status_code == 422
    assert [p["code"] for p in resp.json()["detail"]["problems"]] == ["read_scope_restricted"]
    assert await repo.list_rules(db) == []


async def test_a_template_with_a_cost_condition_needs_cost_access(client, seeded, db):
    resp = await use(client, seeded["no_costs"], key="unowned-cost-centre")
    assert resp.status_code == 422
    assert [p["code"] for p in resp.json()["detail"]["problems"]] == ["cost_view_required"]
    assert await repo.list_rules(db) == []


async def test_editing_a_rule_keeps_its_template_key(client, seeded, db):
    rule = (await use(client, seeded["admin"])).json()
    body = {k: rule[k] for k in ("subject_type", "trigger", "conditions", "actions", "options")}
    resp = await client.put(
        f"{URL}/rules/{rule['id']}", json={**body, "name": "Edited"}, headers=seeded["admin"]
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["template_key"] == "eol-within-180-days"


# --- the grouping window ------------------------------------------------------------


async def test_settings_hold_the_grouping_window_and_log_its_change(client, world, db):
    headers = world.headers["manager"]
    assert (await stored_settings(client, world))["notify_window_minutes"] == 15
    body = {"fallback_user_id": None, "max_cards_per_scan": 2000}
    resp = await client.put(
        f"{URL}/settings", json={**body, "notify_window_minutes": 0}, headers=headers
    )
    assert resp.status_code == 200 and resp.json()["notify_window_minutes"] == 0
    assert (await stored_settings(client, world))["notify_window_minutes"] == 0
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.settings_changed")
        )
    ).scalar_one()
    assert entry.details["changes"] == {"notify_window_minutes": {"old": 15, "new": 0}}
    # a body without it keeps it
    kept = await client.put(f"{URL}/settings", json=body, headers=headers)
    assert kept.json()["notify_window_minutes"] == 0


@pytest.mark.parametrize("window", [-1, 1441])
async def test_settings_refuse_a_window_out_of_range(client, world, window):
    resp = await client.put(
        f"{URL}/settings",
        json={
            "fallback_user_id": None,
            "max_cards_per_scan": 2000,
            "notify_window_minutes": window,
        },
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422


# --- characters the database or the response cannot hold ----------------------------

_USE = "templates/eol-within-180-days/use"
_SLOT = "actions.0.description_template"


def _bad_bodies(bad: str) -> list[tuple[str, dict]]:
    use_body = {"name": "Mine", "description": "D", "texts": {}}
    person = {
        "kind": "notify",
        "title_template": "t",
        "message_template": "m",
        "recipients": [{"kind": "user", "user_id": bad}],
    }
    return [
        (_USE, {**use_body, "name": bad}),
        (_USE, {**use_body, "description": bad}),
        (_USE, {**use_body, "texts": {_SLOT: bad}}),
        (_USE, {**use_body, "texts": {bad: "x"}}),
        ("rules", rule_body(name=bad)),
        ("rules", rule_body(description=bad)),
        ("rules", rule_body(actions=[person])),
        ("rules/test-run", rule_body(name=bad)),
    ]


@pytest.mark.parametrize("bad", ["a\x00b", "a\ud800b"], ids=["nul", "surrogate"])
async def test_an_unstorable_character_is_a_422(client, seeded, db, bad):
    for path, body in _bad_bodies(bad):
        # ``json=`` cannot carry a lone surrogate; the escaped text can.
        resp = await client.post(
            f"{URL}/{path}",
            content=json.dumps(body),
            headers={**seeded["admin"], "content-type": "application/json"},
        )
        assert resp.status_code == 422, (path, body, resp.text)
    assert await repo.list_rules(db) == []


@pytest.mark.parametrize("name", ["max_cards_per_scan", "notify_window_minutes"])
async def test_settings_refuse_a_boolean_number(client, world, name):
    body = {"fallback_user_id": None, "max_cards_per_scan": 2000, name: True}
    resp = await client.put(f"{URL}/settings", json=body, headers=world.headers["manager"])
    assert resp.status_code == 422, resp.text


SURVEY_RULE = {
    "trigger": {"kind": "schedule", "cron": "0 3 * * *"},
    "actions": [
        {
            "kind": "send_survey",
            "name_template": "Check {{today}}",
            "roles": ["owner"],
            "fields": [{"key": "notes", "action": "confirm"}],
        }
    ],
}


async def test_a_survey_rule_is_created_by_a_manager_only(client, world):
    body = rule_body(**SURVEY_RULE, enabled=True)
    made = await client.post("/api/v1/automations/rules", json=body, headers=world.headers["admin"])
    assert made.status_code == 201
    denied = await client.post(
        "/api/v1/automations/rules", json=body, headers=world.headers["viewer"]
    )
    assert denied.status_code == 403


async def test_a_survey_rule_scheduled_more_than_once_a_day_is_refused(client, world, db):
    trigger = {"kind": "schedule", "cron": "* * * * *"}
    body = rule_body(**{**SURVEY_RULE, "trigger": trigger}, enabled=True)
    refused = await client.post(
        "/api/v1/automations/rules", json=body, headers=world.headers["admin"]
    )
    assert refused.status_code == 422, refused.text
    assert [(p["code"], p["path"]) for p in refused.json()["detail"]["problems"]] == [
        ("survey_schedule_too_often", "trigger.cron")
    ]
    assert await repo.list_rules(db) == []


async def test_a_survey_rule_asking_for_a_cost_field_cannot_be_enabled(client, world):
    action = {**SURVEY_RULE["actions"][0], "fields": [{"key": COST_FIELD, "action": "confirm"}]}
    body = rule_body(**{**SURVEY_RULE, "actions": [action]}, enabled=True)
    refused = await client.post(
        "/api/v1/automations/rules", json=body, headers=world.headers["admin"]
    )
    assert refused.status_code == 422
    assert [(p["code"], p["path"]) for p in refused.json()["detail"]["problems"]] == [
        ("survey_field_is_cost", "actions[0].fields[0]")
    ]


# --- rules about surveys -------------------------------------------------------

ABOUT_SURVEYS = {
    "name": "Chase",
    "subject_type": "__surveys__",
    "trigger": {"kind": "schedule", "cron": "0 8 * * 1"},
    "actions": [{"kind": "remind_survey", "title_template": "{{count}} waiting"}],
}
NO_SURVEYS = [("survey_permission_required", "subject_type")]


def _problems(resp) -> list[tuple[str, str]]:
    assert resp.status_code == 422, resp.text
    return [(p["code"], p["path"]) for p in resp.json()["detail"]["problems"]]


async def _restricted_survey_manager(db):
    await create_role(
        db,
        key="surveyor",
        label="S",
        permissions={
            "automations.view": True,
            "automations.manage": True,
            "inventory.view": True,
            "surveys.manage": True,
        },
        is_system=False,
    )
    user = await create_user(db, role="surveyor", display_name="Sam")
    await hide_secret_from(db, "surveyor")
    return auth_headers(user)


async def test_the_survey_vocabulary(client, world):
    url, params = f"{URL}/vocabulary", {"type": "__surveys__"}
    ok = await client.get(url, params=params, headers=world.headers["viewer"])
    assert ok.status_code == 200 and ok.json()["triggers"] == ["schedule"]
    denied = await client.get(url, params=params, headers=world.headers["nobody"])
    assert denied.status_code == 403
    unknown = await client.get(url, params={"type": "Nope"}, headers=world.headers["viewer"])
    assert unknown.status_code == 404


async def test_saving_and_switching_on_a_survey_rule(client, world, db):
    body = rule_body(**ABOUT_SURVEYS, enabled=True)
    for who, status in (("viewer", 403), ("manager", 422)):
        resp = await client.post(f"{URL}/rules", json=body, headers=world.headers[who])
        assert resp.status_code == status, resp.text
    assert _problems(resp) == NO_SURVEYS
    restricted = await _restricted_survey_manager(db)
    resp = await client.post(f"{URL}/rules", json=body, headers=restricted)
    assert _problems(resp) == [("read_scope_restricted", "")]

    rule = await make_rule(client, world, **ABOUT_SURVEYS)
    assert rule["options"] == {"once_per_subject": False, "reconcile": False}
    url = f"{URL}/rules/{rule['id']}"
    put = await client.put(url, json=body, headers=world.headers["manager"])
    assert _problems(put) == NO_SURVEYS
    on = {"enabled": True}
    for who, status in (("viewer", 403), ("manager", 422), ("admin", 200)):
        resp = await client.post(f"{url}/enabled", json=on, headers=world.headers[who])
        assert resp.status_code == status, resp.text
    off = await client.post(
        f"{url}/enabled", json={"enabled": False}, headers=world.headers["manager"]
    )
    assert off.status_code == 200 and off.json()["enabled"] is False
    logged = await db.execute(
        select(AuditLogEntry.details).where(AuditLogEntry.action == "admin.automation.created")
    )
    assert [d["context"]["card_type"] for d in logged.scalars()] == ["Surveys"]


async def test_running_a_survey_rule_needs_surveys_manage(client, world, db):
    rule = await make_rule(client, world, **ABOUT_SURVEYS, enabled=True)
    restricted = await _restricted_survey_manager(db)
    draft_body = rule_body(**ABOUT_SURVEYS)
    calls = [
        (f"{URL}/rules/{rule['id']}/run", None),
        (f"{URL}/rules/{rule['id']}/test-run", None),
        (f"{URL}/rules/test-run", draft_body),
    ]
    for url, body in calls:
        denied = await client.post(url, json=body, headers=world.headers["viewer"])
        assert denied.status_code == 403
        plain = await client.post(url, json=body, headers=world.headers["manager"])
        assert _problems(plain) == NO_SURVEYS
        narrow = await client.post(url, json=body, headers=restricted)
        assert _problems(narrow) == [("read_scope_restricted", "")]
        ok = await client.post(url, json=body, headers=world.headers["admin"])
        assert ok.status_code == 202, ok.text
        await scan_jobs.wait(ok.json()["job_id"])


async def test_survey_rows_need_surveys_manage(client, world, db):
    about = await make_rule(client, world, **ABOUT_SURVEYS)
    cards = await make_rule(client, world, name="Cards")

    async def delivery(rule, kind, code, subject_type):
        await repo.record_delivery_run(
            db,
            rule_id=rule["id"],
            execution_id=uuid.uuid4(),
            trigger_kind=kind,
            state="failed",
            summary={"code": code},
            subject_type=subject_type,
        )

    await repo.open_run(
        db,
        rule_id=about["id"],
        execution_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        subject_type="__surveys__",
        subject_name="Q4 secret survey",
        trigger_kind="schedule",
    )
    await delivery(about, "survey_reminder", "nobody_to_remind", "__surveys__")
    await delivery(about, "summary", "survey_summary_sent", "__surveys__")
    await delivery(cards, "survey", "survey_sent", None)

    admin = world.headers["admin"]
    all_rows = (await client.get(f"{URL}/runs", headers=admin)).json()
    assert len(all_rows) == 4
    for who in ("manager", "viewer"):
        headers = world.headers[who]
        listing = await client.get(f"{URL}/runs", headers=headers)
        assert [r["trigger_kind"] for r in listing.json()] == ["survey"]
        assert "Q4 secret survey" not in listing.text
        for row in all_rows:
            one = await client.get(f"{URL}/runs/{row['id']}", headers=headers)
            assert one.status_code == (200 if row["trigger_kind"] == "survey" else 404)
        overview = (await client.get(f"{URL}/overview", headers=headers)).json()
        assert (overview["executions_30d"], overview["failed_30d"]) == (1, 1)
    overview = (await client.get(f"{URL}/overview", headers=admin)).json()
    assert (overview["executions_30d"], overview["failed_30d"]) == (4, 3)


async def test_sending_a_survey_needs_surveys_manage(client, world):
    actions = [*rule_body()["actions"][:1], *SURVEY_RULE["actions"]]
    body = rule_body(**{**SURVEY_RULE, "actions": actions}, enabled=True)
    needed = [("survey_permission_required", "actions[1].kind")]
    manager = world.headers["manager"]
    assert _problems(await client.post(f"{URL}/rules", json=body, headers=manager)) == needed
    made = await client.post(f"{URL}/rules", json=body, headers=world.headers["admin"])
    assert made.status_code == 201, made.text
    url = f"{URL}/rules/{made.json()['id']}"
    for path, payload in (
        (f"{url}/enabled", {"enabled": True}),
        (f"{url}/run", None),
        (f"{url}/test-run", None),
        (f"{URL}/rules/test-run", body),
    ):
        assert _problems(await client.post(path, json=payload, headers=manager)) == needed


@pytest.mark.parametrize(
    ("shape", "path"), [(SURVEY_RULE, "actions[0].kind"), (ABOUT_SURVEYS, "subject_type")]
)
async def test_clearing_the_holds_of_a_survey_rule_needs_surveys_manage(
    client, world, db, shape, path
):
    rule = await make_rule(client, world, **shape, enabled=True)
    card = await create_card(db, card_type="Application", name="One")
    card_id = str(card.id)
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    url = f"{URL}/rules/{rule['id']}/holds"
    refused = await client.delete(url, headers=world.headers["manager"])
    assert _problems(refused) == [("survey_permission_required", path)]
    assert await repo.held_subject_ids(db, rule["id"]) == {card_id}
    ok = await client.delete(url, headers=world.headers["admin"])
    assert ok.status_code == 200 and ok.json() == {"cleared": 1}


SURVEY_TEMPLATES = ["quarterly-data-refresh", "survey-reminder"]


@pytest.mark.parametrize("key", SURVEY_TEMPLATES)
async def test_using_a_survey_template(client, seeded, key):
    denied = await use(client, seeded["viewer_only"], key)
    assert denied.status_code == 403
    made = await use(client, seeded["admin"], key)
    assert made.status_code == 201, made.text
    assert (made.json()["enabled"], made.json()["template_key"]) == (False, key)


@pytest.mark.parametrize(
    ("key", "path"),
    [("quarterly-data-refresh", "actions[0].kind"), ("survey-reminder", "subject_type")],
)
async def test_a_survey_template_needs_surveys_manage(client, seeded, key, path):
    refused = await use(client, seeded["manager"], key)
    assert _problems(refused) == [("survey_permission_required", path)]


# --- webhooks: allowed hosts --------------------------------------------------------------


async def put_hosts(client, world, hosts, who="admin", **extra):
    body = {"fallback_user_id": None, "max_cards_per_scan": 500, **extra}
    if hosts is not None:
        body["webhook_allow_hosts"] = hosts
    return await client.put(f"{URL}/settings", json=body, headers=world.headers[who])


async def test_settings_save_hosts_normalised_keep_them_on_null_and_empty_them(client, world):
    saved = await put_hosts(client, world, ["Hooks.Example.com.", "hooks.example.com", "b.test"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["webhook_allow_hosts"] == ["hooks.example.com", "b.test"]
    for kept in (await put_hosts(client, world, None), await stored_settings(client, world)):
        body = kept if isinstance(kept, dict) else kept.json()
        assert body["webhook_allow_hosts"] == ["hooks.example.com", "b.test"]
    null = await client.put(
        f"{URL}/settings",
        json={"max_cards_per_scan": 500, "webhook_allow_hosts": None},
        headers=world.headers["admin"],
    )
    assert null.json()["webhook_allow_hosts"] == ["hooks.example.com", "b.test"]
    assert (await put_hosts(client, world, [])).json()["webhook_allow_hosts"] == []


async def test_settings_refuse_an_address_at_its_index(client, world, db):
    resp = await put_hosts(client, world, ["a.example", "https://b.example/x"])
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "webhook_host_invalid", "path": "webhook_allow_hosts[1]", "params": {}}
    ]
    assert (await stored_settings(client, world))["webhook_allow_hosts"] == []
    assert await audit_actions(db) == []


async def test_settings_report_a_bad_host_before_a_bad_fallback_person(client, world):
    resp = await put_hosts(client, world, ["10.0.0.1"], fallback_user_id=str(uuid.uuid4()))
    assert resp.status_code == 422
    assert [p["code"] for p in resp.json()["detail"]["problems"]] == ["webhook_host_invalid"]


async def test_settings_refuse_too_many_hosts(client, world):
    resp = await put_hosts(client, world, [f"h{i}.example" for i in range(51)])
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "webhook_too_many_hosts", "path": "webhook_allow_hosts", "params": {"max": 50}}
    ]


async def test_a_host_change_is_in_the_settings_entry(client, world, db):
    await put_hosts(client, world, ["a.example"])
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.settings_changed")
        )
    ).scalar_one()
    assert entry.details["changes"]["webhook_allow_hosts"] == {"old": [], "new": ["a.example"]}


# --- webhooks: signing secrets ------------------------------------------------------------

SECRETS = f"{URL}/webhook-secrets"
SIGNING = "zq-do-not-echo-" + "z" * 12


async def put_secret(client, world, name="ci", value=SIGNING, who="admin"):
    return await client.put(f"{SECRETS}/{name}", json={"value": value}, headers=world.headers[who])


async def test_secrets_are_added_replaced_listed_and_deleted(client, world, db):
    admin = world.headers["admin"]
    added = await put_secret(client, world)
    assert added.status_code == 200, added.text
    assert added.json() == {"names": ["ci"]}
    assert (await put_secret(client, world, value="y" * 20)).json() == {"names": ["ci"]}
    assert (await client.get(SECRETS, headers=admin)).json() == {"names": ["ci"]}
    deleted = await client.delete(f"{SECRETS}/ci", headers=admin)
    assert deleted.status_code == 204
    assert (await client.get(SECRETS, headers=admin)).json() == {"names": []}
    assert await audit_actions(db) == [
        f"admin.automation.webhook_secret_{verb}" for verb in ("added", "replaced", "deleted")
    ]
    rows = (await db.execute(select(AuditLogEntry))).scalars().all()
    assert all(
        (r.target_type, r.target_id, r.target_label) == ("automation_webhook_secret", "ci", "ci")
        and not r.details
        for r in rows
    )


async def test_secret_routes_need_manage(client, world, db):
    viewer = world.headers["viewer"]
    assert (await client.get(SECRETS, headers=viewer)).status_code == 403
    assert (await put_secret(client, world, who="viewer")).status_code == 403
    assert (await client.delete(f"{SECRETS}/ci", headers=viewer)).status_code == 403
    assert await audit_actions(db) == []


async def test_a_restricted_caller_cannot_write_a_secret(client, world, db):
    await put_secret(client, world)
    await hide_secret_from(db, "manager")
    for resp in (
        await put_secret(client, world, name="other", who="manager"),
        await client.delete(f"{SECRETS}/ci", headers=world.headers["manager"]),
    ):
        assert resp.status_code == 422
        assert [p["code"] for p in resp.json()["detail"]["problems"]] == ["read_scope_restricted"]
    assert (await client.get(SECRETS, headers=world.headers["admin"])).json() == {"names": ["ci"]}


async def test_secret_refusals(client, world, db):
    admin = world.headers["admin"]
    assert (await client.delete(f"{SECRETS}/unknown", headers=admin)).status_code == 404
    for name, value in (("ci", "v" * 15), ("A b", "v" * 32)):
        resp = await put_secret(client, world, name=name, value=value)
        assert resp.status_code == 422
        assert [p["code"] for p in resp.json()["detail"]["problems"]] == ["webhook_secret_invalid"]
    for i in range(20):
        assert (await put_secret(client, world, name=f"s{i}")).status_code == 200
    resp = await put_secret(client, world, name="one-more")
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "webhook_too_many_secrets", "path": "name", "params": {"max": 20}}
    ]
    assert len(await audit_actions(db)) == 20


async def test_a_secret_never_leaves(client, world, db, caplog):
    caplog.set_level(logging.DEBUG)
    admin = world.headers["admin"]
    short = "zq-short-value!"
    answers = [await put_secret(client, world), await client.get(SECRETS, headers=admin)]
    refusals = [
        await put_secret(client, world, value=short),
        await put_secret(client, world, value=SIGNING + "z" * 500),
        await put_secret(client, world, value=SIGNING + "z" * 10_000),
        await put_secret(client, world, value=[SIGNING]),
        await client.put(f"{SECRETS}/ci", json={"valeu": SIGNING}, headers=admin),
        await client.put(f"{SECRETS}/ci", json=SIGNING, headers=admin),
        await client.put(f"{SECRETS}/ci", json={"value": SIGNING + "\x00"}, headers=admin),
    ]
    assert [r.status_code for r in refusals] == [422] * len(refusals)
    answers += refusals
    answers.append(await client.get(f"{URL}/settings", headers=admin))
    for resp in answers:
        assert SIGNING not in resp.text and short not in resp.text, resp.text
    rows = (await db.execute(select(AuditLogEntry))).scalars().all()
    logged = str([{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows])
    stored = str(await db.scalar(select(AppSettings.general_settings)))
    for text in (logged, stored, caplog.text, str([r.__dict__ for r in caplog.records])):
        assert SIGNING not in text and short not in text
    assert "ci" in stored


# --- webhooks: the action -----------------------------------------------------------------

HOOK_URL = "https://hooks.example.com/tok-123?key=v"
HOOK_PATH = "actions[0].url"


def hook_body(**action) -> dict:
    return rule_body(actions=[{"kind": "webhook", "url": HOOK_URL, **action}])


def codes_of(resp) -> list[tuple[str, str]]:
    assert resp.status_code == 422, resp.text
    return [(p["code"], p["path"]) for p in resp.json()["detail"]["problems"]]


async def test_a_webhook_rule_is_saved_by_a_manager_only(client, world):
    saved = await client.post(f"{URL}/rules", json=hook_body(), headers=world.headers["manager"])
    assert saved.status_code == 201, saved.text
    assert saved.json()["actions"][0]["url"] == HOOK_URL
    assert [p["code"] for p in saved.json()["problems"]] == ["webhook_host_not_allowed"]
    refused = await client.post(f"{URL}/rules", json=hook_body(), headers=world.headers["viewer"])
    assert refused.status_code == 403


async def test_a_host_not_allowed_cannot_be_switched_on(client, world):
    headers = world.headers["admin"]
    rule = (await client.post(f"{URL}/rules", json=hook_body(), headers=headers)).json()
    url = f"{URL}/rules/{rule['id']}/enabled"
    refused = await client.post(url, json={"enabled": True}, headers=headers)
    assert codes_of(refused) == [("webhook_host_not_allowed", HOOK_PATH)]
    assert "tok-123" not in refused.text
    on_at_once = await client.post(
        f"{URL}/rules", json={**hook_body(), "enabled": True}, headers=headers
    )
    assert codes_of(on_at_once) == [("webhook_host_not_allowed", HOOK_PATH)]
    assert (await put_hosts(client, world, ["hooks.example.com"])).status_code == 200
    on = await client.post(url, json={"enabled": True}, headers=headers)
    assert on.status_code == 200 and on.json()["problems"] == []


async def test_a_viewer_never_sees_the_full_address(client, world, db):
    headers = world.headers["admin"]
    body = rule_body(
        actions=[
            {"kind": "webhook", "url": HOOK_URL},
            {"kind": "webhook", "url": "nonsense tok-123"},
            {"kind": "webhok", "url": HOOK_URL},
            {"kind": "stop"},
        ]
    )
    created = await client.post(f"{URL}/rules", json=body, headers=headers)
    assert created.status_code == 201, created.text
    rule_id = created.json()["id"]
    masked = ["https://hooks.example.com/…", "", "https://hooks.example.com/…", None]
    for path in ("rules", f"rules/{rule_id}"):
        seen = await client.get(f"{URL}/{path}", headers=world.headers["viewer"])
        assert seen.status_code == 200 and "tok-123" not in seen.text, seen.text
        shown = seen.json()[0] if path == "rules" else seen.json()
        assert [a.get("url") for a in shown["actions"]] == masked
        managed = await client.get(f"{URL}/{path}", headers=world.headers["manager"])
        shown = managed.json()[0] if path == "rules" else managed.json()
        assert shown["actions"][0]["url"] == HOOK_URL
    assert (await repo.get_rule(db, rule_id))["definition"]["actions"][0]["url"] == HOOK_URL


async def test_a_secret_that_is_gone_stops_switching_on_and_every_run(client, world):
    headers = world.headers["admin"]
    assert (await put_hosts(client, world, ["hooks.example.com"])).status_code == 200
    put = await client.put(f"{SECRETS}/ci", json={"value": "s" * 20}, headers=headers)
    assert put.status_code == 200
    body = {**hook_body(secret="ci"), "enabled": True}
    created = await client.post(f"{URL}/rules", json=body, headers=headers)
    assert created.status_code == 201, created.text
    rule = created.json()
    assert (await client.delete(f"{SECRETS}/ci", headers=headers)).status_code == 204
    gone = [("webhook_secret_unknown", "actions[0].secret")]
    listed = (await client.get(f"{URL}/rules", headers=headers)).json()
    assert [(p["code"], p["path"]) for p in listed[0]["problems"]] == gone
    base = f"{URL}/rules/{rule['id']}"
    for resp in (
        await client.post(f"{base}/run", json={}, headers=headers),
        await client.post(f"{base}/test-run", headers=headers),
        await client.post(f"{URL}/rules/test-run", json=hook_body(secret="ci"), headers=headers),
        await client.post(f"{base}/enabled", json={"enabled": True}, headers=headers),
    ):
        assert codes_of(resp) == gone


async def test_the_webhook_setup_is_read_once_for_any_number_of_rules(client, world, monkeypatch):
    from app.services import general_settings

    headers = world.headers["admin"]
    real = general_settings.get_keys
    reads: list = []

    async def counting(db, keys):
        reads.append(keys)
        return await real(db, keys)

    async def listing() -> int:
        monkeypatch.setattr(general_settings, "get_keys", counting)
        reads.clear()
        assert (await client.get(f"{URL}/rules", headers=headers)).status_code == 200
        monkeypatch.setattr(general_settings, "get_keys", real)
        return len(reads)

    await client.post(f"{URL}/rules", json=hook_body(), headers=headers)
    one = await listing()
    for _ in range(19):
        await client.post(f"{URL}/rules", json=hook_body(), headers=headers)
    assert (one, await listing()) == (2, 2)


async def test_the_provider_template_is_usable_with_no_host_listed(client, seeded, db):
    refused = await use(client, seeded["viewer_only"], key="new-provider-webhook")
    assert refused.status_code == 403
    resp = await use(client, seeded["manager"], key="new-provider-webhook")
    assert resp.status_code == 201, resp.text
    rule = resp.json()
    assert (rule["enabled"], rule["template_key"]) == (False, "new-provider-webhook")
    assert [p["code"] for p in rule["problems"]] == ["webhook_host_not_allowed"]
    assert rule["options"]["reconcile"] is False


# --- a rule that names somebody who is gone ------------------------------------


def person(user_id) -> dict:
    return {"kind": "user", "user_id": str(user_id)}


def naming(card_id, user_id, **changes) -> dict:
    """A rule that names a card and a person, each as a condition value and in an action."""
    members = [
        {"field": "parent_id", "op": "is", "value": str(card_id)},
        {"field": "stakeholders.owner", "op": "has_user", "value": str(user_id)},
    ]
    actions = [
        {"kind": "set_parent", "target": {"kind": "card", "card_id": str(card_id)}},
        {"kind": "notify", "title_template": "t", "recipients": [person(user_id)]},
    ]
    return rule_body(conditions={"mode": "all", "members": members}, actions=actions, **changes)


GONE = [
    ("card_ref_unknown", "conditions.members[0].value"),
    ("card_ref_unknown", "actions[0].target"),
    ("person_ref_unknown", "conditions.members[1].value"),
    ("person_ref_unknown", "actions[1].recipients[0]"),
]


async def named_and_gone(client, world, db) -> tuple[str, str]:
    """A paused rule naming a card and a person, then both deleted; ``(rule id, rule url)``."""
    card = await create_card(db, card_type="Application", name="Parent")
    user = await create_user(db, role="admin")
    created = await client.post(
        f"{URL}/rules", json=naming(card.id, user.id), headers=world.headers["admin"]
    )
    assert created.status_code == 201, created.text
    assert created.json()["problems"] == []
    await db.delete(card)
    await db.delete(user)
    await db.flush()
    return created.json()["id"], f"{URL}/rules/{created.json()['id']}"


async def test_a_rule_naming_nobody_cannot_be_switched_on(client, world, db):
    headers = world.headers["admin"]
    rule_id, url = await named_and_gone(client, world, db)
    shown = (await client.get(url, headers=headers)).json()
    assert [(p["code"], p["path"]) for p in shown["problems"]] == GONE
    switched = await client.post(f"{url}/enabled", json={"enabled": True}, headers=headers)
    assert codes_of(switched) == GONE
    # Through the save too: the tokens restore the deleted card.
    body = rule_body(conditions=shown["conditions"], actions=shown["actions"], enabled=True)
    assert codes_of(await client.put(url, json=body, headers=headers)) == GONE
    assert (await repo.get_rule(db, rule_id))["enabled"] is False
    body["enabled"] = False
    assert (await client.put(url, json=body, headers=headers)).status_code == 200


async def test_a_new_rule_naming_an_unknown_person_cannot_start_on(client, world, db):
    card = await create_card(db, card_type="Application", name="Parent")
    body = naming(card.id, uuid.uuid4(), enabled=True)
    resp = await client.post(f"{URL}/rules", json=body, headers=world.headers["admin"])
    assert codes_of(resp) == GONE[2:]
    assert await repo.list_rules(db) == []


async def test_an_archived_card_and_an_inactive_person_still_exist(client, world, db):
    card = await create_card(db, card_type="Application", name="Old", status="ARCHIVED")
    user = await create_user(db, role="admin")
    user.is_active = False
    await db.flush()
    body = naming(card.id, user.id, enabled=True)
    resp = await client.post(f"{URL}/rules", json=body, headers=world.headers["admin"])
    assert resp.status_code == 201, resp.text
    assert resp.json()["problems"] == [] and resp.json()["enabled"] is True


async def test_a_restricted_reader_is_not_told_a_card_is_gone(client, world, db):
    rule_id, url = await named_and_gone(client, world, db)
    secret = await create_card(db, card_type="Secret", name="Vault")
    hidden = await client.post(
        f"{URL}/rules",
        json=rule_body(actions=link_to(str(secret.id))),
        headers=world.headers["admin"],
    )
    await hide_secret_from(db, "manager")
    for wanted in (url, f"{URL}/rules/{hidden.json()['id']}"):
        seen = await client.get(wanted, headers=world.headers["manager"])
        assert seen.status_code == 200 and seen.json()["problems"] == [], seen.text
    listed = (await client.get(f"{URL}/rules", headers=world.headers["manager"])).json()
    assert [r["problems"] for r in listed] == [[], []]


async def test_listing_makes_the_same_queries_for_one_rule_and_for_twenty(client, world, db):
    headers = world.headers["admin"]
    card = await create_card(db, card_type="Application", name="Parent")
    body = naming(card.id, world.users["viewer"].id)
    body["actions"].append({"kind": "webhook", "url": HOOK_URL})
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    async def listing() -> int:
        await client.get(f"{URL}/rules", headers=headers)  # warm the caches
        engine = (await db.connection()).sync_connection
        event.listen(engine, "before_cursor_execute", record)
        statements.clear()
        assert (await client.get(f"{URL}/rules", headers=headers)).status_code == 200
        event.remove(engine, "before_cursor_execute", record)
        return len(statements)

    await client.post(f"{URL}/rules", json=body, headers=headers)
    one = await listing()
    for _ in range(19):
        await client.post(f"{URL}/rules", json=body, headers=headers)
    assert one and await listing() == one


@pytest.mark.parametrize("extra", ["headers", "Url"])
@pytest.mark.parametrize("enabled", [False, True], ids=["off", "on"])
async def test_a_webhook_with_another_key_is_never_stored(client, world, extra, enabled):
    headers = world.headers["admin"]
    body = {**hook_body(**{extra: {"Authorization": "Bearer tok-456"}}), "enabled": enabled}
    refused = await client.post(f"{URL}/rules", json=body, headers=headers)
    assert codes_of(refused) == [("action_not_object", "actions[0]")]
    assert "tok-456" not in refused.text
    seen = await client.get(f"{URL}/rules", headers=world.headers["viewer"])
    assert seen.status_code == 200 and seen.json() == []


async def test_a_stored_webhook_with_another_key_cannot_be_switched_on(client, world, db):
    headers = world.headers["admin"]
    assert (await put_hosts(client, world, ["hooks.example.com"])).status_code == 200
    rule = (await client.post(f"{URL}/rules", json=hook_body(), headers=headers)).json()
    stored = await repo.get_rule(db, rule["id"])
    definition = stored["definition"]
    definition["actions"][0]["headers"] = "tok-456"
    await db.execute(
        update(AutomationRule)
        .where(AutomationRule.id == uuid.UUID(rule["id"]))
        .values(definition=definition)
    )
    refused = await client.post(
        f"{URL}/rules/{rule['id']}/enabled", json={"enabled": True}, headers=headers
    )
    assert codes_of(refused) == [("action_not_object", "actions[0]")]


@pytest.mark.parametrize("number", ["NaN", "Infinity", "1e999"])
@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        (
            {"actions": [{"kind": "webhook", "url": HOOK_URL}, {"kind": "stop", "x": "?"}]},
            ("action_not_object", "actions[1]"),
        ),
        (
            {"conditions": {"members": [{"field": "data_quality", "op": "gt", "value": "?"}]}},
            ("condition_not_object", "conditions"),
        ),
        ({"options": {"x": "?"}}, ("options_not_object", "options")),
    ],
    ids=["action", "condition", "options"],
)
async def test_a_number_that_is_not_finite_is_refused(client, world, number, changes, problem):
    # httpx refuses to encode these numbers, so the body is written by hand.
    content = json.dumps(rule_body(**changes)).replace('"?"', number)
    headers = {**world.headers["admin"], "Content-Type": "application/json"}
    refused = await client.post(f"{URL}/rules", content=content, headers=headers)
    assert problem in codes_of(refused)
    assert (await client.get(f"{URL}/rules", headers=headers)).json() == []
