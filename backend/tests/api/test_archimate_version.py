"""Native language metadata is immutable and independent of Exchange data."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.models.diagram import Diagram
from app.models.event import Event
from app.schemas.archimate_ldv import LdvDiagramCreate
from app.services.archimate.ldv_creation import prepare_ldv_document
from tests.archimate_ldv_support import setup_ldv_snapshot
from tests.conftest import auth_headers


async def test_native_profile_contract(client, db):
    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    xml = prepare_ldv_document(LdvDiagramCreate.model_validate(review)).xml
    payload = dict(
        name="Native",
        kind="archimate",
        viewpoint_key="ldv",
        data={"format": "archimate-exchange-3.1", "xml": xml},
    )
    for version in ({}, {"archimate_version": "3.2"}):
        preview = await client.post(
            "/api/v1/diagrams", headers=headers, json=payload | version | {"dry_run": True}
        )
        assert preview.status_code == 201, preview.text
        assert preview.json()["archimate_version"] == "3.2"
        created = await client.post("/api/v1/diagrams", headers=headers, json=payload | version)
        assert created.status_code == 201, created.text
        assert created.json()["archimate_version"] == "3.2"
        path = f"/api/v1/diagrams/{created.json()['id']}"
        detail = await client.get(path, headers=headers)
        assert detail.json()["archimate_version"] == "3.2"
        assert "archimate_version" not in detail.json()["data"]
        saved = await client.patch(path, headers=headers, json={"name": "Renamed"})
        assert saved.status_code == 200, saved.text
        assert saved.json()["archimate_version"] == "3.2"
    listing = await client.get("/api/v1/diagrams?kind=archimate", headers=headers)
    assert all(row["archimate_version"] == "3.2" for row in listing.json())
    drawio = await client.post("/api/v1/diagrams", headers=headers, json={"name": "DrawIO"})
    assert "archimate_version" not in drawio.json()
    events = (await db.scalars(select(Event))).all()
    assert all("archimate_version" not in (event.data or {}) for event in events)


@pytest.mark.parametrize(
    "value,detail",
    [
        (None, "invalid"),
        ("", "invalid"),
        (32, "invalid"),
        (True, "invalid"),
        ("unknown", "invalid"),
        ("4.0", "unavailable"),
    ],
)
async def test_version_error_order(client, db, value, detail):
    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    xml = prepare_ldv_document(LdvDiagramCreate.model_validate(review)).xml
    payload = dict(
        name="Native",
        kind="archimate",
        viewpoint_key="ldv",
        data={"format": "archimate-exchange-3.1", "xml": xml},
    )
    before = await db.scalar(select(func.count()).select_from(Diagram))
    rejected = await client.post(
        "/api/v1/diagrams", headers=headers, json=payload | {"archimate_version": value}
    )
    assert (rejected.status_code, rejected.json()["detail"]) == (422, f"archimate_version_{detail}")
    assert await db.scalar(select(func.count()).select_from(Diagram)) == before
    created = await client.post("/api/v1/diagrams", headers=headers, json=payload)
    path = f"/api/v1/diagrams/{created.json()['id']}"
    immutable = await client.patch(path, headers=headers, json={"archimate_version": value})
    assert (immutable.status_code, immutable.json()["detail"]) == (
        422,
        "archimate_version_immutable",
    )
    for query, changes in [
        ("?archimate_version=3.2", {}),
        ("?archimate_version=3.2&archimate_version=3.2", {}),
        ("", {"data": payload["data"] | {"archimate_version": value}}),
        ("", {"kind": "drawio", "data": {}, "archimate_version": value}),
    ]:
        wrong = await client.post(
            "/api/v1/diagrams" + query, headers=headers, json=payload | changes
        )
        assert (wrong.status_code, wrong.json()["detail"]) == (422, "archimate_version_invalid")
    unauth = await client.post("/api/v1/diagrams", json=payload | {"archimate_version": value})
    assert unauth.status_code == 401


async def test_persisted_version_fails_closed(client, db, monkeypatch):
    from sqlalchemy import event
    from sqlalchemy.orm.attributes import set_committed_value

    from app.api.v1 import archimate, diagrams

    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    ldv_path = "/api/v1/archimate/dependency-view/diagrams"
    created = await client.post(ldv_path, headers=headers, json=review)
    path = f"/api/v1/diagrams/{created.json()['id']}"
    before = await client.get(path, headers=headers)
    row = await db.get(Diagram, before.json()["id"])
    original_xml = row.data["xml"]
    original_events = await db.scalar(select(func.count()).select_from(Event))

    def unsupported(target, *_args):
        if target.id == row.id:
            set_committed_value(target, "archimate_version", "4.0")

    def engine_forbidden(*_args, **_kwargs):
        pytest.fail("Unsupported stored language reached the 3.2 engine")

    event.listen(Diagram, "refresh", unsupported)
    event.listen(Diagram, "load", unsupported)
    unsupported(row)
    monkeypatch.setattr(diagrams, "ensure_valid_archimate", engine_forbidden)
    monkeypatch.setattr(archimate, "prepare_ldv_document", engine_forbidden)
    sync = {
        "snapshot_xml": original_xml,
        "expected_digest": before.json()["content_digest"],
        "choices": [],
    }
    try:
        requests = [
            await client.get(path, headers=headers),
            await client.patch(path, headers=headers, json={"name": "Forbidden"}),
            await client.post(ldv_path, headers=headers, json=review),
            await client.post(
                f"/api/v1/archimate/diagrams/{row.id}/sync/preview", headers=headers, json=sync
            ),
            await client.post(
                f"/api/v1/archimate/diagrams/{row.id}/sync/apply",
                headers=headers,
                json=sync
                | {
                    "submission_uuid": str(uuid4()),
                    "review_fingerprint": "a" * 64,
                    "selected_operation_ids": ["a" * 64],
                    "choices": [{"subject_id": "n", "action": "refresh_name"}],
                },
            ),
        ]
        assert [(r.status_code, r.json()["detail"]) for r in requests] == [
            (409, "archimate_version_unavailable")
        ] * len(requests)
        assert row.name == review["name"] and row.data["xml"] == original_xml
        assert await db.scalar(select(func.count()).select_from(Event)) == original_events
        assert not db.dirty
    finally:
        event.remove(Diagram, "refresh", unsupported)
        event.remove(Diagram, "load", unsupported)
        set_committed_value(row, "archimate_version", "3.2")


def test_version_capture_and_public_schema():
    from fastapi import HTTPException
    from starlette.requests import Request

    from app.schemas.archimate_version import collect_version_query, resolve_version_query
    from app.schemas.diagrams import DiagramCreate, DiagramUpdate

    assert "archimate_version" not in DiagramUpdate.model_json_schema()["properties"]
    assert DiagramCreate.model_json_schema()["properties"]["archimate_version"]["type"] == "string"
    for value in (None, True, 3.2, "", "bad", "4.0", "3.2"):
        body = DiagramUpdate.model_validate({"name": "Valid", "archimate_version": value})
        assert body.model_dump(exclude_unset=True) == {"name": "Valid"}
        with pytest.raises(HTTPException) as immutable:
            body.require_profile(immutable=True)
        assert immutable.value.detail == "archimate_version_immutable"
    assert DiagramCreate(name="Legacy").require_profile() == "3.2"
    request = Request(
        {"type": "http", "query_string": b"archimate_version=4.0&archimate_version=3.2"}
    )
    collected = collect_version_query(request)
    assert collected == ("4.0", "3.2")
    with pytest.raises(HTTPException) as duplicate:
        resolve_version_query(collected, misplaced=False)
    assert duplicate.value.detail == "archimate_version_invalid"
    assert resolve_version_query((), misplaced=False) == "3.2"


async def test_module_and_permissions_precede_version_errors(client, db):
    from app.models.app_settings import AppSettings
    from app.models.role import Role
    from app.services.permission_service import PermissionService

    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    xml = prepare_ldv_document(LdvDiagramCreate.model_validate(review)).xml
    payload = dict(
        name="Native",
        kind="archimate",
        viewpoint_key="ldv",
        data={"format": "archimate-exchange-3.1", "xml": xml},
        archimate_version="4.0",
    )
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    for dry_run in (False, True):
        result = await client.post(
            "/api/v1/diagrams", headers=headers, json=payload | {"dry_run": dry_run}
        )
        assert result.status_code == 403
    result = await client.post(
        "/api/v1/archimate/dependency-view/diagrams",
        headers=headers,
        json=review | {"archimate_version": "4.0"},
    )
    assert result.status_code == 403
    settings.general_settings = {"archimateEnabled": True}
    role = await db.scalar(select(Role).where(Role.key == actor.role))
    role.permissions = {}
    await db.flush()
    PermissionService.invalidate_role_cache()
    result = await client.post("/api/v1/diagrams", headers=headers, json=payload)
    assert result.status_code == 403


async def test_ordinary_patch_uses_existing_locked_validation(client, db, monkeypatch):
    from app.api.v1 import diagrams

    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    created = await client.post(
        "/api/v1/archimate/dependency-view/diagrams", headers=headers, json=review
    )

    async def redundant_authorization(*_args, **_kwargs):
        pytest.fail("A supported ordinary PATCH repeated version reference authorization")

    monkeypatch.setattr(diagrams, "authorize_stored_profile", redundant_authorization)
    path = f"/api/v1/diagrams/{created.json()['id']}"
    result = await client.patch(path, headers=headers, json={"name": "Renamed once"})
    assert result.status_code == 200 and result.json()["name"] == "Renamed once"
    assert result.json()["archimate_version"] == "3.2"


async def test_ldv_replay_checks_module_once(client, db, monkeypatch):
    from app.services.archimate import ldv_creation

    actor, _, review = await setup_ldv_snapshot(db)
    headers = auth_headers(actor)
    path = "/api/v1/archimate/dependency-view/diagrams"
    created = await client.post(path, headers=headers, json=review)
    original = ldv_creation.require_module
    calls = []

    async def counted_module(session):
        calls.append(session)
        await original(session)

    monkeypatch.setattr(ldv_creation, "require_module", counted_module)
    replay = await client.post(path, headers=headers, json=review | {"archimate_version": "3.2"})
    assert replay.status_code == 201 and replay.json() == created.json()
    assert len(calls) == 1


@pytest.mark.parametrize("kind", ["archimate", "drawio"])
@pytest.mark.parametrize("carrier", ["body", "query"])
async def test_patch_profile_errors_follow_proposed_visibility(client, db, kind, carrier):
    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import create_card, create_card_type, create_role, create_user

    await create_role(
        db,
        key="version_writer",
        permissions={"diagrams.manage": True, "archimatediagrams.business.manage": True},
    )
    user = await create_user(db, role="version_writer")
    await create_card_type(db)
    await create_card_type(
        db, key="Private", role_permissions={"version_writer": {"inventory.view": False}}
    )
    visible = await create_card(db)
    hidden = await create_card(db, card_type="Private")
    row = Diagram(
        name="Unchanged",
        kind=kind,
        archimate_version="3.2" if kind == "archimate" else None,
        data={"format": "archimate-exchange-3.1", "xml": linked_xml(visible.id)}
        if kind == "archimate"
        else {},
    )
    db.add(row)
    await db.flush()
    headers = auth_headers(user)
    path = f"/api/v1/diagrams/{row.id}" + ("?archimate_version=3.2" if carrier == "query" else "")
    version = {"archimate_version": "4.0"} if carrier == "body" else {}
    for card, expected in [(visible, 422), (hidden, 404)]:
        proposed = (
            {"data": {"format": "archimate-exchange-3.1", "xml": linked_xml(card.id)}}
            if kind == "archimate"
            else {"card_ids": [str(card.id)]}
        )
        response = await client.patch(
            path,
            headers=headers,
            json=version | proposed | {"name": "Forbidden", "expected_digest": "stale"},
        )
        assert response.status_code == expected, response.text
        if expected == 422:
            assert response.json()["detail"] == (
                "archimate_version_immutable"
                if kind == "archimate" and carrier == "body"
                else "archimate_version_invalid"
            )
        else:
            assert str(hidden.id) not in response.text
        await db.refresh(row)
        assert row.name == "Unchanged"
    assert await db.scalar(select(func.count()).select_from(Event)) == 0


@pytest.mark.parametrize("xml", [17, True, ["xml"], {"xml": "bad"}])
@pytest.mark.parametrize("carrier", ["body", "query", "nested"])
@pytest.mark.parametrize("stored_hidden", [False, True])
async def test_profile_patch_rejects_nonstring_xml_after_stored_visibility(
    client, db, xml, carrier, stored_hidden
):
    from tests.api.test_diagrams_archimate_kind import linked_xml
    from tests.conftest import create_card, create_card_type, create_role, create_user

    await create_role(db, key="xml_writer", permissions={"archimatediagrams.business.manage": True})
    user = await create_user(db, role="xml_writer")
    await create_card_type(db)
    await create_card_type(
        db, key="Private", role_permissions={"xml_writer": {"inventory.view": False}}
    )
    card = await create_card(db, card_type="Private" if stored_hidden else "Application")
    original = {"format": "archimate-exchange-3.1", "xml": linked_xml(card.id)}
    row = Diagram(name="Unchanged", kind="archimate", archimate_version="3.2", data=original)
    db.add(row)
    await db.flush()
    payload = {"name": "Forbidden", "data": {"format": original["format"], "xml": xml}}
    path = f"/api/v1/diagrams/{row.id}"
    if carrier == "body":
        payload["archimate_version"] = "4.0"
    elif carrier == "query":
        path += "?archimate_version=3.2"
    else:
        payload["data"]["archimate_version"] = "4.0"
    response = await client.patch(path, headers=auth_headers(user), json=payload)
    assert response.status_code == (404 if stored_hidden else 422), response.text
    if stored_hidden:
        assert str(card.id) not in response.text
    await db.refresh(row)
    assert row.name == "Unchanged" and row.data == original
    assert row.archimate_version == "3.2"
    assert await db.scalar(select(func.count()).select_from(Event)) == 0
