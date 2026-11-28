"""Workspace activation is an explicit, effective-Admin decision."""

import pytest
from sqlalchemy import JSON, null, select, update

from app.core.security import create_access_token
from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.event import Event
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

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
        "roots": [{"id": str(ordered[1].id), "name": ordered[1].name}],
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
