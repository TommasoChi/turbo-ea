"""Catalogue profiles preserve authorization, legacy requests and atomic writes."""

import pytest
from sqlalchemy import func, select

from app.models.app_settings import AppSettings
from app.models.archimate_viewpoint import (
    ArchimateViewpoint,
    ArchimateViewpointExample,
    ArchimateViewpointObject,
)
from app.models.audit_log import AuditLogEntry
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
    db.add(EnterpriseObject(key="Device", name="Device", layer="technology"))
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
    ("POST", "/metamodel/viewpoints/profile/objects", {"enterprise_object_key": "Device"}),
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
    before = await db.scalar(select(func.count()).select_from(AuditLogEntry))
    response = await client.request(
        method,
        BASE + path + ("&" if "?" in path else "?") + query,
        json=body,
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert await db.scalar(select(func.count()).select_from(AuditLogEntry)) == before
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
async def test_misplaced_catalogue_body(client, admin_user, catalogue, method, path, body):
    path = BASE + path.format(**catalogue)
    response = await client.request(
        method,
        path,
        json={**(body or {}), "archimate_version": "3.2"},
        headers=auth_headers(admin_user),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "archimate_version_invalid"


@pytest.mark.parametrize("version", [None, "3.2"])
@pytest.mark.parametrize("case_index", range(len(CASES)))
async def test_native_and_legacy_commands(client, admin_user, catalogue, version, case_index):
    method, path, body = CASES[case_index]
    path = BASE + path.format(**catalogue)
    if version:
        path += ("&" if "?" in path else "?") + "archimate_version=" + version
    response = await client.request(method, path, json=body, headers=auth_headers(admin_user))
    expected = 204 if method == "DELETE" and case_index != 11 else 201 if method == "POST" else 200
    if case_index == 9:
        expected = 409  # Existing association retains its existing conflict response.
    assert response.status_code == expected, response.text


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
        import json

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
