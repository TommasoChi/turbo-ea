"""Integration tests for GET /metamodel/enterprise-objects.

These tests require a PostgreSQL test database and an HTTP test client.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.services import seed
from tests.conftest import auth_headers


async def test_list_enterprise_objects_includes_card_mappings(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.get(
        "/api/v1/metamodel/enterprise-objects",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    business_object = next(o for o in resp.json() if o["key"] == "BusinessObject")
    assert any(m["card_type_key"] == "DataObject" for m in business_object["card_mappings"])
    mapping = next(
        m for m in business_object["card_mappings"] if m["card_type_key"] == "DataObject"
    )
    assert mapping["enterprise_object_key"] == "BusinessObject"
    assert "id" in mapping
    assert "card_subtype_key" in mapping


async def test_list_enterprise_objects_excludes_hidden_by_default(client, db, admin_user):
    await seed.seed_metamodel(db)

    result = await db.execute(
        select(EnterpriseObject).where(EnterpriseObject.key == "BusinessActor")
    )
    actor = result.scalar_one()
    actor.is_hidden = True
    await db.flush()

    resp = await client.get(
        "/api/v1/metamodel/enterprise-objects",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    keys = [o["key"] for o in resp.json()]
    assert "BusinessActor" not in keys

    resp = await client.get(
        "/api/v1/metamodel/enterprise-objects?include_hidden=true",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    keys = [o["key"] for o in resp.json()]
    assert "BusinessActor" in keys


async def test_list_enterprise_objects_accessible_to_non_admin(client, db, viewer_user):
    """The drawing palette calls this for any user who can edit a diagram,
    not just admins — so a viewer-role user must get 200, not 403."""
    await seed.seed_metamodel(db)

    resp = await client.get(
        "/api/v1/metamodel/enterprise-objects",
        headers=auth_headers(viewer_user),
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# GET /metamodel/card-type-archimate-mapping — n:m bridge-table resolution,
# consumed by the MCP server's get_archimate_mapping tool.
# ---------------------------------------------------------------------------


async def test_card_type_archimate_mapping_resolves_bridge_table(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    body = resp.json()
    data_object = next(t for t in body["card_types"] if t["key"] == "DataObject")
    assert "BusinessObject" in data_object["archimate_types"]


async def test_card_type_archimate_mapping_unions_type_and_subtype_rows(client, db, admin_user):
    """Organization is seeded with BOTH a type-level default (-> BusinessActor)
    and a subtype-specific row for "region" (-> Location). The "region"
    subtype's resolved set must union both — no override/cascade, per the
    plan's flat-bridge-table rule."""
    await seed.seed_metamodel(db)

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    org = next(t for t in resp.json()["card_types"] if t["key"] == "Organization")
    assert "BusinessActor" in org["archimate_types"]  # type-level row
    region = org["subtypes"]["region"]
    assert "Location" in region  # subtype-specific row
    assert "BusinessActor" in region  # unioned with the type-level row, not overridden


async def test_card_type_archimate_mapping_accessible_to_non_admin(client, db, viewer_user):
    await seed.seed_metamodel(db)

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(viewer_user),
    )
    assert resp.status_code == 200


async def test_card_type_archimate_mapping_excludes_hidden_enterprise_object(
    client, db, admin_user
):
    """Review fix: a mapping to an admin-hidden Enterprise Object must not
    surface here, same as the frontend never seeing it (useArchimateBridge
    loads from GET /enterprise-objects, which excludes hidden EOs by
    default) -- an MCP agent should not be told it can use a type that is no
    longer offered anywhere in the editor."""
    await seed.seed_metamodel(db)

    result = await db.execute(
        select(EnterpriseObject).where(EnterpriseObject.key == "BusinessObject")
    )
    row = result.scalar_one()
    row.is_hidden = True
    await db.flush()

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    data_object = next(t for t in resp.json()["card_types"] if t["key"] == "DataObject")
    assert "BusinessObject" not in data_object["archimate_types"]


async def test_card_type_archimate_mapping_excludes_hidden_card_type(client, db, admin_user):
    """Review fix: must exclude a hidden/soft-deleted CardType, same as the
    GET /metamodel/types default this endpoint sits beside."""
    await seed.seed_metamodel(db)

    result = await db.execute(select(CardType).where(CardType.key == "DataObject"))
    row = result.scalar_one()
    row.is_hidden = True
    await db.flush()

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    keys = [t["key"] for t in resp.json()["card_types"]]
    assert "DataObject" not in keys


async def test_card_type_archimate_mapping_orders_by_sort_order(client, db, admin_user):
    await seed.seed_metamodel(db)

    expected = await db.execute(
        select(CardType.key)
        .where(CardType.is_hidden == False)  # noqa: E712
        .order_by(CardType.sort_order)
    )
    expected_keys = list(expected.scalars().all())

    resp = await client.get(
        "/api/v1/metamodel/card-type-archimate-mapping",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    assert [t["key"] for t in resp.json()["card_types"]] == expected_keys


async def test_create_custom_enterprise_object(client, db, admin_user):
    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects",
        json={"key": "AIModel", "name": "AI Model", "layer": "application", "icon": "smart_toy"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["is_standard"] is False
    assert body["is_locked"] is False
    assert body["key"] == "AIModel"
    assert body["layer"] == "application"
    assert body["icon"] == "smart_toy"

    result = await db.execute(select(EnterpriseObject).where(EnterpriseObject.key == "AIModel"))
    row = result.scalar_one()
    assert row.is_standard is False
    assert row.is_locked is False


async def test_create_rejects_duplicate_custom_key(client, db, admin_user):
    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects",
        json={"key": "AIModel", "name": "AI Model", "layer": "application"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 201

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects",
        json={"key": "AIModel", "name": "Different name", "layer": "application"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 409


async def test_create_rejects_key_colliding_with_standard_type(client, db, admin_user):
    """BusinessObject is a standard ArchiMate element type (taxonomy.py) —
    even if no EnterpriseObject row for it exists yet (no seed run here),
    a custom object must not be allowed to claim that key."""
    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects",
        json={"key": "BusinessObject", "name": "Shadow", "layer": "business"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 409


async def test_create_rejects_key_colliding_with_other_section_type(client, db, admin_user):
    """Grouping/Location/AndJunction/OrJunction are standard too, even though
    they carry no layer — same collision rule applies."""
    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects",
        json={"key": "Grouping", "name": "Shadow Grouping"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 409


async def test_patch_updates_description_and_visibility(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.patch(
        "/api/v1/metamodel/enterprise-objects/BusinessObject",
        json={"description": "A thing a business cares about.", "is_hidden": True},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_hidden"] is True
    assert body["description"] == "A thing a business cares about."

    result = await db.execute(
        select(EnterpriseObject).where(EnterpriseObject.key == "BusinessObject")
    )
    row = result.scalar_one()
    assert row.is_hidden is True
    assert row.description == "A thing a business cares about."


async def test_patch_rejects_edits_on_locked_object(client, db, admin_user):
    await seed.seed_metamodel(db)

    result = await db.execute(select(EnterpriseObject).where(EnterpriseObject.key == "Grouping"))
    row = result.scalar_one()
    assert row.is_locked is True
    original_hidden = row.is_hidden

    resp = await client.patch(
        "/api/v1/metamodel/enterprise-objects/Grouping",
        json={"is_hidden": not original_hidden},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 422

    await db.refresh(row)
    assert row.is_hidden == original_hidden


async def test_patch_rejects_key_change(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.patch(
        "/api/v1/metamodel/enterprise-objects/BusinessObject",
        json={"key": "NotBusinessObject", "description": "renamed attempt"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 200

    result = await db.execute(
        select(EnterpriseObject).where(EnterpriseObject.key == "BusinessObject")
    )
    row = result.scalar_one()
    assert row.description == "renamed attempt"

    none_result = await db.execute(
        select(EnterpriseObject).where(EnterpriseObject.key == "NotBusinessObject")
    )
    assert none_result.scalar_one_or_none() is None


async def test_patch_missing_object_returns_404(client, db, admin_user):
    resp = await client.patch(
        "/api/v1/metamodel/enterprise-objects/DoesNotExist",
        json={"description": "x"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 404


async def test_add_card_mapping_row(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent", "card_subtype_key": "software"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["enterprise_object_key"] == "DataObject"
    assert body["card_type_key"] == "ITComponent"
    assert body["card_subtype_key"] == "software"
    assert "id" in body

    result = await db.execute(
        select(EnterpriseObjectCardMapping).where(
            EnterpriseObjectCardMapping.enterprise_object_key == "DataObject",
            EnterpriseObjectCardMapping.card_type_key == "ITComponent",
            EnterpriseObjectCardMapping.card_subtype_key == "software",
        )
    )
    assert result.scalar_one_or_none() is not None


async def test_add_card_mapping_rejects_unknown_enterprise_object(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DoesNotExist/card-mappings",
        json={"card_type_key": "ITComponent"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 404


async def test_add_card_mapping_rejects_unknown_card_type(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "NotACardType"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 400


async def test_add_duplicate_card_mapping_row_is_rejected(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent", "card_subtype_key": "software"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 201

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent", "card_subtype_key": "software"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 409


async def test_add_duplicate_card_mapping_row_with_null_subtype_is_rejected(client, db, admin_user):
    """``postgresql_nulls_not_distinct=True`` means two NULL-subtype rows for
    the same (enterprise object, card type) collide too, not just literal
    duplicates."""
    await seed.seed_metamodel(db)

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 201

    resp = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent"},
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 409


async def test_remove_card_mapping_row(client, db, admin_user):
    await seed.seed_metamodel(db)

    created = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent", "card_subtype_key": "software"},
        headers=auth_headers(admin_user),
    )
    assert created.status_code == 201
    mapping_id = created.json()["id"]

    resp = await client.delete(
        f"/api/v1/metamodel/enterprise-objects/DataObject/card-mappings/{mapping_id}",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 204

    result = await db.execute(
        select(EnterpriseObjectCardMapping).where(EnterpriseObjectCardMapping.id == mapping_id)
    )
    assert result.scalar_one_or_none() is None


async def test_remove_card_mapping_row_missing_id_returns_404(client, db, admin_user):
    await seed.seed_metamodel(db)

    resp = await client.delete(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings/"
        "00000000-0000-0000-0000-000000000000",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 404


async def test_remove_card_mapping_row_wrong_enterprise_object_returns_404(client, db, admin_user):
    """A mapping id that belongs to a different enterprise object than the one
    in the URL must not be deletable via that other object's path."""
    await seed.seed_metamodel(db)

    created = await client.post(
        "/api/v1/metamodel/enterprise-objects/DataObject/card-mappings",
        json={"card_type_key": "ITComponent", "card_subtype_key": "software"},
        headers=auth_headers(admin_user),
    )
    assert created.status_code == 201
    mapping_id = created.json()["id"]

    resp = await client.delete(
        f"/api/v1/metamodel/enterprise-objects/BusinessObject/card-mappings/{mapping_id}",
        headers=auth_headers(admin_user),
    )
    assert resp.status_code == 404

    result = await db.execute(
        select(EnterpriseObjectCardMapping).where(EnterpriseObjectCardMapping.id == mapping_id)
    )
    assert result.scalar_one_or_none() is not None


@pytest.fixture
async def enable_ldv_default_module(db):
    from app.models.app_settings import AppSettings

    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await db.flush()


@pytest.mark.usefixtures("enable_ldv_default_module")
async def test_ldv_defaults_replace_clear_and_stale(client, db, admin_user, viewer_user):
    await seed.seed_metamodel(db)
    from tests.conftest import create_card_type

    await create_card_type(db, key="LdvHardware")
    rows = [
        EnterpriseObjectCardMapping(enterprise_object_key=k, card_type_key="LdvHardware")
        for k in ("Device", "Node")
    ]
    db.add_all(rows)
    await db.flush()
    key = rows[0].card_type_key
    body = dict(
        card_type_key=key,
        card_subtype_key=None,
        mapping_id=str(rows[0].id),
        expected_mapping_id=None,
    )
    url = "/api/v1/metamodel/archimate-ldv/default"
    assert (await client.put(url, json=body, headers=auth_headers(viewer_user))).status_code == 403
    response = await client.put(url, json=body, headers=auth_headers(admin_user))
    assert response.status_code == 200
    assert response.json()["default_mapping_id"] == str(rows[0].id)
    stale = await client.put(
        url, json={**body, "mapping_id": None}, headers=auth_headers(admin_user)
    )
    assert stale.status_code == 409
    assert stale.json()["detail"] == response.json()
    replacement = await client.put(
        url,
        json={**body, "mapping_id": str(rows[1].id), "expected_mapping_id": str(rows[0].id)},
        headers=auth_headers(admin_user),
    )
    assert replacement.status_code == 200
    assert replacement.json()["default_mapping_id"] == str(rows[1].id)
    assert {c["mapping_id"] for c in replacement.json()["candidates"]} == {str(r.id) for r in rows}
    cleared = await client.put(
        url,
        json={**body, "mapping_id": None, "expected_mapping_id": str(rows[1].id)},
        headers=auth_headers(admin_user),
    )
    assert cleared.status_code == 200
    assert cleared.json()["default_mapping_id"] is None
    invalid = await client.put(
        url,
        json={**body, "mapping_id": "00000000-0000-0000-0000-000000000001"},
        headers=auth_headers(admin_user),
    )
    assert invalid.status_code == 422
    scopes = await client.get(
        "/api/v1/metamodel/archimate-ldv/scopes", headers=auth_headers(viewer_user)
    )
    assert scopes.status_code == 200
    assert any(s["card_type_key"] == key for s in scopes.json())


@pytest.mark.parametrize("kind", ["hidden", "custom", "junction"])
@pytest.mark.usefixtures("enable_ldv_default_module")
async def test_ldv_hidden_exact_scope_keeps_tier_without_identity(
    client, db, admin_user, viewer_user, kind
):
    from tests.conftest import create_card_type

    await seed.seed_metamodel(db)
    await create_card_type(
        db, key="LdvHidden", subtypes=[{"key": "server", "label": "Server hardware"}]
    )
    object_key = {"hidden": "Device", "custom": "CustomLdv", "junction": "AndJunction"}[kind]
    if kind == "custom":
        obj = EnterpriseObject(key=object_key, name="Custom LDV")
        db.add(obj)
        await db.flush()
    else:
        obj = await db.scalar(select(EnterpriseObject).where(EnterpriseObject.key == object_key))
    obj.is_hidden = kind == "hidden"
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key=object_key,
        card_type_key="LdvHidden",
        card_subtype_key="server",
        is_ldv_default=True,
    )
    db.add(mapping)
    await db.flush()
    response = await client.get(
        "/api/v1/metamodel/archimate-ldv/scopes", headers=auth_headers(viewer_user)
    )
    scope = next(s for s in response.json() if s["card_type_key"] == "LdvHidden")
    assert scope == dict(
        card_type_key="LdvHidden", card_subtype_key="server", candidates=[], default_mapping_id=None
    )
    assert str(mapping.id) not in response.text
    manager_scopes = await client.get(
        "/api/v1/metamodel/archimate-ldv/scopes", headers=auth_headers(admin_user)
    )
    manager_scope = next(s for s in manager_scopes.json() if s["card_type_key"] == "LdvHidden")
    assert manager_scope["default_mapping_id"] == str(mapping.id)
    for reader, expected_default in ((viewer_user, False), (admin_user, True)):
        registry = await client.get(
            "/api/v1/metamodel/enterprise-objects?include_hidden=true", headers=auth_headers(reader)
        )
        entry = next(o for o in registry.json() if o["key"] == object_key)
        entry_mapping = next(m for m in entry["card_mappings"] if m["id"] == str(mapping.id))
        assert entry_mapping["is_ldv_default"] is expected_default
    rejected = await client.put(
        "/api/v1/metamodel/archimate-ldv/default",
        json=dict(
            card_type_key="LdvHidden",
            card_subtype_key="server",
            mapping_id=str(mapping.id),
            expected_mapping_id=str(mapping.id),
        ),
        headers=auth_headers(admin_user),
    )
    assert rejected.status_code == 422
    cleared = await client.put(
        "/api/v1/metamodel/archimate-ldv/default",
        json=dict(
            card_type_key="LdvHidden",
            card_subtype_key="server",
            mapping_id=None,
            expected_mapping_id=str(mapping.id),
        ),
        headers=auth_headers(admin_user),
    )
    assert cleared.status_code == 200
    assert cleared.json()["default_mapping_id"] is None


@pytest.mark.parametrize("subtype", [None, "server"])
@pytest.mark.usefixtures("enable_ldv_default_module")
async def test_ldv_clear_ineligible_default_audits_labels(client, db, admin_user, subtype):
    from app.models.audit_log import AuditLogEntry
    from tests.conftest import create_card_type

    await create_card_type(
        db,
        key="AuditLdv",
        label="Hardware",
        subtypes=[{"key": "server", "label": "Server hardware"}],
    )
    obj = EnterpriseObject(key="AuditCustom", name="Custom hardware", is_hidden=True)
    db.add(obj)
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key=obj.key,
        card_type_key="AuditLdv",
        card_subtype_key=subtype,
        is_ldv_default=True,
    )
    db.add(mapping)
    await db.flush()
    response = await client.put(
        "/api/v1/metamodel/archimate-ldv/default",
        headers=auth_headers(admin_user),
        json=dict(
            card_type_key="AuditLdv",
            card_subtype_key=subtype,
            mapping_id=None,
            expected_mapping_id=str(mapping.id),
        ),
    )
    assert response.status_code == 200
    entry = await db.scalar(
        select(AuditLogEntry).where(
            AuditLogEntry.action == "admin.metamodel.enterprise_object.ldv_default_changed"
        )
    )
    assert entry.details["changes"] == {
        "dependency_view_default": {"old": "Custom hardware", "new": None}
    }
    assert entry.details.get("context", {}) == ({"subtype": "Server hardware"} if subtype else {})


@pytest.mark.usefixtures("enable_ldv_default_module")
async def test_ldv_unchanged_default_does_not_audit(client, db, admin_user):
    from app.models.audit_log import AuditLogEntry
    from tests.conftest import create_card_type

    await create_card_type(db, key="NoopLdv")
    response = await client.put(
        "/api/v1/metamodel/archimate-ldv/default",
        headers=auth_headers(admin_user),
        json=dict(
            card_type_key="NoopLdv",
            card_subtype_key=None,
            mapping_id=None,
            expected_mapping_id=None,
        ),
    )
    assert response.status_code == 200
    assert (
        await db.scalar(
            select(AuditLogEntry.id).where(
                AuditLogEntry.action == "admin.metamodel.enterprise_object.ldv_default_changed"
            )
        )
        is None
    )
