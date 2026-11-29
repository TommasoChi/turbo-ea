"""Workspace activation is an explicit, effective-Admin decision."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import JSON, null, select, update

from app.core.security import create_access_token
from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.card_type import CardType
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.services.card_read_scope import CardReadScope
from app.services.event_bus import event_bus
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

URL = "/api/v1/settings/organization-visibility-cones"
KEY = "organizationVisibilityCones"


@pytest.fixture
async def cone_admin(db):
    await create_role(db, key="admin", permissions={"*": True})
    return await create_user(db, email="cone-admin@example.com", role="admin")


@pytest.mark.parametrize("stored", [None, False, "true", 1, {}, []])
async def test_activation_is_off_unless_stored_value_is_boolean_true(
    client, db, cone_admin, stored
):
    if stored is not None:
        db.add(AppSettings(id="default", general_settings={KEY: stored}, email_settings={}))
        await db.flush()
    response = await client.get(URL, headers=auth_headers(cone_admin))
    assert response.status_code == 200
    assert response.json() == {"enabled": False, "roots": [], "total": 0}


async def test_enable_requires_review_preserves_settings_and_audits_only_changes(
    client, db, cone_admin
):
    settings = AppSettings(
        id="default", general_settings={"ext.example.flag": "keep"}, email_settings={}
    )
    db.add(settings)
    await db.flush()
    headers = auth_headers(cone_admin)
    rejected = await client.patch(URL, headers=headers, json={"enabled": True})
    assert rejected.status_code == 400
    await db.refresh(settings)
    assert settings.general_settings == {"ext.example.flag": "keep"}
    assert list((await db.scalars(select(AuditLogEntry))).all()) == []
    for enabled in (True, True, False):
        response = await client.patch(
            URL, headers=headers, json={"enabled": enabled, "reviewed": True}
        )
        assert response.status_code == 200
        assert response.json() == {"enabled": enabled}
        await db.refresh(settings)
        assert settings.general_settings == {"ext.example.flag": "keep"}
    entries = list(
        (await db.scalars(select(AuditLogEntry).order_by(AuditLogEntry.created_at))).all()
    )
    assert len(entries) == 2
    assert all(entry.actor_user_id == cone_admin.id for entry in entries)
    assert all(entry.action == "admin.settings.updated" for entry in entries)
    assert all(entry.target_type == "setting" for entry in entries)
    assert [entry.details["changes"]["enabled"]["new"] for entry in entries] == [True, False]


@pytest.mark.parametrize(
    "stored",
    [[], ["legacy"], "", "legacy", 0, 7, False, True],
    ids=["empty-array", "array", "empty-string", "string", "zero", "number", "false", "true"],
)
async def test_malformed_settings_support_activation_without_changing_legacy_blob(
    client, db, cone_admin, stored
):
    settings = AppSettings(id="default", general_settings=stored, email_settings={})
    db.add(settings)
    await db.flush()
    headers = auth_headers(cone_admin)
    before = await client.get(URL, headers=headers)
    assert before.status_code == 200
    assert before.json() == {"enabled": False, "roots": [], "total": 0}

    response = await client.patch(URL, headers=headers, json={"enabled": True, "reviewed": True})

    assert response.status_code == 200
    assert response.json() == {"enabled": True}
    await db.refresh(settings)
    assert settings.general_settings == stored
    entries = list((await db.scalars(select(AuditLogEntry))).all())
    assert len(entries) == 1
    assert entries[0].details["changes"]["enabled"] == {"old": False, "new": True}
    after = await client.get(URL, headers=headers)
    assert after.status_code == 200
    assert after.json() == {"enabled": True, "roots": [], "total": 0}


@pytest.mark.parametrize("stored", [null(), JSON.NULL], ids=["sql-null", "json-null"])
async def test_null_settings_support_activation_and_persist_effective_value(
    client, db, cone_admin, stored
):
    settings = AppSettings(id="default", general_settings={}, email_settings={})
    db.add(settings)
    await db.flush()
    await db.execute(
        update(AppSettings)
        .where(AppSettings.id == "default")
        .values(general_settings=stored)
        .execution_options(synchronize_session=False)
    )
    headers = auth_headers(cone_admin)
    before = await client.get(URL, headers=headers)
    assert before.status_code == 200
    assert before.json() == {"enabled": False, "roots": [], "total": 0}

    response = await client.patch(URL, headers=headers, json={"enabled": True, "reviewed": True})

    assert response.status_code == 200
    assert response.json() == {"enabled": True}
    await db.refresh(settings)
    assert settings.general_settings is None
    after = await client.get(URL, headers=headers)
    assert after.status_code == 200
    assert after.json() == {"enabled": True, "roots": [], "total": 0}
    entries = list((await db.scalars(select(AuditLogEntry))).all())
    assert len(entries) == 1
    assert entries[0].details["changes"]["enabled"] == {"old": False, "new": True}


@pytest.mark.parametrize(
    "payload",
    [
        {"enabled": "true"},
        {"enabled": 1},
        {"enabled": None},
        {"enabled": True, "reviewed": "true"},
        {"enabled": True, "reviewed": 1},
        {},
    ],
)
async def test_activation_input_uses_strict_booleans(client, db, cone_admin, payload):
    response = await client.patch(URL, headers=auth_headers(cone_admin), json=payload)
    assert response.status_code == 422
    assert await db.get(AppSettings, "default") is None


@pytest.mark.parametrize("impersonating", [False, True])
async def test_administrative_keys_do_not_replace_effective_builtin_admin(
    client, db, cone_admin, impersonating
):
    await create_role(db, key="member", permissions={"*": True})
    member = await create_user(db, email="cone-member@example.com", role="member")
    headers = (
        {
            "Authorization": "Bearer "
            + create_access_token(cone_admin.id, cone_admin.role, impersonated_role="member")
        }
        if impersonating
        else auth_headers(member)
    )
    for method in ("get", "patch"):
        response = await getattr(client, method)(
            URL,
            headers=headers,
            **({"json": {"enabled": True, "reviewed": True}} if method == "patch" else {}),
        )
        assert response.status_code == 403
    assert await db.get(AppSettings, "default") is None
    assert list((await db.scalars(select(AuditLogEntry))).all()) == []


async def test_review_roots_are_active_ambiguous_organizations_ordered_and_paginated(
    client, db, cone_admin
):
    await create_card_type(db, key="Organization", has_hierarchy=True)
    await create_card_type(db, key="Application")
    roots = []
    for name in ("Zulu", "Alpha", "Alpha"):
        card = await create_card(db, card_type="Organization", name=name)
        card.organization_cone_state = "unconfirmed_root"
        roots.append(card)
    for kind, state, status, parent in [
        ("Organization", "connected", "ACTIVE", None),
        ("Organization", "orphaned", "ACTIVE", None),
        ("Organization", "unconfirmed_root", "ARCHIVED", None),
        ("Organization", "unconfirmed_root", "ACTIVE", roots[0].id),
        ("Application", None, "ACTIVE", None),
    ]:
        card = await create_card(
            db, card_type=kind, name="Excluded", status=status, parent_id=parent
        )
        card.organization_cone_state = state
    await db.flush()
    ordered = sorted(roots, key=lambda card: (card.name, card.id))
    response = await client.get(URL + "?offset=1&limit=1", headers=auth_headers(cone_admin))
    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "roots": [{"id": str(ordered[1].id), "name": ordered[1].name, "confirmed": False}],
        "total": 3,
    }


@pytest.mark.parametrize("query", ["offset=-1", "limit=0", "limit=101", "offset=oops"])
async def test_review_pagination_rejects_invalid_bounds(client, cone_admin, query):
    response = await client.get(URL + "?" + query, headers=auth_headers(cone_admin))
    assert response.status_code == 422


async def test_confirm_legacy_root_is_idempotent_and_records_acting_admin(client, db, cone_admin):
    await create_card_type(db, key="Organization", has_hierarchy=True)
    root = await create_card(db, card_type="Organization", name="Reviewed root")
    root.organization_cone_state = "unconfirmed_root"
    await db.flush()
    for _ in range(2):
        response = await client.patch(
            f"/api/v1/cards/{root.id}",
            headers=auth_headers(cone_admin),
            json={"confirm_organization_root": True},
        )
        assert response.status_code == 200
    await db.refresh(root)
    assert root.organization_cone_state == "connected"
    assert root.updated_by == cone_admin.id
    events = list(
        (
            await db.scalars(
                select(Event).where(Event.card_id == root.id, Event.event_type == "card.updated")
            )
        ).all()
    )
    assert len(events) == 1
    assert events[0].user_id == cone_admin.id
    assert events[0].data["changes"]["organization_cone_state"] == {
        "old": "unconfirmed_root",
        "new": "connected",
    }


@pytest.mark.parametrize(
    "case", ["orphan", "child", "inactive", "ordinary", "parent_payload", "reattach"]
)
async def test_root_confirmation_rejects_invalid_targets_without_events(
    client, db, cone_admin, case
):
    await create_card_type(db, key="Organization", has_hierarchy=True)
    await create_card_type(db, key="Application")
    parent = await create_card(db, card_type="Organization", name="Parent")
    card = await create_card(
        db,
        card_type="Application" if case == "ordinary" else "Organization",
        name="Candidate",
        parent_id=parent.id if case == "child" else None,
        status="ARCHIVED" if case == "inactive" else "ACTIVE",
    )
    card.organization_cone_state = "orphaned" if case == "orphan" else "unconfirmed_root"
    await db.flush()
    payload = {"confirm_organization_root": True}
    if case == "parent_payload":
        payload["parent_id"] = str(parent.id)
    if case == "reattach":
        payload["reattach_organization_branch"] = True
    response = await client.patch(
        f"/api/v1/cards/{card.id}", headers=auth_headers(cone_admin), json=payload
    )
    assert response.status_code == 400
    await db.refresh(card)
    assert card.organization_cone_state == ("orphaned" if case == "orphan" else "unconfirmed_root")
    assert list((await db.scalars(select(Event).where(Event.card_id == card.id))).all()) == []


@pytest.fixture
async def reviewed_roots(db):
    await create_card_type(db, key="Organization", has_hierarchy=True)
    source = await create_card(db, card_type="Organization", name="Current root")
    target = await create_card(db, card_type="Organization", name="Next root")
    source.organization_cone_state = "connected"
    target.organization_cone_state = "unconfirmed_root"
    await db.flush()
    return source, target


async def test_all_roots_review_search_is_literal_and_filters_before_pagination(
    client, db, cone_admin, reviewed_roots
):
    source, target = reviewed_roots
    source.name = "Alpha %_ Root"
    target.name = "Alpha Plain Root"
    child = await create_card(db, card_type="Organization", name="Alpha child", parent_id=source.id)
    child.organization_cone_state = "connected"
    orphan = await create_card(db, card_type="Organization", name="Alpha orphan")
    orphan.organization_cone_state = "orphaned"
    inactive = await create_card(
        db, card_type="Organization", name="Alpha inactive", status="ARCHIVED"
    )
    inactive.organization_cone_state = "connected"
    await db.flush()
    headers = auth_headers(cone_admin)
    response = await client.get(
        URL, params={"include_confirmed": True, "limit": 1, "offset": 1}, headers=headers
    )
    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "roots": [{"id": str(target.id), "name": target.name, "confirmed": False}],
        "total": 2,
    }
    response = await client.get(
        URL, params={"include_confirmed": True, "search": "%_ rOoT"}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["roots"] == [
        {"id": str(source.id), "name": source.name, "confirmed": True}
    ]
    rejected = await client.get(URL, params={"search": "x" * 201}, headers=headers)
    assert rejected.status_code == 422


async def test_revoke_then_reconfirm_root_is_idempotent_and_persists_history(
    client, db, cone_admin, reviewed_roots, publish_commit_log
):
    source, target = reviewed_roots
    settings = AppSettings(id="default", organization_visibility_cones=True)
    db.add(settings)
    await db.flush()
    headers = auth_headers(cone_admin)
    for confirmed in (False, False, True, True):
        response = await client.patch(
            f"{URL}/roots/{source.id}", json={"confirmed": confirmed}, headers=headers
        )
        assert response.status_code == 204
        await db.refresh(source)
        assert source.organization_cone_state == ("connected" if confirmed else "unconfirmed_root")
        assert source.updated_by == cone_admin.id
        assert source.parent_id is None
    events = list(
        (
            await db.scalars(
                select(Event).where(Event.card_id == source.id).order_by(Event.created_at)
            )
        ).all()
    )
    assert len(events) == 2
    assert [event.event_type for event in events] == ["card.updated", "card.updated"]
    assert [event.data["changes"]["organization_cone_state"] for event in events] == [
        {"old": "connected", "new": "unconfirmed_root"},
        {"old": "unconfirmed_root", "new": "connected"},
    ]
    assert all(event.user_id == cone_admin.id for event in events)
    entries = list((await db.scalars(select(AuditLogEntry))).all())
    assert len(entries) == 2
    assert all(
        entry.actor_user_id == cone_admin.id
        and entry.target_label == "Organization root confirmation"
        and entry.target_id == "organization-root-confirmation"
        for entry in entries
    )
    await db.refresh(settings)
    await db.refresh(target)
    assert settings.organization_visibility_cones is True
    assert target.organization_cone_state == "unconfirmed_root"
    assert publish_commit_log == [
        ("publish", "card.updated", True),
        ("commit",),
        ("commit",),
        ("publish", "card.updated", True),
        ("commit",),
        ("commit",),
    ]


@pytest.mark.parametrize("target_confirmed", [False, True])
async def test_replace_root_changes_only_selected_roots_and_records_real_changes(
    client, db, cone_admin, reviewed_roots, target_confirmed
):
    source, target = reviewed_roots
    other = await create_card(db, card_type="Organization", name="Unrelated root")
    other.organization_cone_state = "connected"
    if target_confirmed:
        target.organization_cone_state = "connected"
    await db.flush()
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 204
    for card in (source, target, other):
        await db.refresh(card)
        assert card.parent_id is None
    assert source.organization_cone_state == "unconfirmed_root"
    assert target.organization_cone_state == other.organization_cone_state == "connected"
    events = list((await db.scalars(select(Event))).all())
    assert {event.card_id for event in events} == (
        {source.id} if target_confirmed else {source.id, target.id}
    )
    assert len(events) == (1 if target_confirmed else 2)
    assert len(list((await db.scalars(select(AuditLogEntry))).all())) == len(events)


@pytest.mark.parametrize(
    "case", ["child", "orphan", "inactive", "ordinary", "same", "missing", "stale-source"]
)
async def test_invalid_replacement_never_revokes_source_or_changes_target(
    client, db, cone_admin, reviewed_roots, case
):
    source, target = reviewed_roots
    if case == "child":
        target.parent_id = source.id
    elif case == "orphan":
        target.organization_cone_state = "orphaned"
    elif case == "inactive":
        target.status = "ARCHIVED"
    elif case == "ordinary":
        await create_card_type(db, key="Application")
        target.type = "Application"
        target.organization_cone_state = None
    elif case == "stale-source":
        source.organization_cone_state = "unconfirmed_root"
    await db.flush()
    target_id = source.id if case == "same" else uuid4() if case == "missing" else target.id
    old_states = (source.organization_cone_state, target.organization_cone_state)
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target_id)},
    )
    assert response.status_code == (
        404 if case == "missing" else 409 if case == "stale-source" else 400
    )
    await db.refresh(source)
    await db.refresh(target)
    assert (source.organization_cone_state, target.organization_cone_state) == old_states
    assert list((await db.scalars(select(Event))).all()) == []
    assert list((await db.scalars(select(AuditLogEntry))).all()) == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"confirmed": 1},
        {"confirmed": "false"},
        {"confirmed": None},
        {"confirmed": False, "parent_id": None},
        {"confirmed": False, "replacement_root_id": "invalid"},
    ],
)
async def test_root_update_rejects_malformed_payload(
    client, db, cone_admin, reviewed_roots, payload
):
    source, target = reviewed_roots
    response = await client.patch(
        f"{URL}/roots/{source.id}", headers=auth_headers(cone_admin), json=payload
    )
    assert response.status_code == 422
    await db.refresh(source)
    assert source.organization_cone_state == "connected"
    assert list((await db.scalars(select(Event))).all()) == []


async def test_replacement_cannot_be_combined_with_confirmation(
    client, db, cone_admin, reviewed_roots
):
    source, target = reviewed_roots
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": True, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 422
    await db.refresh(source)
    await db.refresh(target)
    assert source.organization_cone_state == "connected"
    assert target.organization_cone_state == "unconfirmed_root"


@pytest.mark.parametrize("hidden", ["source", "target"])
async def test_root_update_hides_unreadable_card_ids(
    client, db, cone_admin, reviewed_roots, monkeypatch, hidden
):
    source, target = reviewed_roots
    hidden_id = source.id if hidden == "source" else target.id

    def visible_only(self, model, *, mode):
        assert mode == "module"
        return (model.id != hidden_id,)

    monkeypatch.setattr(CardReadScope, "where", visible_only)
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 404
    await db.refresh(source)
    await db.refresh(target)
    assert source.organization_cone_state == "connected"
    assert target.organization_cone_state == "unconfirmed_root"
    assert list((await db.scalars(select(Event))).all()) == []


@pytest.mark.parametrize("impersonating", [False, True])
async def test_root_update_requires_effective_admin(
    client, db, cone_admin, reviewed_roots, impersonating
):
    source, target = reviewed_roots
    await create_role(db, key="delegate", permissions={"*": True})
    delegate = await create_user(db, email="root-delegate@example.com", role="delegate")
    headers = (
        {
            "Authorization": "Bearer "
            + create_access_token(cone_admin.id, cone_admin.role, impersonated_role="delegate")
        }
        if impersonating
        else auth_headers(delegate)
    )
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=headers,
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 403
    await db.refresh(source)
    assert source.organization_cone_state == "connected"
    assert list((await db.scalars(select(Event))).all()) == []


async def test_revoking_root_removes_inheritance_preserves_direct_and_other_root_grants(
    client, db, cone_admin, reviewed_roots
):
    root, other_root = reviewed_roots
    other_root.organization_cone_state = "connected"
    await create_role(db, key="root_member", permissions={})
    manager = await create_user(db, email="root-manager@example.com", role="root_member")
    report = await create_user(db, email="root-report@example.com", role="root_member")
    other_report = await create_user(db, email="other-report@example.com", role="root_member")
    position = await create_stakeholder_role_def(db, card_type_key="Organization", key="position")
    position.is_position_role = True
    await create_card_type(db, key="Application")
    await create_stakeholder_role_def(db, key="reader", permissions={"card.view": True})
    child = await create_card(db, card_type="Organization", parent_id=root.id)
    other_child = await create_card(db, card_type="Organization", parent_id=other_root.id)
    child.organization_cone_state = other_child.organization_cone_state = "connected"
    inherited = await create_card(db, name="Inherited only")
    direct = await create_card(db, name="Direct grant")
    independent = await create_card(db, name="Other root grant")
    db.add_all(
        [
            AppSettings(id="default", organization_visibility_cones=True),
            Stakeholder(card_id=root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=other_root.id, user_id=manager.id, role="position"),
            Stakeholder(card_id=child.id, user_id=report.id, role="position"),
            Stakeholder(card_id=other_child.id, user_id=other_report.id, role="position"),
            Stakeholder(card_id=inherited.id, user_id=report.id, role="reader"),
            Stakeholder(card_id=direct.id, user_id=manager.id, role="reader"),
            Stakeholder(card_id=independent.id, user_id=other_report.id, role="reader"),
        ]
    )
    await db.flush()
    assert all(
        [
            await PermissionService.has_card_permission(db, manager, card.id, "card.view")
            for card in (inherited, direct, independent)
        ]
    )
    headers = auth_headers(cone_admin)
    response = await client.patch(
        f"{URL}/roots/{root.id}", headers=headers, json={"confirmed": False}
    )
    assert response.status_code == 204
    assert not await PermissionService.has_card_permission(db, manager, inherited.id, "card.view")
    assert await PermissionService.has_card_permission(db, manager, direct.id, "card.view")
    assert await PermissionService.has_card_permission(db, manager, independent.id, "card.view")
    await db.refresh(child)
    assert child.parent_id == root.id and child.organization_cone_state == "connected"
    response = await client.patch(
        f"{URL}/roots/{root.id}", headers=headers, json={"confirmed": True}
    )
    assert response.status_code == 204
    assert await PermissionService.has_card_permission(db, manager, inherited.id, "card.view")


@pytest.mark.parametrize("surface", ["list", "export"])
async def test_root_audit_does_not_disclose_organizations_hidden_from_audit_reader(
    client, db, cone_admin, reviewed_roots, surface
):
    source, target = reviewed_roots
    await create_role(
        db, key="root_auditor", permissions={"admin.events": True, "inventory.view": True}
    )
    auditor = await create_user(db, email="root-auditor@example.com", role="root_auditor")
    organization = (await db.scalars(select(CardType).where(CardType.key == "Organization"))).one()
    organization.role_permissions = {"root_auditor": {"inventory.view": False}}
    await db.flush()
    headers = auth_headers(auditor)
    hidden = await client.get(f"/api/v1/cards/{source.id}", headers=headers)
    assert hidden.status_code == 404
    changed = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert changed.status_code == 204
    path = "/api/v1/admin/audit-log" + ("/export" if surface == "export" else "")
    response = await client.get(path, headers=headers)
    assert response.status_code == 200
    for card in (source, target):
        assert card.name not in response.text
        assert str(card.id) not in response.text
    assert "Organization root confirmation" in response.text
    if surface == "list":
        body = response.json()
        assert body["total"] == 2
        assert {
            (entry["target_type"], entry["target_id"], entry["target_label"])
            for entry in body["items"]
        } == {("setting", "organization-root-confirmation", "Organization root confirmation")}
        assert {
            (
                entry["details"]["changes"]["enabled"]["old"],
                entry["details"]["changes"]["enabled"]["new"],
            )
            for entry in body["items"]
        } == {(True, False), (False, True)}


@pytest.mark.parametrize("surface", ["list", "detail"])
async def test_root_batch_metadata_does_not_disclose_hidden_root_ids(
    client, db, cone_admin, reviewed_roots, surface
):
    source, target = reviewed_roots
    await create_role(db, key="root_batch_auditor", permissions={"admin.events": True})
    auditor = await create_user(
        db, email="root-batch-auditor@example.com", role="root_batch_auditor"
    )
    organization = (await db.scalars(select(CardType).where(CardType.key == "Organization"))).one()
    organization.role_permissions = {"root_batch_auditor": {"inventory.view": False}}
    await db.flush()
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 204
    batch = (await db.scalars(select(MutationBatch))).one()
    path = "/api/v1/mutation-batches" + (f"/{batch.id}" if surface == "detail" else "")
    response = await client.get(path, headers=auth_headers(auditor))
    assert response.status_code == 200
    for card in (source, target):
        assert str(card.id) not in response.text
        assert card.name not in response.text
    payload = response.json()
    row = payload if surface == "detail" else payload["items"][0]
    assert (
        row["tool_name"] == "PATCH /api/v1/settings/organization-visibility-cones/roots/{root_id}"
    )


@pytest.mark.parametrize("failure", ["audit", "commit"])
async def test_failed_root_swap_never_fans_out_uncommitted_events(
    client, db, cone_admin, reviewed_roots, monkeypatch, failure
):
    from tests.services.test_notification_service import _session_factory_for

    source, target = reviewed_roots
    await create_role(db, key="failure_watcher", permissions={"inventory.view": True})
    watcher = await create_user(db, email="failure-watcher@example.com", role="failure_watcher")
    watcher.notification_preferences = {
        "in_app": {"card_updated": True},
        "email": {"card_updated": False},
    }
    await create_stakeholder_role_def(db, card_type_key="Organization", key="watcher")
    db.add(Stakeholder(card_id=target.id, user_id=watcher.id, role="watcher"))
    await db.flush()
    monkeypatch.setattr("app.database.async_session", _session_factory_for(db))
    messages = []
    monkeypatch.setattr(event_bus, "fanout", messages.append)
    reject = AsyncMock(side_effect=HTTPException(500, "Root update failed"))
    if failure == "audit":
        monkeypatch.setattr("app.api.v1.settings.audit_log.record", reject)
    else:
        monkeypatch.setattr(db, "commit", reject)
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 500
    assert messages == []


async def test_root_swap_fans_out_only_after_both_states_commit(
    client, db, cone_admin, reviewed_roots, monkeypatch
):
    source, target = reviewed_roots
    real_commit = db.commit
    committed = False
    observed = []

    async def commit():
        nonlocal committed
        await real_commit()
        committed = True

    def fanout(message):
        observed.append(
            (message, committed, source.organization_cone_state, target.organization_cone_state)
        )

    monkeypatch.setattr(db, "commit", commit)
    monkeypatch.setattr(event_bus, "fanout", fanout)
    response = await client.patch(
        f"{URL}/roots/{source.id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(target.id)},
    )
    assert response.status_code == 204
    assert len(observed) == 2
    assert {entry[0]["card_id"] for entry in observed} == {str(source.id), str(target.id)}
    assert all(entry[1:] == (True, "unconfirmed_root", "connected") for entry in observed)


async def test_root_confirmation_notifies_opted_in_subscribers_once_after_commit(
    client, db, cone_admin, reviewed_roots, monkeypatch
):
    from app.services import notification_service
    from tests.services.test_notification_service import _session_factory_for

    _, target = reviewed_roots
    await create_role(db, key="root_watcher", permissions={"inventory.view": True})
    watcher = await create_user(db, email="root-watcher@example.com", role="root_watcher")
    muted = await create_user(db, email="muted-root-watcher@example.com", role="root_watcher")
    await create_stakeholder_role_def(db, card_type_key="Organization", key="watcher")
    await create_stakeholder_role_def(db, card_type_key="Organization", key="watcher_also")
    for user in (watcher, muted, cone_admin):
        user.notification_preferences = {
            "in_app": {"card_updated": user is not muted},
            "email": {"card_updated": False},
        }
        db.add(Stakeholder(card_id=target.id, user_id=user.id, role="watcher"))
    db.add(Stakeholder(card_id=target.id, user_id=watcher.id, role="watcher_also"))
    await db.flush()
    monkeypatch.setattr("app.database.async_session", _session_factory_for(db))
    delivery = AsyncMock(wraps=notification_service.deliver_notification_batch)
    monkeypatch.setattr(notification_service, "deliver_notification_batch", delivery)
    real_commit = db.commit
    committed = False
    live = []

    async def commit():
        nonlocal committed
        await real_commit()
        committed = True

    monkeypatch.setattr(db, "commit", commit)
    monkeypatch.setattr(event_bus, "fanout", lambda message: live.append((message, committed)))
    for _ in range(2):
        response = await client.patch(
            f"{URL}/roots/{target.id}", headers=auth_headers(cone_admin), json={"confirmed": True}
        )
        assert response.status_code == 204
    notices = list((await db.scalars(select(Notification))).all())
    assert len(notices) == 1
    notice = notices[0]
    assert notice.user_id == watcher.id
    assert notice.card_id == target.id
    assert notice.actor_id == cone_admin.id
    assert notice.type == "card_updated"
    assert notice.data == {"changes": ["organization_cone_state"]}
    assert notice.link == f"/cards/{target.id}"
    assert [message["event"] for message, _ in live].count("notification.created") == 1
    assert all(after_commit for _, after_commit in live)
    assert delivery.await_count == 1
    recipients = delivery.await_args.args[0]
    assert {recipient["user_id"] for recipient in recipients} == {watcher.id, muted.id}
    assert all(recipient["card_id"] == target.id for recipient in recipients)
    assert all(recipient["title"] == f"{target.name} Updated" for recipient in recipients)
    assert delivery.await_args.kwargs == {
        "notif_type": "card_updated",
        "actor_id": cone_admin.id,
        "require_card_read": True,
    }


async def test_root_search_ranks_exact_match_ahead_of_more_than_one_page_of_substrings(
    client, db, cone_admin, reviewed_roots
):
    _, target = reviewed_roots
    target.name = "Finance"
    for index in range(26):
        card = await create_card(db, card_type="Organization", name=f"A{index:02} Finance")
        card.organization_cone_state = "unconfirmed_root"
    await db.flush()
    response = await client.get(
        URL,
        headers=auth_headers(cone_admin),
        params={"include_confirmed": True, "search": "finance", "limit": 25},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 27
    assert response.json()["roots"][0]["id"] == str(target.id)


async def test_root_search_finds_and_ranks_by_alias_but_not_by_description(
    client, db, cone_admin, reviewed_roots
):
    source, target = reviewed_roots
    source.name = "Group Treasury"
    source.alias = "Finance"
    target.name = "Finance Shared Services"
    hidden_words = await create_card(
        db, card_type="Organization", name="Legal", description="finance partner"
    )
    hidden_words.organization_cone_state = "unconfirmed_root"
    await db.flush()
    response = await client.get(
        URL,
        headers=auth_headers(cone_admin),
        params={"include_confirmed": True, "search": "finance"},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert [root["id"] for root in response.json()["roots"]] == [str(source.id), str(target.id)]


@pytest.mark.parametrize("visibility", ["visible", "missing", "hidden"])
async def test_same_root_replacement_respects_scope_before_input_error(
    client, db, cone_admin, reviewed_roots, monkeypatch, visibility
):
    source, _ = reviewed_roots
    root_id = uuid4() if visibility == "missing" else source.id
    if visibility == "hidden":
        monkeypatch.setattr(
            CardReadScope, "where", lambda self, model, *, mode: (model.id != source.id,)
        )
    response = await client.patch(
        f"{URL}/roots/{root_id}",
        headers=auth_headers(cone_admin),
        json={"confirmed": False, "replacement_root_id": str(root_id)},
    )
    assert response.status_code == (400 if visibility == "visible" else 404)
    await db.refresh(source)
    assert source.organization_cone_state == "connected"
    assert list((await db.scalars(select(Event))).all()) == []
