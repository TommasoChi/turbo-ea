"""Persist Sync through the HTTP boundary with real database writes."""

import hashlib
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.models.archimate_sync_submission import ArchimateSyncSubmission
from app.models.audit_log import AuditLogEntry
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.relation import Relation
from app.services.archimate import sync_apply
from app.services.archimate.sync_revision import content_digest
from app.services.archimate.sync_save import native_card_ids, replace_native_card_ids
from app.services.card_read_scope import CardReadScope
from app.services.event_bus import request_batch_id
from tests.api.test_archimate_sync import apply_relation_env as apply_relation_env
from tests.api.test_archimate_sync import apply_request, preview, relation_choices
from tests.api.test_archimate_sync import preview_env as preview_env
from tests.api.test_archimate_sync import sync_sessions as sync_sessions
from tests.conftest import create_card, create_card_type


@pytest.mark.parametrize("outcome", ["created", "reused", "wrong_id"])
async def test_sync_persistence_keeps_hidden_links_records_exact_batch_and_cleans_context(
    client, db, apply_relation_env, sync_sessions, monkeypatch, outcome
):
    env = apply_relation_env[:3]
    user, diagram, source, target, rt = apply_relation_env
    await create_card_type(db, key="Private")
    hidden = await create_card(db, card_type="Private", name="Hidden database-only association")
    await replace_native_card_ids(db, diagram.id, set(), {hidden.id})
    rt.attributes_schema = [{"key": "note", "type": "text", "label": "Note"}]
    await db.flush()
    original = deepcopy(diagram.data)
    scope = CardReadScope(
        role_key="admin",
        wildcard=False,
        base_view=True,
        denied_types=frozenset({"Private"}),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(),
    )
    from unittest.mock import AsyncMock

    monkeypatch.setattr(CardReadScope, "load", AsyncMock(return_value=scope))
    choices = relation_choices() + [{"subject_id": "n", "action": "refresh_name"}]
    choices[0]["attributes"] = {"note": "Reviewed"}
    digest = content_digest(diagram, {hidden.id})
    reviewed = await preview(client, env, choices=choices, expected_digest=digest)
    assert reviewed.status_code == 200, reviewed.text
    review = reviewed.json()
    body = dict(
        expected_digest=digest,
        snapshot_xml=diagram.data["xml"],
        choices=choices,
        review_fingerprint=review["review_fingerprint"],
        submission_uuid=str(uuid4()),
        selected_operation_ids=[
            op["operation_id"] for op in review["operations"] if op["selected"]
        ],
    )
    writes = []
    upsert = sync_apply.writer.upsert_relation

    async def record_write(session, actor, **kwargs):
        context = sync_apply.writer._relation_write_locks.get()
        writes.append((actor, kwargs, context, request_batch_id.get()))
        row, reused, changed = await upsert(session, actor, **kwargs)
        if outcome == "wrong_id":
            row.id = uuid4()
        return row, outcome == "reused", changed

    monkeypatch.setattr(sync_apply.writer, "upsert_relation", record_write)
    old_locks = sync_apply.writer._relation_write_locks.get()
    old_batch = request_batch_id.get()
    response = await apply_request(client, env, body)
    assert sync_apply.writer._relation_write_locks.get() is old_locks
    assert request_batch_id.get() == old_batch
    assert len(writes) == 1
    actor, call, locks, batch_id = writes[0]
    assert actor.user_id == user.id
    assert actor.effective_role == "admin"
    assert call["type_key"] == rt.key
    assert (call["source_id"], call["target_id"]) == (target.id, source.id)
    assert call["attributes"] == {"note": "Reviewed"}
    assert call["create_only"] is True
    assert isinstance(call["planned_id"], UUID)
    assert isinstance(call["deferred_messages"], list)
    assert locks.tuples == frozenset({(rt.key, target.id, source.id)})
    assert locks.endpoint_ids == frozenset({target.id, source.id})
    if outcome != "created":
        assert response.status_code == 409, response.text
        assert response.json()["detail"] == "sync_review_stale"
        await db.refresh(diagram)
        assert diagram.data == original
        assert await native_card_ids(db, diagram.id) == {hidden.id}
        for model in (Relation, Event, ArchimateSyncSubmission, MutationBatch, AuditLogEntry):
            assert list(await db.scalars(select(model))) == []
        return
    assert response.status_code == 200, response.text
    result = response.json()
    row = (await db.scalars(select(Relation))).one()
    assert row.id == call["planned_id"]
    assert row.attributes == {"note": "Reviewed"}
    assert (row.source_id, row.target_id) == (target.id, source.id)
    assert await native_card_ids(db, diagram.id) == {source.id, target.id, hidden.id}
    batch = (await db.scalars(select(MutationBatch))).one()
    assert batch.id == batch_id
    assert batch.tool_name == "archimate_sync"
    assert batch.actor_user_id == user.id
    assert batch.origin == "web"
    assert batch.committed_at is not None
    assert batch.summary == {
        "created": 1,
        "diagram_id": str(diagram.id),
        "diagram_name": diagram.name,
    }
    event = (await db.scalars(select(Event).where(Event.event_type == "diagram.updated"))).one()
    assert event.user_id == user.id
    assert event.batch_id == batch.id
    assert event.data == dict(
        id=str(diagram.id),
        name=diagram.name,
        xml_changed=True,
        xml_chars={"old": len(original["xml"]), "new": len(result["data"]["xml"])},
        xml_sha256={
            "old": hashlib.sha256(original["xml"].encode()).hexdigest(),
            "new": hashlib.sha256(result["data"]["xml"].encode()).hexdigest(),
        },
        added_card_ids=sorted([str(source.id), str(target.id)]),
        removed_card_ids=[],
    )
    receipt = (await db.scalars(select(ArchimateSyncSubmission))).one()
    assert receipt.actor_id == user.id
    assert receipt.effective_actor_id == user.id
    assert receipt.effective_role_key == "admin"
    assert receipt.mutation_batch_id == batch.id
    assert receipt.operation_results == result["operations"]
    audit = (await db.scalars(select(AuditLogEntry))).one()
    assert audit.action == "archimate.sync"
    assert audit.actor_user_id == user.id
