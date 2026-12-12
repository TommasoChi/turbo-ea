"""Atomic shape commands and optimistic palette writes."""

import uuid

import pytest
from sqlalchemy import func, select

from app.models.app_settings import AppSettings
from app.models.audit_log import AuditLogEntry
from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from tests.conftest import auth_headers, create_card_type

BASE = "/api/v1/metamodel"


def choice(element="Device", subtype=None, expected=None):
    return dict(subtype_key=subtype, element_key=element, expected_default_mapping_id=expected)


@pytest.fixture
async def shape_env(db):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    db.add_all([EnterpriseObject(key=k, name=k) for k in ("Device", "Node")])
    await db.flush()


async def scope(client, admin, key="ShapeType", subtype=None):
    result = await client.get(f"{BASE}/archimate-ldv/scopes", headers=auth_headers(admin))
    return next(
        s for s in result.json() if s["card_type_key"] == key and s["card_subtype_key"] == subtype
    )


async def test_create_reuse_clear_and_subtype(client, db, admin_user, shape_env):
    headers = auth_headers(admin_user)
    created = await client.post(
        f"{BASE}/types",
        headers=headers,
        json=dict(
            key="ShapeType", label="Hardware", unknown_legacy=True, archimate_shape_choice=choice()
        ),
    )
    assert created.status_code == 201
    initial = await scope(client, admin_user)
    mapping_id = initial["default_mapping_id"]
    assert mapping_id and initial["candidates"] == [
        dict(mapping_id=mapping_id, element_type="Device")
    ]
    for _ in range(2):
        saved = await client.patch(
            f"{BASE}/types/ShapeType",
            headers=headers,
            json=dict(archimate_shape_choice=choice(expected=mapping_id)),
        )
        assert saved.status_code == 200
    assert await db.scalar(select(func.count()).select_from(EnterpriseObjectCardMapping)) == 1
    assert (
        await db.scalar(
            select(func.count())
            .select_from(AuditLogEntry)
            .where(AuditLogEntry.action == "admin.metamodel.enterprise_object.ldv_default_changed")
        )
        == 1
    )
    subtype = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=headers,
        json=dict(
            subtypes=[dict(key="hardware", label="Hardware")],
            archimate_shape_choice=choice("Node", "hardware"),
        ),
    )
    assert subtype.status_code == 200
    assert (await scope(client, admin_user, subtype="hardware"))["default_mapping_id"]
    cleared = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=headers,
        json=dict(archimate_shape_choice=choice(None, expected=mapping_id)),
    )
    assert cleared.status_code == 200
    assert (await scope(client, admin_user))["default_mapping_id"] is None
    assert len((await scope(client, admin_user))["candidates"]) == 1
    assert (await scope(client, admin_user, subtype="hardware"))["default_mapping_id"]


async def test_stale_command_leaves_type_and_mapping_unchanged(client, db, admin_user, shape_env):
    await create_card_type(db, key="ShapeType", label="Original")
    response = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=auth_headers(admin_user),
        json=dict(label="Uncommitted", archimate_shape_choice=choice(expected=str(uuid.uuid4()))),
    )
    assert response.status_code == 409
    assert response.json()["detail"] == dict(
        card_type_key="ShapeType", card_subtype_key=None, candidates=[], default_mapping_id=None
    )
    await db.rollback()
    assert await db.scalar(select(EnterpriseObjectCardMapping.id)) is None


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/types", dict(key="NewType", label="New", archimate_shape_choice=choice(None))),
        ("patch", "/types/Missing", dict(label="Changed", archimate_shape_choice=choice(None))),
        (
            "put",
            "/archimate-ldv/default",
            dict(
                card_type_key="Missing",
                card_subtype_key=None,
                mapping_id=None,
                expected_mapping_id=None,
            ),
        ),
    ],
)
async def test_disabled_module_precedes_target(
    client, db, admin_user, viewer_user, method, path, body
):
    for user, detail in (
        (viewer_user, "Insufficient permissions"),
        (admin_user, "ArchiMate module disabled"),
    ):
        response = await getattr(client, method)(BASE + path, headers=auth_headers(user), json=body)
        assert response.status_code == 403
        assert response.json()["detail"] == detail
    assert await db.scalar(select(CardType).where(CardType.key == "NewType")) is None


@pytest.mark.parametrize(
    "command",
    [
        None,
        {},
        dict(element_key="Device", subtype_key=None),
        choice(""),
        choice("x" * 101),
        choice(subtype=""),
        {**choice(), "extra": True},
    ],
)
async def test_shape_validation(client, db, admin_user, command):
    response = await client.patch(
        f"{BASE}/types/Missing",
        headers=auth_headers(admin_user),
        json=dict(archimate_shape_choice=command),
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][:2] == ["body", "archimate_shape_choice"]


@pytest.mark.parametrize(
    "element,subtype",
    [
        ("Missing", None),
        ("Device", "unknown"),
        ("AndJunction", None),
        ("Custom", None),
        ("Hidden", None),
        ("Locked", None),
    ],
)
async def test_invalid_choices(client, db, admin_user, shape_env, element, subtype):
    await create_card_type(db, key="ShapeType")
    db.add_all(
        [
            EnterpriseObject(key="AndJunction", name="Junction"),
            EnterpriseObject(key="Custom", name="Custom"),
            EnterpriseObject(key="Hidden", name="Hidden", is_hidden=True),
            EnterpriseObject(key="Locked", name="Locked", is_locked=True),
        ]
    )
    await db.flush()
    response = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=auth_headers(admin_user),
        json=dict(archimate_shape_choice=choice(element, subtype)),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Unknown card subtype" if subtype else "Choose an eligible ArchiMate shape"
    )


@pytest.mark.parametrize("guard,status", [("#AaBbCc", 200), ("#000000", 409)])
async def test_guarded_color(client, db, admin_user, guard, status):
    await create_card_type(db, key="ShapeType", color="#aabbcc")
    response = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=auth_headers(admin_user),
        json=dict(color="#112233", expected_color=guard),
    )
    assert response.status_code == status
    if status == 409:
        assert response.json()["detail"] == "type_color_changed"
    else:
        assert response.json()["color"] == "#112233"


@pytest.mark.parametrize(
    "body",
    [
        dict(expected_color="#112233"),
        dict(expected_color=None, color="#112233"),
        dict(expected_color="#abc", color="#112233"),
        dict(expected_color=42, color="#112233"),
    ],
)
async def test_guard_validation(client, admin_user, body):
    response = await client.patch(
        f"{BASE}/types/Missing", headers=auth_headers(admin_user), json=body
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][:2] == ["body", "expected_color"]


async def test_create_rejects_patch_guard(client, admin_user):
    response = await client.post(
        f"{BASE}/types",
        headers=auth_headers(admin_user),
        json=dict(key="ShapeType", label="Shape", color="#112233", expected_color="#112233"),
    )
    assert response.status_code == 422


@pytest.mark.parametrize("method", ["post", "patch"])
async def test_shape_and_type_save_atomically(
    client, app, db, admin_user, shape_env, monkeypatch, method
):
    from fastapi import HTTPException

    from app.database import get_db
    from app.services.archimate import ldv_mapping

    if method == "patch":
        await create_card_type(db, key="ShapeType", label="Original")
    await db.commit()

    async def transactional_db():
        try:
            yield db
        except Exception:
            await db.rollback()
            raise

    app.dependency_overrides[get_db] = transactional_db

    async def failure_after_mapping(*args):
        assert await db.scalar(select(EnterpriseObjectCardMapping.id)) is not None
        raise HTTPException(422, "Injected failure after mapping creation")

    monkeypatch.setattr(ldv_mapping, "replace_ldv_default", failure_after_mapping)
    path = "/types" if method == "post" else "/types/ShapeType"
    response = await getattr(client, method)(
        BASE + path,
        headers=auth_headers(admin_user),
        json=dict(
            key="ShapeType",
            label="Changed",
            subtypes=[dict(key="hardware", label="Hardware")],
            archimate_shape_choice=choice(subtype="hardware"),
        ),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Injected failure after mapping creation"
    stored = await db.scalar(select(CardType).where(CardType.key == "ShapeType"))
    if method == "post":
        assert stored is None
    else:
        assert stored.label == "Original"
        assert stored.subtypes == []
    assert await db.scalar(select(EnterpriseObjectCardMapping.id)) is None
    assert await db.scalar(select(AuditLogEntry.id)) is None


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/types", dict(key="Fresh", label="Fresh", archimate_shape_choice=choice())),
        ("patch", "/types/Missing", dict(archimate_shape_choice=choice())),
    ],
)
async def test_shape_authentication_and_denial(client, viewer_user, method, path, body):
    unauthenticated = await getattr(client, method)(BASE + path, json=body)
    assert unauthenticated.status_code == 401
    denied = await getattr(client, method)(
        BASE + path, json=body, headers=auth_headers(viewer_user)
    )
    assert denied.status_code == 403
    assert denied.json()["detail"] == "Insufficient permissions"


async def test_legacy_presence_and_errors(client, db, admin_user):
    headers = auth_headers(admin_user)
    created = await client.post(
        f"{BASE}/types",
        headers=headers,
        json=dict(key="ShapeType", label="Legacy", unknown_legacy=True, description="Old"),
    )
    assert created.status_code == 201
    assert (
        await client.post(
            f"{BASE}/types", headers=headers, json=dict(key="ShapeType", label="Duplicate")
        )
    ).status_code == 400
    saved = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=headers,
        json=dict(description=None, translations=None, unknown_legacy=True, color="#112233"),
    )
    assert saved.status_code == 200
    assert saved.json()["description"] is None
    assert saved.json()["translations"] == {}
    assert saved.json()["label"] == "Legacy"
    assert (
        await client.patch(f"{BASE}/types/Missing", headers=headers, json={})
    ).status_code == 404


async def test_combined_write_read_shaping_after_eligibility_change(
    client, db, admin_user, viewer_user, shape_env
):
    headers = auth_headers(admin_user)
    response = await client.post(
        f"{BASE}/types",
        headers=headers,
        json=dict(
            key="ShapeType",
            label="Shape",
            subtypes=[dict(key="hardware", label="Hardware")],
            archimate_shape_choice=choice(subtype="hardware"),
        ),
    )
    assert response.status_code == 201
    mapping_id = (await scope(client, admin_user, subtype="hardware"))["default_mapping_id"]
    obj = await db.scalar(select(EnterpriseObject).where(EnterpriseObject.key == "Device"))
    obj.is_hidden = True
    await db.flush()
    reader_scopes = await client.get(
        f"{BASE}/archimate-ldv/scopes", headers=auth_headers(viewer_user)
    )
    tier = next(s for s in reader_scopes.json() if s["card_type_key"] == "ShapeType")
    assert tier == dict(
        card_type_key="ShapeType",
        card_subtype_key="hardware",
        candidates=[],
        default_mapping_id=None,
    )
    assert mapping_id not in reader_scopes.text
    assert (await scope(client, admin_user, subtype="hardware"))["default_mapping_id"] == mapping_id
    for reader, is_default in ((viewer_user, False), (admin_user, True)):
        registry = await client.get(
            f"{BASE}/enterprise-objects?include_hidden=true", headers=auth_headers(reader)
        )
        device = next(o for o in registry.json() if o["key"] == "Device")
        mapping = next(m for m in device["card_mappings"] if m["id"] == mapping_id)
        assert mapping["is_ldv_default"] is is_default
    # An unavailable stored preference can still be cleared without dropping the tier.
    cleared = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=headers,
        json=dict(archimate_shape_choice=choice(None, "hardware", mapping_id)),
    )
    assert cleared.status_code == 200
    assert (await scope(client, admin_user, subtype="hardware"))["default_mapping_id"] is None


@pytest.mark.parametrize("flag", ["is_hidden", "is_locked"])
async def test_native_shape_must_remain_editable(client, db, admin_user, shape_env, flag):
    await create_card_type(db, key="ShapeType")
    obj = await db.scalar(select(EnterpriseObject).where(EnterpriseObject.key == "Device"))
    setattr(obj, flag, True)
    await db.flush()
    for method, path, body in [
        ("post", "/types", dict(key="FreshShape", label="New", archimate_shape_choice=choice())),
        ("patch", "/types/ShapeType", dict(archimate_shape_choice=choice())),
    ]:
        response = await getattr(client, method)(
            BASE + path, headers=auth_headers(admin_user), json=body
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "Choose an eligible ArchiMate shape"


def test_openapi_optional_commands_are_not_nullable(app):
    schemas = app.openapi()["components"]["schemas"]
    for name in ("MetamodelTypeCreateRequest", "MetamodelTypePatchRequest"):
        model = schemas[name]
        field = model["properties"]["archimate_shape_choice"]
        assert field["$ref"].endswith("/ArchimateShapeChoice")
        assert "default" not in field
        assert "archimate_shape_choice" not in model.get("required", [])
    guard = schemas["MetamodelTypePatchRequest"]["properties"]["expected_color"]
    assert guard["type"] == "string"
    assert "default" not in guard
    nested = schemas["ArchimateShapeChoice"]
    assert set(nested["required"]) == {"subtype_key", "element_key", "expected_default_mapping_id"}
    assert nested["additionalProperties"] is False


async def test_key_only_legacy_subtype_create_reuse_and_clear(client, db, admin_user, shape_env):
    headers = auth_headers(admin_user)
    created = await client.post(
        f"{BASE}/types",
        headers=headers,
        json=dict(
            key="ShapeType",
            label="Shape",
            subtypes=[{"key": "legacy"}],
            archimate_shape_choice=choice(subtype="legacy"),
        ),
    )
    assert created.status_code == 201
    initial = await scope(client, admin_user, subtype="legacy")
    mapping_id = initial["default_mapping_id"]
    for element in ("Device", "Node", None):
        saved = await client.patch(
            f"{BASE}/types/ShapeType",
            headers=headers,
            json=dict(archimate_shape_choice=choice(element, "legacy", mapping_id)),
        )
        assert saved.status_code == 200
        mapping_id = (await scope(client, admin_user, subtype="legacy"))["default_mapping_id"]
    assert mapping_id is None
    entries = (
        await db.scalars(
            select(AuditLogEntry).where(
                AuditLogEntry.action == "admin.metamodel.enterprise_object.ldv_default_changed"
            )
        )
    ).all()
    assert len(entries) == 3
    assert all(entry.details["context"]["subtype"] == "legacy" for entry in entries)


@pytest.mark.parametrize("extra", [{}, {"label": "Renamed"}])
async def test_guarded_color_case_only_has_no_color_audit(client, db, admin_user, extra):
    await create_card_type(db, key="ShapeType", color="#aabbcc")
    response = await client.patch(
        f"{BASE}/types/ShapeType",
        headers=auth_headers(admin_user),
        json={"color": "#AaBbCc", "expected_color": "#AABBCC", **extra},
    )
    assert response.status_code == 200
    assert response.json()["color"] == "#aabbcc"
    entry = await db.scalar(select(AuditLogEntry))
    if extra:
        assert response.json()["label"] == "Renamed"
        assert set(entry.details["changes"]) == {"label"}
    else:
        assert entry is None


async def test_stale_default_precedes_locked_choice(client, db, admin_user, shape_env):
    await create_card_type(db, key="ShapeType")
    locked = await db.scalar(select(EnterpriseObject).where(EnterpriseObject.key == "Device"))
    locked.is_locked = True
    mapping = EnterpriseObjectCardMapping(enterprise_object_key="Device", card_type_key="ShapeType")
    db.add(mapping)
    await db.flush()
    body = dict(
        card_type_key="ShapeType",
        card_subtype_key=None,
        mapping_id=str(mapping.id),
        expected_mapping_id=str(uuid.uuid4()),
    )
    stale = await client.put(
        f"{BASE}/archimate-ldv/default", headers=auth_headers(admin_user), json=body
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["card_type_key"] == "ShapeType"
    assert stale.json()["detail"]["default_mapping_id"] is None
    rejected = await client.put(
        f"{BASE}/archimate-ldv/default",
        headers=auth_headers(admin_user),
        json={**body, "expected_mapping_id": None},
    )
    assert rejected.status_code == 422
