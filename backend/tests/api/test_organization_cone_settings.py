"""Workspace activation is an explicit, effective-Admin decision."""

from uuid import uuid4

import pytest
from sqlalchemy import JSON, null, select, update

from app.core.security import create_access_token
from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.event import Event
from app.models.stakeholder import Stakeholder
from app.services.card_read_scope import CardReadScope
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
        entry.actor_user_id == cone_admin.id and source.name in entry.target_label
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
