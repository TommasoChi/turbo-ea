"""Completed receipts confer no access and remain bound to the reviewed role."""

from copy import deepcopy

import pytest
from sqlalchemy import select

from app.core.security import create_access_token
from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.card_type import CardType
from app.models.event import Event
from app.models.role import Role
from tests.api.test_archimate_sync import (
    apply_body,
    apply_request,
)
from tests.api.test_archimate_sync import (
    preview_env as preview_env,
)
from tests.api.test_archimate_sync import (
    sync_sessions as sync_sessions,
)
from tests.conftest import create_role, create_user


async def test_changed_body_same_uuid_and_cross_user(client, db, preview_env, sync_sessions):
    body = await apply_body(client, preview_env)
    assert (await apply_request(client, preview_env, body)).status_code == 200
    changed = body | {"review_fingerprint": "0" * 64}
    response = await apply_request(client, preview_env, changed)
    assert response.status_code == 409
    assert response.json()["detail"] == "sync_submission_changed"
    other = await create_user(db, role="admin")
    response = await apply_request(client, (other, *preview_env[1:]), body)
    assert response.status_code == 409
    assert response.json()["detail"] != "sync_submission_changed"
    assert "xml" not in response.text
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1


async def test_superseded_then_identical_content_restored(client, db, preview_env, sync_sessions):
    body = await apply_body(client, preview_env)
    first = await apply_request(client, preview_env, body)
    assert first.status_code == 200, first.text
    diagram = preview_env[1]
    await db.refresh(diagram)
    saved = deepcopy(diagram.data)
    diagram.data = saved | {"zoom": 2}
    await db.flush()
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 409
    assert response.json()["detail"] == "sync_result_superseded"
    diagram.data = saved
    await db.flush()
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 200
    assert response.json() == first.json() | {"replayed": True}


async def test_role_bound_lost_response_and_denial_precedence(
    client, db, preview_env, sync_sessions
):
    user, diagram, card = preview_env
    grants = {"archimatediagrams.business.view": True, "archimatediagrams.business.manage": True}
    await create_role(db, key="role_one", permissions=grants)
    await create_role(db, key="role_two", permissions=grants)
    headers_one = {
        "Authorization": "Bearer "
        + create_access_token(user.id, user.role, impersonated_role="role_one")
    }
    headers_two = {
        "Authorization": "Bearer "
        + create_access_token(user.id, user.role, impersonated_role="role_two")
    }
    choices = [{"subject_id": "n", "action": "refresh_name"}]
    from uuid import uuid4

    from tests.api.test_archimate_sync import request

    review = await client.post(
        f"/api/v1/archimate/diagrams/{diagram.id}/sync/preview",
        headers=headers_one,
        json=request(diagram, choices=choices),
    )
    assert review.status_code == 200, review.text
    data = review.json()
    body = request(diagram, choices=choices) | {
        "submission_uuid": str(uuid4()),
        "review_fingerprint": data["review_fingerprint"],
        "selected_operation_ids": [
            op["operation_id"] for op in data["operations"] if op["selected"]
        ],
    }
    path = f"/api/v1/archimate/diagrams/{diagram.id}/sync/apply"
    first = await client.post(path, headers=headers_one, json=body)
    assert first.status_code == 200, first.text
    changed_role = await client.post(path, headers=headers_two, json=body)
    assert changed_role.status_code == 409
    assert changed_role.json()["detail"] == "sync_submission_changed"
    same = await client.post(path, headers=headers_one, json=body)
    assert same.status_code == 200
    assert same.json() == first.json() | {"replayed": True}
    role = await db.scalar(select(Role).where(Role.key == "role_two"))
    role.permissions = {}
    await db.flush()
    denied = await client.post(path, headers=headers_two, json=body)
    assert denied.status_code == 403
    assert "xml" not in denied.text
    assert len(list(await db.scalars(select(Event)))) == 1


async def test_scope_loss_hides_replay(client, db, preview_env, sync_sessions):
    user, diagram, card = preview_env
    await create_role(
        db,
        key="scoped_sync",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="scoped_sync")
    env = user, diagram, card
    body = await apply_body(client, env)
    assert (await apply_request(client, env, body)).status_code == 200
    card_type = await db.scalar(select(CardType).where(CardType.key == card.type))
    card_type.role_permissions = {"scoped_sync": {"inventory.view": False}}
    await db.flush()
    response = await apply_request(client, env, body)
    assert response.status_code == 404
    assert response.json() == {"detail": "Diagram not found"}


async def test_deleted_diagram_never_recreated(client, db, preview_env, sync_sessions):
    body = await apply_body(client, preview_env)
    assert (await apply_request(client, preview_env, body)).status_code == 200
    await db.delete(preview_env[1])
    await db.flush()
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 404


@pytest.mark.parametrize("schema_change", [None, "remove", "reclassify"])
async def test_replay_shapes_costs_after_permission_loss(
    client, db, preview_env, sync_sessions, schema_change
):
    from uuid import UUID

    from tests.conftest import create_card, create_relation_type
    from tests.services.test_archimate_sync_preview import CARD, relation_env

    user, diagram, card = preview_env
    grants = {
        "archimatediagrams.business.view": True,
        "archimatediagrams.business.manage": True,
        "relations.manage": True,
        "costs.view": True,
        "costs.edit": True,
    }
    role = await create_role(db, key="cost_sync", permissions=grants)
    user = await create_user(db, role="cost_sync")
    target = await create_card(db, card_type="ITComponent", name="Target")
    rt = await create_relation_type(
        db,
        key="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        attributes_schema=[{"key": "amount", "label": "Amount", "type": "cost"}],
    )
    rt.archimate_type = "Serving"
    snapshot, _ = relation_env()
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(card.id))
        .replace(str(UUID(int=22)), str(target.id))
    }
    await db.flush()
    env = user, diagram, card
    body = await apply_body(
        client,
        env,
        [
            {
                "subject_id": "r",
                "action": "create_relation",
                "relation_type_key": "uses",
                "attributes": {"amount": 9632},
            }
        ],
    )
    first = await apply_request(client, env, body)
    assert first.status_code == 200, first.text
    role.permissions = grants | {"costs.view": False, "costs.edit": False}
    if schema_change == "remove":
        rt.attributes_schema = []
    elif schema_change == "reclassify":
        rt.attributes_schema = [{"key": "amount", "label": "Amount", "type": "number"}]
    await db.flush()
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    operations = response.json()["operations"]
    assert "amount" not in operations[0]["proposed"]["attributes"]
    assert all(
        "amount" not in candidate["attributes"]
        for op in operations
        for candidate in op["relation_candidates"]
    )


@pytest.mark.parametrize("loss", ["missing", "hidden", "visible"])
async def test_unavailable_profile_replay_checks_result_relations(
    client, db, preview_env, sync_sessions, monkeypatch, loss
):
    from uuid import UUID

    from sqlalchemy import event
    from sqlalchemy.orm.attributes import set_committed_value

    from app.models.diagram import Diagram
    from app.models.relation import Relation
    from app.services.archimate import sync_apply
    from tests.conftest import create_card, create_relation_type
    from tests.services.test_archimate_sync_preview import CARD, relation_env

    _, diagram, card = preview_env
    await create_role(
        db,
        key="receipt_profile",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
            "relations.manage": True,
        },
    )
    user = await create_user(db, role="receipt_profile")
    target = await create_card(db, card_type="ITComponent", name="Receipt-only endpoint")
    rt = await create_relation_type(
        db, key="uses", source_type_key="ITComponent", target_type_key="ITComponent"
    )
    rt.archimate_type = "Serving"
    original_data = deepcopy(diagram.data)
    snapshot, _ = relation_env()
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(card.id))
        .replace(str(UUID(int=22)), str(target.id))
    }
    await db.flush()
    env = user, diagram, card
    body = await apply_body(
        client, env, [{"subject_id": "r", "action": "create_relation", "relation_type_key": "uses"}]
    )
    created = await apply_request(client, env, body)
    assert created.status_code == 200, created.text
    receipt = (await db.scalars(select(ArchimateSyncSubmission))).one()
    relation = await db.get(
        Relation,
        next(op["relation_id"] for op in receipt.operation_results if op.get("relation_id")),
    )
    await db.refresh(diagram)
    diagram.data = original_data
    if loss == "missing":
        await db.delete(relation)
    elif loss == "hidden":
        target.subtype = "Private"
        card_type = await db.scalar(select(CardType).where(CardType.key == target.type))
        card_type.role_permissions = {
            "receipt_profile": {"inventory.view": {"value": False, "subtypes": ["Private"]}}
        }
    await db.flush()
    assert str(target.id) not in diagram.data["xml"]

    def unsupported(row, *_args):
        if row.id == diagram.id:
            set_committed_value(row, "archimate_version", "4.0")

    def engine_forbidden(*_args, **_kwargs):
        pytest.fail("Unavailable profile entered Sync preparation")

    event.listen(Diagram, "refresh", unsupported)
    event.listen(Diagram, "load", unsupported)
    unsupported(diagram)
    monkeypatch.setattr(sync_apply, "run_in_threadpool", engine_forbidden)
    try:
        response = await apply_request(client, env, body)
        assert (response.status_code, response.json()["detail"]) == (
            (409, "archimate_version_unavailable")
            if loss == "visible"
            else (404, "Diagram not found")
        )
        assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    finally:
        event.remove(Diagram, "refresh", unsupported)
        event.remove(Diagram, "load", unsupported)
        set_committed_value(diagram, "archimate_version", "3.2")
