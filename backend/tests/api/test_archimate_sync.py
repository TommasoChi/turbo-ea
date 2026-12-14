"""Native Sync preview is read-only and rechecks the complete model boundary."""

from copy import deepcopy
from uuid import UUID

import pytest
from sqlalchemy import event, select

from app.models.app_settings import AppSettings
from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.card_type import CardType
from app.models.diagram import Diagram
from app.models.event import Event
from app.models.relation import Relation
from app.services.archimate.sync_revision import content_digest
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_user,
)
from tests.services.test_archimate_sync_preview import CARD, XML, relation_env


@pytest.fixture
def sync_sessions(app, db):
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.api.v1.archimate import get_sync_session_factory

    def factory():
        return AsyncSession(
            bind=db.bind, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )

    app.dependency_overrides[get_sync_session_factory] = lambda: factory
    from app.database import get_db

    async def route_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = route_db
    return factory


async def apply_body(client, env, choices=None):
    from uuid import uuid4

    choices = choices or [{"subject_id": "n", "action": "refresh_name"}]
    reviewed = await preview(client, env, choices=choices)
    assert reviewed.status_code == 200, reviewed.text
    review = reviewed.json()
    return request(env[1], choices=choices) | {
        "submission_uuid": str(uuid4()),
        "review_fingerprint": review["review_fingerprint"],
        "selected_operation_ids": [
            op["operation_id"] for op in review["operations"] if op["selected"]
        ],
    }


async def apply_request(client, env, body):
    return await client.post(
        f"/api/v1/archimate/diagrams/{env[1].id}/sync/apply",
        headers=auth_headers(env[0]),
        json=body,
    )


async def test_confirm_subset(client, db, preview_env, sync_sessions, card_update_sql):
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    body = await apply_body(client, preview_env)
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 200, response.text
    result = response.json()
    parsed = parse_sync_snapshot(result["data"]["xml"])
    assert parsed.elements["e"].name == "Old"
    assert parsed.appearance["views"]["v"]["nodes"]["n"]["localName"] == "Current"
    assert "n2" not in parsed.appearance["views"]["v"]["nodes"]
    await db.refresh(preview_env[2])
    assert preview_env[2].name == "Current"
    assert card_update_sql.statements == []
    assert list(await db.scalars(select(Event).where(Event.card_id.is_not(None)))) == []
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    assert not result["replayed"]


@pytest.mark.parametrize("change", ["name", "relationship"])
async def test_visual_sync_invalidates_gallery_thumbnail(
    client, db, apply_relation_env, sync_sessions, change
):
    from app.services.archimate.native_data import prepare_native_data

    env = apply_relation_env[:3]
    diagram = env[1]
    cached = '<svg xmlns="http://www.w3.org/2000/svg"><text>Old preview</text></svg>'
    diagram.data = prepare_native_data(diagram.data | {"thumbnail": cached})
    await db.flush()
    before = await client.get("/api/v1/diagrams?kind=archimate", headers=auth_headers(env[0]))
    assert before.status_code == 200
    assert next(row for row in before.json() if row["id"] == str(diagram.id))["thumbnail"] == cached
    choices = (
        [{"subject_id": "n", "action": "refresh_name"}] if change == "name" else relation_choices()
    )
    body = await apply_body(client, env, choices)
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    assert "thumbnail" not in response.json()["data"]
    assert response.json()["data"]["zoom"] == 1.5
    after = await client.get("/api/v1/diagrams?kind=archimate", headers=auth_headers(env[0]))
    assert after.status_code == 200
    assert next(row for row in after.json() if row["id"] == str(diagram.id))["thumbnail"] is None


async def test_dependency_vector_uses_one_statement_without_materializing_references(
    db, apply_relation_env
):
    from app.services.archimate.sync_apply import _dependency_vector
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link

    user, diagram, source, target, rt = apply_relation_env
    relation = await create_relation(db, type_key=rt.key, source_id=target.id, target_id=source.id)
    diagram.data = diagram.data | {
        "xml": with_sync_link(
            parse_sync_snapshot(diagram.data["xml"]),
            "r",
            SyncLink("inventory", relation.id, rt.key),
        )
    }
    await db.flush()
    queries = []

    def record(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)

    bind = db.sync_session.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        vector = await _dependency_vector(
            db, user, parse_sync_snapshot(diagram.data["xml"]), diagram
        )
    finally:
        event.remove(bind, "before_cursor_execute", record)
    assert vector
    assert len(queries) == 1
    assert queries[0].startswith(("SELECT", "WITH RECURSIVE"))


async def test_replay_after_timeout(client, db, preview_env, sync_sessions):
    body = await apply_body(client, preview_env)
    first = await apply_request(client, preview_env, body)
    assert first.status_code == 200, first.text
    retry = await apply_request(client, preview_env, body)
    assert retry.status_code == 200, retry.text
    assert retry.json() == first.json() | {"replayed": True}
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    assert len(list(await db.scalars(select(Event)))) == 1


async def test_apply_module_revocation_and_retry(client, db, preview_env, sync_sessions):
    body = await apply_body(client, preview_env)
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 403
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []
    settings.general_settings = {"archimateEnabled": True}
    await db.flush()
    assert (await apply_request(client, preview_env, body)).status_code == 200
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 403
    assert "xml" not in response.text
    assert len(list(await db.scalars(select(Event)))) == 1


@pytest.fixture
async def apply_relation_env(db, preview_env):
    user, diagram, card = preview_env
    target = await create_card(db, card_type="ITComponent", name="Target")
    rt = await create_relation_type(
        db, key="uses", source_type_key="ITComponent", target_type_key="ITComponent"
    )
    rt.archimate_type = "Serving"
    rt.archimate_reversed = True
    snapshot, _ = relation_env(reversed=True)
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(card.id))
        .replace(str(UUID(int=22)), str(target.id)),
        "zoom": 1.5,
    }
    await db.flush()
    return user, diagram, card, target, rt


def relation_choices(*subjects):
    return [
        {"subject_id": subject, "action": "create_relation", "relation_type_key": "uses"}
        for subject in subjects or ("r",)
    ]


async def test_inverse_relation_creation(client, db, apply_relation_env, sync_sessions):
    env = apply_relation_env[:3]
    body = await apply_body(client, env, relation_choices())
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    row = (await db.scalars(select(Relation))).one()
    assert (row.source_id, row.target_id) == (apply_relation_env[3].id, env[2].id)
    assert response.json()["operations"][0]["relation_id"] == str(row.id)
    assert response.json()["summary"]["creations"] == 1
    assert response.json()["data"]["zoom"] == 1.5
    assert (
        len(
            list(
                await db.scalars(
                    select(Event).where(
                        Event.event_type == "relation.created", Event.card_id == row.source_id
                    )
                )
            )
        )
        == 1
    )
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    assert "Device" in response.json()["data"]["xml"]


@pytest.mark.parametrize("conflicting", [False, True])
async def test_two_lines_one_tuple(client, db, apply_relation_env, sync_sessions, conflicting):
    from app.services.archimate.exchange_properties import NS
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = apply_relation_env[:3]
    diagram = env[1]
    parsed = parse_sync_snapshot(diagram.data["xml"])
    relationship = deepcopy(parsed.relationships["r"].xml)
    relationship.set("identifier", "r2")
    parsed.root.find(f"{NS}relationships").append(relationship)
    connection = deepcopy(parsed.connections["c"].xml)
    connection.set("identifier", "c2")
    connection.set("relationshipRef", "r2")
    parsed.views["v"].append(connection)
    diagram.data = diagram.data | {"xml": parsed.to_xml()}
    choices = relation_choices("r", "r2")
    if conflicting:
        apply_relation_env[4].attributes_schema = [
            {"key": "variant", "label": "Variant", "type": "text"}
        ]
        choices[0]["attributes"] = {"variant": "one"}
        choices[1]["attributes"] = {"variant": "two"}
    await db.flush()
    body = await apply_body(client, env, choices)
    response = await apply_request(client, env, body)
    if conflicting:
        assert response.status_code == 422, response.text
        assert list(await db.scalars(select(Relation))) == []
        assert list(await db.scalars(select(ArchimateSyncSubmission))) == []
        return
    assert response.status_code == 200, response.text
    assert len(list(await db.scalars(select(Relation)))) == 1
    ids = {op["relation_id"] for op in response.json()["operations"]}
    assert len(ids) == 1
    assert response.json()["summary"]["creations"] == 1


@pytest.mark.parametrize("phase", ["xml", "persistence", "wrong_id", "reused"])
async def test_apply_rollback(client, db, apply_relation_env, sync_sessions, monkeypatch, phase):
    from app.models.audit_log import AuditLogEntry
    from app.models.mutation_batch import MutationBatch
    from app.services.archimate import sync_apply
    from app.services.event_bus import event_bus

    env = apply_relation_env[:3]
    body = await apply_body(client, env, relation_choices())
    original = deepcopy(env[1].data)
    from app.services.archimate.sync_save import native_card_ids

    associations = await native_card_ids(db, env[1].id)
    emitted = []
    monkeypatch.setattr(event_bus, "fanout", emitted.append)

    def fail(*args, **kwargs):
        raise RuntimeError("Injected failure")

    if phase == "xml":
        monkeypatch.setattr(sync_apply, "prepare_output", fail)
    elif phase == "persistence":
        replace = sync_apply.replace_native_card_ids

        async def fail_after_associations(*args):
            await replace(*args)
            fail()

        monkeypatch.setattr(sync_apply, "replace_native_card_ids", fail_after_associations)
    else:
        upsert = sync_apply.writer.upsert_relation

        async def broken(*args, **kwargs):
            from uuid import uuid4

            row, reused, changed = await upsert(*args, **kwargs)
            if phase == "wrong_id":
                row.id = uuid4()
            return row, phase == "reused", changed

        monkeypatch.setattr(sync_apply.writer, "upsert_relation", broken)
    if phase in ("xml", "persistence"):
        with pytest.raises(RuntimeError, match="Injected failure"):
            await apply_request(client, env, body)
    else:
        response = await apply_request(client, env, body)
        assert response.status_code == 409, response.text
    await db.refresh(env[1])
    assert env[1].data == original
    assert not env[1].archimate_sync_enabled
    assert await native_card_ids(db, env[1].id) == associations
    for model in (Relation, Event, ArchimateSyncSubmission, MutationBatch, AuditLogEntry):
        assert list(await db.scalars(select(model))) == []
    assert emitted == []


async def test_noop_receipt(client, db, preview_env, sync_sessions):
    from app.models.mutation_batch import MutationBatch

    diagram = preview_env[1]
    diagram.data = diagram.data | {
        "xml": diagram.data["xml"].replace("<name>Old</name>", "<name>Current</name>")
    }
    await db.flush()
    body = await apply_body(client, preview_env)
    original = deepcopy(diagram.data)
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 200, response.text
    await db.refresh(diagram)
    assert diagram.data == original
    assert not diagram.archimate_sync_enabled
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    for model in (Event, MutationBatch):
        assert list(await db.scalars(select(model))) == []


async def test_read_only_card_accepts_occurrence_rename(
    client, db, preview_env, sync_sessions, card_update_sql
):
    await create_role(
        db,
        key="rename_only",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="rename_only")
    env = (user, *preview_env[1:])
    body = await apply_body(client, env)
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    assert card_update_sql.statements == []
    assert list(await db.scalars(select(Event).where(Event.card_id.is_not(None)))) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"choices": []},
        {"selected_operation_ids": []},
        {"selected_operation_ids": ["forged"]},
        {"choices": [{"subject_id": "e", "action": "refresh_name"}]},
        {"choices": [{"subject_id": "n", "action": "refresh_name", "name": "Injected"}]},
    ],
)
async def test_apply_invalid_selection(client, preview_env, sync_sessions, changes):
    body = await apply_body(client, preview_env)
    response = await apply_request(client, preview_env, body | changes)
    assert response.status_code == 422, response.text


async def test_adopt_on_link(client, db, apply_relation_env, sync_sessions, card_update_sql):
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = apply_relation_env[:3]
    diagram, source, target, rt = apply_relation_env[1:]
    rt.archimate_type, rt.archimate_access, rt.archimate_reversed = "Access", "Read", False
    snapshot, _ = relation_env(kind="Access", access="ReadWrite")
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    }
    row = await create_relation(
        db,
        type_key="uses",
        source_id=source.id,
        target_id=target.id,
        attributes={"stored": "unchanged"},
        description="Original",
    )
    await db.flush()
    original = deepcopy(row.attributes), deepcopy(row.lifecycle), row.description
    body = await apply_body(
        client, env, [{"subject_id": "r", "action": "link_existing", "relation_type_key": "uses"}]
    )
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    parsed = parse_sync_snapshot(response.json()["data"]["xml"])
    assert parsed.relationships["r"].access_type == "Read"
    assert parsed.relationships["r"].relation_id == row.id
    await db.refresh(row)
    assert (row.attributes, row.lifecycle, row.description) == original
    assert response.json()["summary"]["links"] == 1
    assert response.json()["summary"]["creations"] == 0
    assert list(await db.scalars(select(Event).where(Event.card_id.is_not(None)))) == []
    assert card_update_sql.statements == []


async def test_apply_whole_review_limit(client, db, preview_env, sync_sessions):
    from uuid import uuid4

    diagram = preview_env[1]
    xml = diagram.data["xml"].replace(
        "</elements>",
        "</elements><relationships>"
        + "".join(
            f'<relationship identifier="extra{i}" xsi:type="Association" source="e" target="e"/>'
            for i in range(3001)
        )
        + "</relationships>",
    )
    diagram.data = diagram.data | {"xml": xml}
    await db.flush()
    body = request(diagram, choices=[{"subject_id": "n", "action": "refresh_name"}]) | {
        "review_fingerprint": "0" * 64,
        "selected_operation_ids": ["0" * 64],
        "submission_uuid": str(uuid4()),
    }
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "sync_limit_exceeded"
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []


@pytest.mark.parametrize("subject", ["other_n", "m"])
async def test_apply_wrong_view_or_model_rename(client, db, preview_env, sync_sessions, subject):
    diagram = preview_env[1]
    diagram.data = diagram.data | {
        "xml": diagram.data["xml"].replace(
            "</diagrams>",
            '<view identifier="other" xsi:type="Diagram">'
            '<node identifier="other_n" xsi:type="Element" elementRef="e" '
            'x="0" y="0" w="120" h="60"/></view></diagrams>',
        )
    }
    await db.flush()
    body = await apply_body(client, preview_env)
    body["choices"] = [{"subject_id": subject, "action": "refresh_name"}]
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 422, response.text
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []


async def test_confirm_subset_rename_inverse_and_unchanged_hardware(
    client, db, apply_relation_env, sync_sessions
):
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    env = apply_relation_env[:3]
    body = await apply_body(
        client, env, [{"subject_id": "n", "action": "refresh_name"}, *relation_choices()]
    )
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    result = response.json()
    snapshot = parse_sync_snapshot(result["data"]["xml"])
    assert snapshot.elements["e"].type == "Device"
    assert snapshot.elements["e"].name == "Old"
    assert snapshot.appearance["views"]["v"]["nodes"]["n"]["localName"] == "Current"
    assert "n2" not in snapshot.appearance["views"]["v"]["nodes"]
    row = (await db.scalars(select(Relation))).one()
    assert (row.source_id, row.target_id) == (apply_relation_env[3].id, env[2].id)
    assert snapshot.relationships["r"].relation_id == row.id
    await db.refresh(env[2])
    assert env[2].name == "Current"
    assert env[2].subtype == "Hardware"
    assert list(await db.scalars(select(Event).where(Event.event_type == "card.updated"))) == []
    assert len(list(await db.scalars(select(ArchimateSyncSubmission)))) == 1
    assert result["summary"]["selected"] == 2
    assert result["summary"]["creations"] == 1
    assert (
        len(
            list(
                await db.scalars(
                    select(Event).where(
                        Event.event_type == "relation.created", Event.card_id == row.source_id
                    )
                )
            )
        )
        == 1
    )


async def test_retryable_abort_rolls_back_before_same_body_retry(
    client, db, apply_relation_env, sync_sessions, monkeypatch
):
    from sqlalchemy.exc import DBAPIError

    from app.services.archimate import sync_apply
    from app.services.event_bus import event_bus

    env = apply_relation_env[:3]
    body = await apply_body(client, env, relation_choices())
    original = sync_apply.replace_native_card_ids
    messages = []
    monkeypatch.setattr(event_bus, "fanout", messages.append)

    class SerializationAbortError(Exception):
        sqlstate = "40001"

    async def abort(*args):
        raise DBAPIError(None, None, SerializationAbortError())

    monkeypatch.setattr(sync_apply, "replace_native_card_ids", abort)
    response = await apply_request(client, env, body)
    assert response.status_code == 503
    assert response.json()["detail"] == "sync_retry_later"
    assert messages == []
    assert list(await db.scalars(select(Relation))) == []
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []
    monkeypatch.setattr(sync_apply, "replace_native_card_ids", original)
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    assert len(list(await db.scalars(select(Relation)))) == 1


async def test_patch_between_http_preflight_and_read(
    client, preview_env, sync_sessions, monkeypatch
):
    from app.services.archimate import sync_apply

    body = await apply_body(client, preview_env)
    read = sync_apply._read
    changed = False

    async def concurrent_patch(*args):
        nonlocal changed
        if not changed:
            changed = True
            patch = await client.patch(
                f"/api/v1/diagrams/{preview_env[1].id}",
                headers=auth_headers(preview_env[0]),
                json={"name": "Concurrent save", "expected_digest": body["expected_digest"]},
            )
            assert patch.status_code == 200, patch.text
        return await read(*args)

    monkeypatch.setattr(sync_apply, "_read", concurrent_patch)
    response = await apply_request(client, preview_env, body)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "diagram_changed"


@pytest.mark.parametrize(
    "change,detail", [("archived", "sync_card_archived"), ("last_slot", "sync_review_stale")]
)
async def test_state_changes_before_apply_reads(
    client, db, apply_relation_env, sync_sessions, change, detail
):
    env = apply_relation_env[:3]
    rt = apply_relation_env[4]
    rt.cardinality = "1:n"
    await db.flush()
    body = await apply_body(client, env, relation_choices())
    if change == "archived":
        env[2].status = "ARCHIVED"
    else:
        third = await create_card(db, card_type="ITComponent")
        await create_relation(
            db, type_key="uses", source_id=apply_relation_env[3].id, target_id=third.id
        )
    await db.flush()
    response = await apply_request(client, env, body)
    assert response.status_code == 409, response.text
    assert response.json()["detail"] == detail
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []


async def test_noop_remap_replay_matches_summary(client, db, preview_env, sync_sessions):
    from app.models.enterprise_object import EnterpriseObject, EnterpriseObjectCardMapping

    db.add(EnterpriseObject(key="Device", name="Device", layer="technology"))
    await db.flush()
    db.add(
        EnterpriseObjectCardMapping(
            card_type_key="ITComponent",
            card_subtype_key=None,
            enterprise_object_key="Device",
            is_ldv_default=True,
        )
    )
    await db.flush()
    body = await apply_body(client, preview_env, [{"subject_id": "e", "action": "remap_element"}])
    first = await apply_request(client, preview_env, body)
    assert first.status_code == 200, first.text
    assert first.json()["summary"]["diagram_changes"] == 0
    retry = await apply_request(client, preview_env, body)
    assert retry.status_code == 200, retry.text
    assert retry.json() == first.json() | {"replayed": True}


async def test_apply_metadata_has_hashes_and_source_diagram(
    client, db, apply_relation_env, sync_sessions
):
    import hashlib

    from app.models.mutation_batch import MutationBatch

    env = apply_relation_env[:3]
    apply_relation_env[4].attributes_schema = [{"key": "amount", "label": "Amount", "type": "cost"}]
    await db.flush()
    choices = relation_choices()
    choices[0]["attributes"] = {"amount": 9632}
    body = await apply_body(client, env, choices)
    response = await apply_request(client, env, body)
    assert response.status_code == 200, response.text
    entry = (await db.scalars(select(Event).where(Event.event_type == "diagram.updated"))).one()
    assert entry.data["xml_sha256"] == {
        "old": hashlib.sha256(body["snapshot_xml"].encode()).hexdigest(),
        "new": hashlib.sha256(response.json()["data"]["xml"].encode()).hexdigest(),
    }
    batch = (await db.scalars(select(MutationBatch))).one()
    assert batch.summary["diagram_id"] == str(env[1].id)
    assert batch.summary["created"] == 1
    import json

    metadata = json.dumps({"event": entry.data, "batch": batch.summary})
    assert "<" not in metadata
    assert "attributes" not in metadata
    assert '"amount"' not in metadata
    assert "snapshot_xml" not in metadata


async def test_capacity_already_invalid_in_preview_stays_422(
    client, db, apply_relation_env, sync_sessions
):
    env = apply_relation_env[:3]
    apply_relation_env[4].cardinality = "1:n"
    third = await create_card(db, card_type="ITComponent")
    await create_relation(
        db, type_key="uses", source_id=apply_relation_env[3].id, target_id=third.id
    )
    await db.flush()
    body = await apply_body(client, env, relation_choices())
    response = await apply_request(client, env, body)
    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "sync_invalid_operation"
    assert list(await db.scalars(select(ArchimateSyncSubmission))) == []


@pytest.fixture
async def preview_env(db, admin_user):
    db.add(AppSettings(id="default", general_settings={"archimateEnabled": True}))
    await create_card_type(db, key="ITComponent")
    card = await create_card(db, card_type="ITComponent", name="Current", subtype="Hardware")
    diagram = Diagram(
        name="Native",
        kind="archimate",
        archimate_version="3.2",
        data={"format": "archimate-exchange-3.1", "xml": XML.replace(str(CARD), str(card.id))},
    )
    db.add(diagram)
    await db.flush()
    return admin_user, diagram, card


def request(diagram, **changes):
    return (
        dict(
            expected_digest=content_digest(diagram, []),
            snapshot_xml=diagram.data["xml"],
            choices=[],
        )
        | changes
    )


async def preview(client, env, **changes):
    user, diagram, _ = env
    return await client.post(
        f"/api/v1/archimate/diagrams/{diagram.id}/sync/preview",
        headers=auth_headers(user),
        json=request(diagram, **changes),
    )


@pytest.mark.parametrize("operation", ["preview", "apply"])
async def test_excessive_xml_depth_sync_refusal_persists_no_edits(
    client, db, preview_env, sync_sessions, operation
):
    from uuid import uuid4

    from app.services.archimate.sync_preview import operation_id
    from tests.services.test_archimate_rewrite_depth import nested_xml

    user, diagram, card = preview_env
    diagram.data = diagram.data | {"xml": nested_xml(diagram.data["xml"], "e")}
    await db.flush()
    before = deepcopy(diagram.data)
    body = request(diagram)
    if operation == "apply":
        body |= {
            "submission_uuid": str(uuid4()),
            "review_fingerprint": "0" * 64,
            "choices": [{"subject_id": "n", "action": "refresh_name"}],
            "selected_operation_ids": [operation_id(diagram.id, "n", "refresh_name")],
        }
    response = await client.post(
        f"/api/v1/archimate/diagrams/{diagram.id}/sync/{operation}",
        headers=auth_headers(user),
        json=body,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "sync_limit_exceeded"
    await db.refresh(diagram)
    await db.refresh(card)
    assert diagram.data == before
    assert not diagram.archimate_sync_enabled
    assert card.name == "Current"
    for model in (Relation, Event, ArchimateSyncSubmission):
        assert list(await db.scalars(select(model))) == []


async def test_preview_no_writes(client, db, preview_env):
    _, diagram, card = preview_env
    data = deepcopy(diagram.data)
    writes = []

    def record(session, flush_context, instances):
        writes.extend([*session.new, *session.dirty, *session.deleted])

    event.listen(db.sync_session, "before_flush", record)
    try:
        response = await preview(client, preview_env)
    finally:
        event.remove(db.sync_session, "before_flush", record)
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["selected"] == 0
    assert writes == []
    await db.refresh(diagram)
    await db.refresh(card)
    assert diagram.data == data
    assert card.name == "Current"
    assert not diagram.archimate_sync_enabled
    for model in (Relation, Event, ArchimateSyncSubmission):
        assert list(await db.scalars(select(model))) == []


@pytest.mark.parametrize(
    "choices",
    [
        [{"subject_id": "missing", "action": "refresh_name"}],
        [{"subject_id": "e", "action": "refresh_name"}],
        [
            {"subject_id": "n", "action": "refresh_name"},
            {"subject_id": "n", "action": "refresh_name"},
        ],
        [{"subject_id": "n", "action": "refresh_name", "name": "client label"}],
    ],
)
async def test_preview_rejects_invalid_selection(client, preview_env, choices):
    assert (await preview(client, preview_env, choices=choices)).status_code == 422


async def test_preview_rejects_bad_xml_and_stale_digest(client, preview_env):
    assert (await preview(client, preview_env, snapshot_xml="<broken")).status_code == 422
    assert (await preview(client, preview_env, expected_digest="0" * 64)).status_code == 409


async def test_preview_rejects_different_valid_xml_with_current_digest(client, preview_env):
    diagram = preview_env[1]
    changed = diagram.data["xml"].replace("<name>Old</name>", "<name>Not saved</name>")
    response = await preview(client, preview_env, snapshot_xml=changed)
    assert response.status_code == 422
    assert response.json()["detail"] == "sync_invalid_reference"


async def test_preview_missing_module_and_grants(client, db, preview_env):
    await create_role(
        db, key="preview_reader", permissions={"archimatediagrams.business.view": True}
    )
    user = await create_user(db, role="preview_reader")
    assert (await preview(client, (user, *preview_env[1:]))).status_code == 403
    settings = await db.get(AppSettings, "default")
    settings.general_settings = {"archimateEnabled": False}
    await db.flush()
    assert (await preview(client, preview_env)).status_code == 403


async def test_preview_hidden_subject_returns_generic_404(client, db, preview_env):
    await create_role(
        db,
        key="preview_manager",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="preview_manager")
    card_type = await db.scalar(select(CardType).where(CardType.key == "ITComponent"))
    card_type.role_permissions = {"preview_manager": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    response = await preview(client, (user, *preview_env[1:]))
    assert response.status_code == 404
    assert response.json() == {"detail": "Diagram not found"}


async def test_preview_manager_without_relation_rights_sees_rename(client, db, preview_env):
    await create_role(
        db,
        key="native_only",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="native_only")
    response = await preview(
        client, (user, *preview_env[1:]), choices=[{"subject_id": "n", "action": "refresh_name"}]
    )
    assert response.status_code == 200, response.text
    assert response.json()["summary"]["selected"] == 1
    assert response.json()["issues"] == []


@pytest.mark.parametrize("count,kind", [(1001, "cards"), (3001, "relations")])
async def test_preview_whole_review_limits(client, db, preview_env, count, kind):
    diagram = preview_env[1]
    xml = diagram.data["xml"]
    if kind == "cards":
        extra_ids = [(await create_card(db, card_type="ITComponent")).id for _ in range(count - 1)]
        xml = xml.replace(
            "</elements>",
            "".join(
                f'<element identifier="extra{i}" xsi:type="Device"><properties>'
                '<property propertyDefinitionRef="propid-turboea-cardId">'
                f"<value>{card_id}</value></property></properties></element>"
                for i, card_id in enumerate(extra_ids)
            )
            + "</elements>",
        )
    else:
        xml = xml.replace(
            "</elements>",
            "</elements><relationships>"
            + "".join(
                f'<relationship identifier="extra{i}" xsi:type="Association" '
                'source="e" target="e"/>'
                for i in range(count)
            )
            + "</relationships>",
        )
    diagram.data = diagram.data | {"xml": xml}
    await db.flush()
    response = await preview(client, preview_env)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "sync_limit_exceeded"


async def test_preview_parse_outside_transaction_and_only_once(
    client, db, preview_env, monkeypatch
):
    from app.services.archimate import sync_save

    original = sync_save.parse_sync_snapshot
    calls = []

    def parse(xml):
        assert not db.in_transaction()
        calls.append(xml)
        return original(xml)

    monkeypatch.setattr(sync_save, "parse_sync_snapshot", parse)
    assert (await preview(client, preview_env)).status_code == 200
    assert len(calls) == 1


async def test_preview_permitted_attribute_values_and_fingerprint_ignore_protected_costs(
    client, db, preview_env
):
    _, diagram, source = preview_env
    target = await create_card(db, card_type="ITComponent", name="Target")
    snapshot, _ = relation_env()
    xml = (
        snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    )
    diagram.data = diagram.data | {"xml": xml}
    rt = await create_relation_type(
        db,
        key="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        attributes_schema=[
            {"key": "mode", "type": "text"},
            {"key": "privateAmount", "type": "cost"},
        ],
    )
    rt.archimate_type = "Serving"
    relation = await create_relation(
        db,
        type_key="uses",
        source_id=source.id,
        target_id=target.id,
        attributes={"mode": "readable", "privateAmount": 678123},
    )
    await create_role(
        db,
        key="no_cost_reader",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="no_cost_reader")
    env = (user, diagram, source)
    await db.flush()
    choices = [{"subject_id": "r", "action": "link_existing", "relation_type_key": "uses"}]
    first = await preview(client, env, choices=choices)
    assert first.status_code == 200, first.text
    selected = next(o for o in first.json()["operations"] if o["selected"])
    assert selected["proposed"]["attributes"] == {"mode": "readable"}
    assert selected["relation_candidates"][0]["attributes_schema"] == [
        {"key": "mode", "type": "text"}
    ]
    assert "privateAmount" not in first.text
    assert "678123" not in first.text.replace(str(relation.id), "")
    relation.attributes = {"mode": "readable", "privateAmount": 987654}
    await db.flush()
    second = await preview(client, env, choices=choices)
    assert second.json()["review_fingerprint"] == first.json()["review_fingerprint"]


async def test_preview_malformed_legacy_and_hidden_precedence(client, db, preview_env):
    diagram = preview_env[1]
    diagram.data = diagram.data | {"xml": "<broken"}
    await db.flush()
    response = await preview(client, preview_env, snapshot_xml=XML)
    assert response.status_code == 404
    assert response.json() == {"detail": "Diagram not found"}


async def test_preview_creation_needs_global_grant_even_with_endpoint_stakeholder_grants(
    client, db, preview_env
):
    from app.models.stakeholder import Stakeholder
    from tests.conftest import create_stakeholder_role_def

    _, diagram, source = preview_env
    target = await create_card(db, card_type="ITComponent", name="Target")
    snapshot, _ = relation_env()
    diagram.data = diagram.data | {
        "xml": snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    }
    rt = await create_relation_type(
        db, key="uses", source_type_key="ITComponent", target_type_key="ITComponent"
    )
    rt.archimate_type = "Serving"
    await create_role(
        db,
        key="stakeholder_native_manager",
        permissions={
            "archimatediagrams.business.view": True,
            "archimatediagrams.business.manage": True,
        },
    )
    user = await create_user(db, role="stakeholder_native_manager")
    await create_stakeholder_role_def(
        db,
        card_type_key="ITComponent",
        key="writer",
        permissions={"card.view": True, "card.manage_relations": True},
    )
    db.add_all(
        [Stakeholder(user_id=user.id, card_id=card.id, role="writer") for card in (source, target)]
    )
    await db.flush()
    response = await preview(
        client,
        (user, diagram, source),
        choices=[{"subject_id": "r", "action": "create_relation", "relation_type_key": "uses"}],
    )
    assert response.status_code == 200, response.text
    op = next(o for o in response.json()["operations"] if o["selected"])
    assert op["blocked_reason"] == "relation_permission_denied"


async def test_preview_reads_only_relevant_relation_details_and_narrow_external_slots(
    client, db, preview_env
):
    _, diagram, source = preview_env
    target, undrawn, external = [await create_card(db, card_type="ITComponent") for _ in range(3)]
    snapshot, _ = relation_env()
    xml = (
        snapshot.to_xml()
        .replace(str(CARD), str(source.id))
        .replace(str(UUID(int=22)), str(target.id))
    )
    xml = xml.replace(
        "</ns0:elements>",
        '<ns0:element identifier="extra" xsi:type="Device">'
        '<ns0:properties><ns0:property propertyDefinitionRef="propid-turboea-cardId">'
        f"<ns0:value>{undrawn.id}</ns0:value></ns0:property></ns0:properties>"
        "</ns0:element></ns0:elements>",
    )
    diagram.data = diagram.data | {"xml": xml}
    rt = await create_relation_type(
        db,
        key="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        cardinality="1:n",
    )
    rt.archimate_type = "Serving"
    unrelated = [
        await create_relation(
            db,
            type_key="uses",
            source_id=source.id,
            target_id=c.id,
            attributes={"large": "private" * 1000},
        )
        for c in (undrawn, external)
    ]
    ids = {row.id for row in unrelated}
    for row in unrelated:
        db.expunge(row)
    loaded = set()

    def record(session, instance):
        if isinstance(instance, Relation):
            loaded.add(instance.id)

    event.listen(db.sync_session, "loaded_as_persistent", record)
    try:
        response = await preview(
            client,
            preview_env,
            choices=[{"subject_id": "r", "action": "create_relation", "relation_type_key": "uses"}],
        )
    finally:
        event.remove(db.sync_session, "loaded_as_persistent", record)
    assert response.status_code == 200, response.text
    assert loaded.isdisjoint(ids)
    selected = next(o for o in response.json()["operations"] if o["selected"])
    assert selected["blocked_reason"] == "cardinality_exceeded"
