"""Reviewed dependency snapshots create native diagrams atomically."""

import copy
import uuid

import pytest
from sqlalchemy import select

from app.models.app_settings import AppSettings
from app.models.archimate_ldv_submission import ArchimateLdvSubmission
from app.models.archimate_viewpoint import ArchimateViewpoint, ArchimateViewpointObject
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping
from app.services.card_read_scope import CardReadScope
from app.services.permission_service import PermissionService
from tests.archimate_ldv_support import setup_ldv_snapshot
from tests.conftest import (
    auth_headers,
    create_card,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)

URL = "/api/v1/archimate/dependency-view"


@pytest.fixture
async def env(db):
    return await setup_ldv_snapshot(db)


async def test_create_and_lost_response_retry(client, db, env):
    actor, card, body = env
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 201, response.text
    assert response.json()["kind"] == "archimate"
    retry = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert retry.json() == response.json()
    diagrams = (await db.scalars(select(Diagram))).all()
    assert len(diagrams) == 1
    assert card.name in diagrams[0].data["xml"]
    assert str(card.id) in diagrams[0].data["xml"]


async def test_viewpoints_require_both_independent_grants(client, db, env):
    actor, _, _ = env
    response = await client.get(URL + "/viewpoints", headers=auth_headers(actor))
    assert response.json() == [
        {"key": "ldv", "name": "LDV", "allowed_object_keys": ["ApplicationComponent"]}
    ]
    await create_role(db, key="manager", permissions={"archimatediagrams.application.manage": True})
    manager = await create_user(db, role="manager")
    response = await client.get(URL + "/viewpoints", headers=auth_headers(manager))
    assert response.json() == []


async def test_changed_payload_same_submission_conflicts(client, env):
    actor, _, body = env
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 201
    body["name"] = "Changed"
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 409


async def test_reject_duplicate_and_unreviewed_shape(client, env):
    actor, _, body = env
    body["cards"].append(body["cards"][0])
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 422
    body["cards"].pop()
    body["cards"][0]["element_type"] = "Device"
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 409


async def relation_snapshot(db, card, body, *, native_type="Flow", lifecycle=None):
    other = await create_card(db, name="Second component")
    other_review = copy.deepcopy(body["cards"][0])
    other_review.update(id=str(other.id), label=other.name)
    body["cards"].append(other_review)
    rt = await create_relation_type(
        db, key="ldv_flow", source_type_key="Application", target_type_key="Application"
    )
    rt.archimate_type = native_type
    await db.flush()
    relation = await create_relation(
        db, type_key=rt.key, source_id=card.id, target_id=other.id, lifecycle=lifecycle or {}
    )
    body["relations"] = [
        {
            "id": str(relation.id),
            "source": str(card.id),
            "target": str(other.id),
            "native_source": str(card.id),
            "native_target": str(other.id),
            "relationship_type": native_type,
            "access_type": None,
            "decision": "include",
            "bendpoints": [{"x": 200, "y": 100}],
        }
    ]
    return rt, relation, other


async def test_manage_only_cannot_write_and_disabled_module_cannot_write(client, db, env):
    _, _, body = env
    await create_role(db, key="manager", permissions={"archimatediagrams.application.manage": True})
    manager = await create_user(db, role="manager")
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(manager))
    ).status_code == 403
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(env[0]))
    ).status_code == 403
    assert not (await db.scalars(select(ArchimateLdvSubmission))).all()


@pytest.mark.parametrize("subtype", [None, "Hidden"])
async def test_hidden_card_is_anonymous_unavailable(client, db, env, subtype):
    _, card, body = env
    await create_role(
        db,
        key="restricted",
        permissions={
            "archimatediagrams.application.view": True,
            "archimatediagrams.application.manage": True,
        },
    )
    reader = await create_user(db, role="restricted")
    await CardReadScope.load(db, reader)
    ct = await db.scalar(select(CardType).where(CardType.key == "Application"))
    ct.role_permissions = {
        "restricted": {
            "inventory.view": {"value": False, "subtypes": [subtype]} if subtype else False
        }
    }
    card.subtype = subtype
    await db.flush()
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(reader))
    assert response.status_code == 404
    assert response.json() == {"detail": "unavailable"}
    assert not (await db.scalars(select(Diagram))).all()


async def test_stale_default_and_label_write_nothing(client, db, env):
    actor, card, body = env
    card.name = "Renamed"
    await db.flush()
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 409
    card.name = body["cards"][0]["label"]
    db.add(EnterpriseObject(key="Node", name="Node", layer="technology"))
    await db.flush()
    db.add(
        EnterpriseObjectCardMapping(
            card_type_key="Application", enterprise_object_key="Node", is_ldv_default=True
        )
    )
    db.add(ArchimateViewpointObject(viewpoint_key="ldv", enterprise_object_key="Node"))
    await db.flush()
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 409
    assert response.json() == {"detail": "review_stale"}
    assert not (await db.scalars(select(Diagram))).all()
    assert not (await db.scalars(select(ArchimateLdvSubmission))).all()
    body["cards"][0]["decision"] = "explicit"
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 201


@pytest.mark.parametrize("preview,expected", [(False, 409), (True, 201)])
async def test_future_relation_obeys_frozen_preview(client, db, env, preview, expected):
    actor, card, body = env
    await relation_snapshot(db, card, body, lifecycle={"active": "2028-01-01"})
    body["host_context"]["preview_planned"] = preview
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == expected


@pytest.mark.parametrize(
    "span,expected", [(None, 409), ({"start": "2026-12-01", "end": "2026-12-10"}, 201)]
)
async def test_ended_relation_obeys_active_timeline_mark(client, db, env, span, expected):
    actor, card, body = env
    await relation_snapshot(db, card, body, lifecycle={"endOfLife": "2026-12-05"})
    body["host_context"]["timeline_span"] = span
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == expected


async def test_serving_reversal_change_requires_new_review(client, db, env):
    actor, card, body = env
    rt, _, _ = await relation_snapshot(db, card, body, native_type="Serving")
    rt.archimate_reversed = True
    await db.flush()
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 409
    assert not (await db.scalars(select(Diagram))).all()
    assert not (await db.scalars(select(ArchimateLdvSubmission))).all()


async def test_parallel_relationships_keep_distinct_xml_identity_and_links(client, db, env):
    from defusedxml.ElementTree import fromstring

    from app.models.diagram import diagram_cards
    from app.services.archimate.validate import NS, validate_exchange

    actor, card, body = env
    rt, _, other = await relation_snapshot(db, card, body)
    second = await create_relation(db, type_key=rt.key, source_id=other.id, target_id=card.id)
    review = copy.deepcopy(body["relations"][0])
    review.update(
        id=str(second.id),
        source=str(other.id),
        target=str(card.id),
        native_source=str(other.id),
        native_target=str(card.id),
    )
    body["relations"].append(review)
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 201, response.text
    diagram = await db.get(Diagram, uuid.UUID(response.json()["id"]))
    xml = diagram.data["xml"]
    assert validate_exchange(xml) == []
    root = fromstring(xml)
    relationships = root.findall(f"{NS}relationships/{NS}relationship")
    assert len(relationships) == len({r.get("identifier") for r in relationships}) == 2
    assert {(r.get("source"), r.get("target")) for r in relationships} == {
        (relationships[0].get("source"), relationships[0].get("target")),
        (relationships[0].get("target"), relationships[0].get("source")),
    }
    assert set(
        await db.scalars(
            select(diagram_cards.c.card_id).where(diagram_cards.c.diagram_id == diagram.id)
        )
    ) == {card.id, other.id}


async def test_exclusion_requires_current_reason_and_acknowledgement(client, db, env):
    actor, card, body = env
    rt, _, _ = await relation_snapshot(db, card, body)
    rt.archimate_type = None
    await db.flush()
    review = body["relations"][0]
    review.update(
        decision="exclude",
        relationship_type=None,
        native_source=None,
        native_target=None,
        reason="unmapped_relationship",
        acknowledged=False,
    )
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 409
    review["acknowledged"] = True
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 201
    body["submission_uuid"] = str(uuid.uuid4())
    rt.archimate_type = "Flow"
    await db.flush()
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 409


async def test_excluded_endpoint_covers_incident_relation(client, db, env):
    actor, card, body = env
    await relation_snapshot(db, card, body)
    body["cards"][1].update(decision="exclude", element_type=None)
    body["relations"][0].update(
        decision="exclude",
        relationship_type=None,
        native_source=None,
        native_target=None,
        reason="excluded_endpoint",
        acknowledged=False,
    )
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert response.status_code == 201, response.text
    diagram = await db.get(Diagram, uuid.UUID(response.json()["id"]))
    assert "Second component" not in diagram.data["xml"]
    assert "relationshipRef=" not in diagram.data["xml"]


async def test_saved_artifact_read_is_independent_of_current_linked_card_access(client, db, env):
    actor, card, body = env
    response = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    await create_role(db, key="reader", permissions={"archimatediagrams.application.view": True})
    reader = await create_user(db, role="reader")
    ct = await db.scalar(select(CardType).where(CardType.key == "Application"))
    ct.role_permissions = {"reader": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    read = await client.get(
        "/api/v1/diagrams/" + response.json()["id"], headers=auth_headers(reader)
    )
    assert read.status_code == 200
    assert read.json()["card_ids"] == []
    assert card.name in read.json()["data"]["xml"]
    assert str(card.id) in read.json()["data"]["xml"]


@pytest.mark.parametrize("mutation", ["xml", "nonfinite", "missing_end", "no_cards"])
async def test_structural_request_validation(client, env, mutation):
    actor, _, body = env
    if mutation == "xml":
        body["xml"] = "<model/>"
    elif mutation == "nonfinite":
        body["cards"][0]["bounds"]["width"] = "Infinity"
    elif mutation == "missing_end":
        body["relations"] = [
            {
                "id": str(uuid.uuid4()),
                "source": str(uuid.uuid4()),
                "target": body["cards"][0]["id"],
                "decision": "exclude",
            }
        ]
    else:
        body["cards"][0].update(decision="exclude", element_type=None)
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 422


async def test_visible_cross_cutting_location_is_eligible_without_changing_permission_tabs(
    client, db, env
):
    actor, _, body = env
    db.add(EnterpriseObject(key="Location", name="Location", layer=None))
    await db.flush()
    mapping = await db.scalar(select(EnterpriseObjectCardMapping))
    mapping.enterprise_object_key = "Location"
    await db.flush()
    await create_role(
        db,
        key="application_author",
        permissions={
            "archimatediagrams.application.manage": True,
            "archimatediagrams.application.view": True,
        },
    )
    author = await create_user(db, role="application_author")
    response = await client.get(URL + "/viewpoints", headers=auth_headers(author))
    assert response.json()[0]["allowed_object_keys"] == ["ApplicationComponent", "Location"]
    body["cards"][0]["element_type"] = "Location"
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(author))
    ).status_code == 201


async def test_receipts_do_not_travel_in_workspace_bundles(client, db, env):
    from app.services.workspace_io.bundle import parse_bundle
    from app.services.workspace_io.exporter import build_bundle

    actor, _, body = env
    assert (
        await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    ).status_code == 201
    bundle = parse_bundle(await build_bundle(db))
    try:
        assert not any(
            "submission" in key.lower() or "receipt" in key.lower() for key in bundle.sheets
        )
        assert len((await db.scalars(select(ArchimateLdvSubmission))).all()) == 1
    finally:
        bundle.close()


async def test_retry_uses_stored_diagram_access_when_viewpoint_is_later_hidden(client, db, env):
    actor, _, body = env
    created = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    viewpoint = await db.scalar(select(ArchimateViewpoint).where(ArchimateViewpoint.key == "ldv"))
    viewpoint.is_hidden = True
    await db.flush()
    assert (
        await client.get("/api/v1/diagrams/" + created.json()["id"], headers=auth_headers(actor))
    ).status_code == 200
    retry = await client.post(URL + "/diagrams", json=body, headers=auth_headers(actor))
    assert retry.status_code == 201
    assert retry.json() == created.json()
