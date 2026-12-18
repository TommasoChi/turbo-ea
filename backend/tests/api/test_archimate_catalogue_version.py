"""Catalogue profiles preserve authorization, legacy requests and atomic writes."""

import json

import pytest
from sqlalchemy import delete, func, insert, select

from app.models.app_settings import AppSettings
from app.models.archimate_viewpoint import (
    ArchimateViewpoint,
    ArchimateViewpointExample,
    ArchimateViewpointObject,
)
from app.models.audit_log import AuditLogEntry
from app.models.card_type import CardType
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from tests.conftest import auth_headers, create_card_type

BASE = "/api/v1"
XML = (
    '<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/" identifier="id-1">'
    '<name xml:lang="en">Example</name></model>'
)


@pytest.fixture
async def catalogue(db):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await create_card_type(db, key="ProfileType", label="Original")
    db.add_all(
        [
            EnterpriseObject(key="Device", name="Device", layer="technology"),
            EnterpriseObject(key="Node", name="Node", layer="technology"),
        ]
    )
    db.add(
        ArchimateViewpoint(key="profile", name="Profile", layer="technology", domains=["business"])
    )
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        enterprise_object_key="Device", card_type_key="ProfileType"
    )
    example = ArchimateViewpointExample(viewpoint_key="profile", name="Example", exchange_xml=XML)
    db.add_all(
        [
            mapping,
            example,
            ArchimateViewpointObject(viewpoint_key="profile", enterprise_object_key="Device"),
        ]
    )
    await db.flush()
    return {"mapping": str(mapping.id), "example": str(example.id)}


CASES = [
    ("GET", "/metamodel/enterprise-objects", None),
    ("POST", "/metamodel/enterprise-objects", {"key": "Custom", "name": "Custom"}),
    ("PATCH", "/metamodel/enterprise-objects/Device", {"name": "Changed"}),
    (
        "POST",
        "/metamodel/enterprise-objects/Device/card-mappings",
        {"card_type_key": "ProfileType", "card_subtype_key": "other"},
    ),
    ("DELETE", "/metamodel/enterprise-objects/Device/card-mappings/{mapping}", None),
    ("GET", "/metamodel/viewpoints", None),
    ("GET", "/metamodel/viewpoints/profile", None),
    ("POST", "/metamodel/viewpoints", {"key": "custom", "name": "Custom", "layer": "business"}),
    ("PATCH", "/metamodel/viewpoints/profile", {"name": "Changed"}),
    ("POST", "/metamodel/viewpoints/profile/objects", {"enterprise_object_key": "Node"}),
    ("DELETE", "/metamodel/viewpoints/profile/objects/Device", None),
    ("DELETE", "/metamodel/viewpoints/profile", None),
    ("POST", "/metamodel/viewpoints/profile/examples", {"name": "Upload", "xml": XML}),
    ("DELETE", "/metamodel/viewpoints/profile/examples/{example}", None),
    ("GET", "/metamodel/archimate-ldv/scopes", None),
    (
        "PUT",
        "/metamodel/archimate-ldv/default",
        {
            "card_type_key": "ProfileType",
            "card_subtype_key": None,
            "mapping_id": None,
            "expected_mapping_id": None,
        },
    ),
    ("GET", "/diagrams/viewpoints-for-tab?tab=technology", None),
    ("GET", "/diagrams/viewpoints-for-tab/profile/suggested-cards?tab=technology", None),
    ("GET", "/diagrams/viewpoints-for-tab/profile/examples/{example}", None),
    ("GET", "/archimate/dependency-view/viewpoints", None),
]


CATALOGUE_MODELS = (
    EnterpriseObject,
    ArchimateViewpoint,
    EnterpriseObjectCardMapping,
    ArchimateViewpointObject,
    ArchimateViewpointExample,
    CardType,
    AuditLogEntry,
)


async def catalogue_snapshot(db):
    return {
        model: [dict(row) for row in (await db.execute(select(*model.__table__.c))).mappings()]
        for model in CATALOGUE_MODELS
    }


def comparable(value, generated_ids=None):
    """Normalize declared generated IDs/timestamps; preserve references and array order."""
    from uuid import UUID

    generated_ids = generated_ids or {}
    if isinstance(value, dict):
        return {
            key: comparable(item, generated_ids)
            for key, item in value.items()
            if key not in ("created_at", "updated_at", "occurred_at")
        }
    if isinstance(value, list):
        return [comparable(item, generated_ids) for item in value]
    if isinstance(value, UUID):
        value = str(value)
    if isinstance(value, str):
        return generated_ids.get(value, value)
    return value


def generated_identifiers(original, state):
    result = {}
    for model, rows in state.items():
        existing_ids = {row["id"] for row in original[model]}
        created = sorted(
            (row for row in rows if row["id"] not in existing_ids),
            key=lambda row: json.dumps(
                comparable({key: value for key, value in row.items() if key != "id"}),
                sort_keys=True,
                default=str,
            ),
        )
        result.update(
            {
                str(row["id"]): f"<{model.__tablename__}:{index}>"
                for index, row in enumerate(created)
            }
        )
    return result


@pytest.mark.parametrize("method,path,body", CASES)
@pytest.mark.parametrize(
    "query,detail",
    [
        ("archimate_version=4.0", "archimate_version_unavailable"),
        ("archimate_version=3.2&archimate_version=3.2", "archimate_version_invalid"),
    ],
)
async def test_catalogue_profile_matrix(
    client, db, admin_user, catalogue, method, path, body, query, detail
):
    path = path.format(**catalogue)
    before = await catalogue_snapshot(db)
    response = await client.request(
        method,
        BASE + path + ("&" if "?" in path else "?") + query,
        json=body,
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert await catalogue_snapshot(db) == before
    result = await client.get(
        BASE + "/metamodel/viewpoints/profile", headers=auth_headers(admin_user)
    )
    assert result.json()["name"] == "Profile"


@pytest.mark.parametrize("method,path,body", [c for c in CASES if c[0] == "GET"])
async def test_legacy_and_explicit_reads(client, admin_user, catalogue, method, path, body):
    path = BASE + path.format(**catalogue)
    legacy = await client.get(path, headers=auth_headers(admin_user))
    native = await client.get(
        path + ("&" if "?" in path else "?") + "archimate_version=3.2",
        headers=auth_headers(admin_user),
    )
    assert (native.status_code, native.json()) == (legacy.status_code, legacy.json())
    assert native.status_code == 200


@pytest.mark.parametrize("method", ["POST", "PATCH"])
@pytest.mark.parametrize(
    "version,detail",
    [
        ("4.0", "archimate_version_unavailable"),
        (None, "archimate_version_invalid"),
        (32, "archimate_version_invalid"),
        ({"bad": True}, "archimate_version_invalid"),
    ],
)
async def test_choice_rejects_whole_type_write(
    client, db, admin_user, catalogue, method, version, detail
):
    headers = auth_headers(admin_user)
    persisted = await catalogue_snapshot(db)
    original = (await client.get(BASE + "/metamodel/types/ProfileType", headers=headers)).json()
    shape = dict(
        subtype_key=None,
        element_key="Device",
        expected_default_mapping_id=None,
        archimate_version=version,
    )
    body = dict(
        key="NewProfileType", label="Changed", color="#123456", archimate_shape_choice=shape
    )
    path = "/metamodel/types" + ("/ProfileType" if method == "PATCH" else "")
    response = await client.request(method, BASE + path, json=body, headers=headers)
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    current = (await client.get(BASE + "/metamodel/types/ProfileType", headers=headers)).json()
    assert current == original
    assert await catalogue_snapshot(db) == persisted
    assert (
        await client.get(BASE + "/metamodel/types/NewProfileType", headers=headers)
    ).status_code == 404
    assert await db.scalar(select(func.count()).select_from(EnterpriseObjectCardMapping)) == 1


async def test_delete_target_and_permission_precedence(
    client, db, admin_user, viewer_user, catalogue
):
    path = BASE + "/metamodel/viewpoints/profile?archimate_version=4.0"
    denied = await client.delete(path, headers=auth_headers(viewer_user))
    assert denied.status_code == 403
    missing = await client.delete(
        path.replace("profile?", "missing?"), headers=auth_headers(admin_user)
    )
    assert missing.status_code == 404
    target = await db.scalar(select(ArchimateViewpoint).where(ArchimateViewpoint.key == "profile"))
    target.is_hidden = True
    await db.flush()
    hidden = await client.delete(path, headers=auth_headers(admin_user))
    assert (hidden.status_code, hidden.json()["detail"]) == (422, "archimate_version_unavailable")
    misplaced = await client.request(
        "DELETE",
        path.split("?")[0],
        json={"archimate_version": "3.2"},
        headers=auth_headers(admin_user),
    )
    assert (misplaced.status_code, misplaced.json()["detail"]) == (422, "archimate_version_invalid")
    malformed = await client.patch(
        BASE + "/metamodel/types/ProfileType",
        json={
            "archimate_shape_choice": {
                "subtype_key": None,
                "element_key": "Device",
                "expected_default_mapping_id": None,
                "archimate_version": {"bad": True},
            }
        },
        headers=auth_headers(viewer_user),
    )
    assert malformed.status_code == 403


async def test_module_off_and_domains_keep_existing_gates(
    client, db, admin_user, viewer_user, catalogue
):
    headers = auth_headers(admin_user)
    picker = await client.get(
        BASE + "/diagrams/viewpoints-for-tab?tab=technology&archimate_version=3.2", headers=headers
    )
    assert "profile" in {v["key"] for v in picker.json()}
    gallery = await client.get(
        BASE + "/metamodel/viewpoints?archimate_version=3.2", headers=headers
    )
    assert next(v for v in gallery.json() if v["key"] == "profile")["domains"] == ["business"]
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    for query in ("", "?archimate_version=3.2"):
        assert (
            await client.get(
                BASE + "/metamodel/viewpoints" + query, headers=auth_headers(viewer_user)
            )
        ).json() == gallery.json()
        assert (
            await client.get(
                BASE + "/archimate/dependency-view/viewpoints" + query,
                headers=auth_headers(viewer_user),
            )
        ).status_code == 403
    metadata = await client.patch(
        BASE + "/metamodel/types/ProfileType", json={"label": "Allowed"}, headers=headers
    )
    assert metadata.status_code == 200
    for version in ("3.2", "4.0"):
        shape = dict(
            subtype_key=None,
            element_key="Device",
            expected_default_mapping_id=None,
            archimate_version=version,
        )
        assert (
            await client.patch(
                BASE + "/metamodel/types/ProfileType",
                json={"archimate_shape_choice": shape},
                headers=headers,
            )
        ).status_code == 403


@pytest.mark.parametrize("method,path,body", CASES)
async def test_misplaced_catalogue_body(client, db, admin_user, catalogue, method, path, body):
    before = await catalogue_snapshot(db)
    path = BASE + path.format(**catalogue)
    response = await client.request(
        method,
        path,
        json={**(body or {}), "archimate_version": "3.2"},
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "archimate_version_invalid"
    assert await catalogue_snapshot(db) == before


@pytest.mark.parametrize("case_index", range(len(CASES)))
async def test_native_and_legacy_commands(client, db, admin_user, catalogue, case_index):
    method, path, body = CASES[case_index]
    if case_index == 15:
        body = {**body, "mapping_id": catalogue["mapping"]}
    path = BASE + path.format(**catalogue)
    headers = auth_headers(admin_user)
    await db.commit()
    original = await catalogue_snapshot(db)
    outcomes = []
    for query in ("", ("&" if "?" in path else "?") + "archimate_version=3.2"):
        response = await client.request(method, path + query, json=body, headers=headers)
        expected = (
            204 if method == "DELETE" and case_index != 11 else 201 if method == "POST" else 200
        )
        assert response.status_code == expected, response.text
        state = await catalogue_snapshot(db)
        generated_ids = generated_identifiers(original, state)
        outcomes.append(
            (
                response.status_code,
                comparable(response.json(), generated_ids) if response.content else None,
                {
                    model.__tablename__: sorted(
                        (comparable(row, generated_ids) for row in rows),
                        key=lambda row: json.dumps(row, sort_keys=True, default=str),
                    )
                    for model, rows in state.items()
                },
            )
        )
        # Restore the identical fixture through ORM statements before the other carrier.
        for model in reversed(CATALOGUE_MODELS):
            if model is not CardType:
                await db.execute(delete(model))
        for model in CATALOGUE_MODELS:
            if model is not CardType and original[model]:
                await db.execute(insert(model), original[model])
        await db.commit()
        db.expire_all()
    assert outcomes[0] == outcomes[1]


@pytest.mark.parametrize("method", ["POST", "PATCH"])
async def test_top_level_type_version_is_not_metadata(client, admin_user, catalogue, method):
    path = BASE + "/metamodel/types" + ("/ProfileType" if method == "PATCH" else "")
    result = await client.request(
        method,
        path,
        json={"key": "NewType", "label": "Changed", "archimate_version": "3.2"},
        headers=auth_headers(admin_user),
    )
    assert (result.status_code, result.json()["detail"]) == (422, "archimate_version_invalid")


def test_openapi_documents_conditional_native_fields_and_version_errors():
    from app.main import app

    document = app.openapi()
    for path, method, code in [
        ("/api/v1/diagrams", "get", "200"),
        ("/api/v1/diagrams", "post", "201"),
        ("/api/v1/diagrams/{diagram_id}", "get", "200"),
        ("/api/v1/diagrams/{diagram_id}", "patch", "200"),
    ]:
        response = document["paths"][path][method]["responses"]
        assert "archimate_version" in json.dumps(response[code])
        assert "archimate_version_invalid" in json.dumps(response["422"])
    assert "archimate_version_immutable" in str(
        document["paths"]["/api/v1/diagrams/{diagram_id}"]["patch"]["responses"]["422"]
    )


async def test_disabled_module_blocks_native_creation_defaults_and_dry_run(
    client, db, admin_user, catalogue
):
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    headers = auth_headers(admin_user)
    for version in ({}, {"archimate_version": "3.2"}, {"archimate_version": "4.0"}):
        for dry_run in (False, True):
            response = await client.post(
                BASE + "/diagrams",
                headers=headers,
                json={
                    "name": "Blocked",
                    "kind": "archimate",
                    "viewpoint_key": "profile",
                    "data": {"format": "archimate-exchange-3.1", "xml": XML},
                    "dry_run": dry_run,
                    **version,
                },
            )
            assert response.status_code == 403
    for query in ("", "?archimate_version=3.2", "?archimate_version=4.0"):
        response = await client.put(
            BASE + "/metamodel/archimate-ldv/default" + query,
            headers=headers,
            json={
                "card_type_key": "ProfileType",
                "card_subtype_key": None,
                "mapping_id": None,
                "expected_mapping_id": None,
            },
        )
        assert response.status_code == 403


async def test_organization_field_permission_precedes_profile(client, db, catalogue):
    from tests.conftest import create_role, create_user

    await create_role(
        db, key="metamodel-editor", label="Editor", permissions={"admin.metamodel": True}
    )
    actor = await create_user(db, email="metamodel-editor@test.com", role="metamodel-editor")
    await create_card_type(db, key="Organization", label="Organization")
    result = await client.patch(
        BASE + "/metamodel/types/Organization",
        headers=auth_headers(actor),
        json={
            "stakeholder_roles": [],
            "archimate_shape_choice": {
                "subtype_key": None,
                "element_key": "Device",
                "expected_default_mapping_id": None,
                "archimate_version": "4.0",
            },
        },
    )
    assert result.status_code == 403


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", "/metamodel/viewpoints", {"key": "bad", "name": "Bad"}),
        ("POST", "/metamodel/enterprise-objects", {"key": "bad"}),
        ("PATCH", "/metamodel/viewpoints/missing", {"name": []}),
        ("PATCH", "/metamodel/enterprise-objects/missing", {"name": []}),
        ("POST", "/metamodel/enterprise-objects/missing/card-mappings", {"card_type_key": []}),
        ("POST", "/metamodel/viewpoints/missing/objects", {"enterprise_object_key": []}),
        ("POST", "/metamodel/viewpoints/missing/examples", {"name": []}),
    ],
)
async def test_malformed_commands_preserve_authorization_and_target(
    client, db, admin_user, viewer_user, catalogue, method, path, body
):
    before = await catalogue_snapshot(db)
    body = {**body, "archimate_version": "4.0"}
    denied = await client.request(method, BASE + path, json=body, headers=auth_headers(viewer_user))
    assert denied.status_code == 403
    authorized = await client.request(
        method, BASE + path, json=body, headers=auth_headers(admin_user)
    )
    assert authorized.status_code == (404 if "missing" in path else 422)
    body.pop("archimate_version")
    existing_path = path.replace("missing", "Device" if "enterprise-objects" in path else "profile")
    validation = await client.request(
        method, BASE + existing_path, json=body, headers=auth_headers(admin_user)
    )
    assert validation.status_code == 422
    assert isinstance(validation.json()["detail"], list)
    assert await catalogue_snapshot(db) == before


@pytest.mark.parametrize("error", [ValueError("large integer"), RecursionError("deep JSON")])
async def test_optional_body_inspection_is_non_rejecting(error):
    from unittest.mock import AsyncMock

    from app.schemas.archimate_catalogue import has_body_version

    request = AsyncMock()
    request.json.side_effect = error
    assert await has_body_version(request) is False


def test_catalogue_openapi_does_not_advertise_immutable_or_detail_fields_on_lists():
    from app.main import app

    document = app.openapi()
    for path in ("/api/v1/metamodel/viewpoints", "/api/v1/diagrams/viewpoints-for-tab"):
        assert "archimate_version_immutable" not in str(document["paths"][path]["get"]["responses"])
    for path in ("/api/v1/diagrams", "/api/v1/diagrams/{diagram_id}"):
        description = document["paths"][path]["get"]["responses"]["200"]["description"]
        assert "dry-run" not in description
    assert (
        "native_can_write"
        not in document["paths"]["/api/v1/diagrams"]["get"]["responses"]["200"]["description"]
    )


def test_comparable_preserves_existing_references_and_business_array_order():
    from uuid import UUID

    first = UUID("00000000-0000-0000-0000-000000000001")
    second = UUID("00000000-0000-0000-0000-000000000002")
    assert comparable({"mapping_id": first}) != comparable({"mapping_id": second})
    assert comparable({"domains": ["business", "technology"]}) != comparable(
        {"domains": ["technology", "business"]}
    )

    generated_ids = {str(second): "<new:0>"}
    assert comparable({"id": second, "mapping_id": first}, generated_ids) == {
        "id": "<new:0>",
        "mapping_id": str(first),
    }
    original = {EnterpriseObject: [{"id": first, "name": "Fixture"}]}
    state = {
        EnterpriseObject: [{"id": second, "name": "Created"}, {"id": first, "name": "Fixture"}]
    }
    identifiers = generated_identifiers(original, state)
    assert str(first) not in identifiers
    assert identifiers == {str(second): "<enterprise_objects:0>"}


@pytest.mark.parametrize("body", [{}, {"name": "Changed"}, [], None, "text"])
async def test_optional_catalogue_body_without_profile(body):
    from starlette.requests import Request

    from app.schemas.archimate_catalogue import has_body_version

    async def receive():
        return {"type": "http.request", "body": json.dumps(body).encode()}

    assert await has_body_version(Request({"type": "http"}, receive)) is False


def test_deferred_catalogue_validation_preserves_body_location():
    from fastapi.exceptions import RequestValidationError

    from app.schemas.archimate_catalogue import EnterpriseObjectCreate

    command = EnterpriseObjectCreate.model_validate({"key": "Custom", "name": []})
    with pytest.raises(RequestValidationError) as exc:
        command.validated_body()
    assert [error["loc"] for error in exc.value.errors()] == [("body", "name")]
    assert exc.value.errors()[0]["type"] == "string_type"


def test_native_version_schema_removes_only_default_idempotently():
    from app.schemas.diagrams import _native_version_schema

    schema = {"type": "string", "description": "Native profile", "examples": ["3.2"]}
    expected = dict(schema)
    schema["default"] = "3.2"
    _native_version_schema(schema)
    assert schema == expected
    _native_version_schema(schema)
    assert schema == expected


async def test_native_catalogue_edits_leave_foreign_rows_intact(client, db, admin_user, catalogue):
    headers = auth_headers(admin_user)
    foreign = EnterpriseObject(
        archimate_version="4.0", key="Device", name="Foreign", layer="business"
    )
    db.add(foreign)
    await db.flush()
    mapping = EnterpriseObjectCardMapping(
        archimate_version="4.0",
        enterprise_object_key="Device",
        card_type_key="ProfileType",
        is_ldv_default=True,
    )
    db.add(mapping)
    await db.flush()
    path = BASE + "/metamodel/enterprise-objects"
    response = await client.get(path, headers=headers)
    assert response.status_code == 200
    assert "Foreign" not in response.text and str(mapping.id) not in response.text
    changed = await client.patch(path + "/Device", headers=headers, json={"name": "Native"})
    assert changed.status_code == 200 and changed.json()["name"] == "Native"
    refused = await client.delete(f"{path}/Device/card-mappings/{mapping.id}", headers=headers)
    assert refused.status_code == 404
    await db.refresh(foreign)
    await db.refresh(mapping)
    assert foreign.name == "Foreign" and mapping.is_ldv_default


async def test_native_relation_contract_ignores_retained_columns(client, db, admin_user):
    from app.models.archimate_relation_mapping import ArchimateRelationMapping
    from app.models.relation_type import RelationType
    from tests.conftest import create_relation_type

    rt = await create_relation_type(db, key="legacy")
    rt.archimate_type = "Access"
    rt.archimate_access = "crud"
    rt.archimate_reversed = True
    other = ArchimateRelationMapping(
        relation_type_id=rt.id,
        archimate_version="4.0",
        relationship="access",
        inverse=False,
        access_mode="Read",
    )
    db.add(other)
    await db.flush()
    legacy = RelationType.__table__
    await db.execute(
        legacy.update()
        .where(legacy.c.id == rt.id)
        .values(archimate_type="Serving", archimate_access=None, archimate_reversed=False)
    )
    db.expire(rt)
    headers = auth_headers(admin_user)
    path = BASE + "/metamodel/relation-types"
    response = await client.get(path, headers=headers)
    assert response.status_code == 200
    row = next(r for r in response.json() if r["key"] == "legacy")
    assert (row["archimate_type"], row["archimate_access"], row["archimate_reversed"]) == (
        "Access",
        "crud",
        True,
    )
    result = await client.patch(
        path + "/legacy", headers=headers, json={"archimate_access": "Write"}
    )
    assert result.status_code == 200 and result.json()["archimate_access"] == "Write"
    await db.refresh(other)
    assert (other.relationship, other.access_mode, other.inverse) == ("access", "Read", False)
    assert (
        await db.execute(
            select(
                legacy.c.archimate_type, legacy.c.archimate_access, legacy.c.archimate_reversed
            ).where(legacy.c.key == "legacy")
        )
    ).one() == ("Serving", None, False)
