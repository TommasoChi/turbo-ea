"""Rollback of governance writes — risks, stakeholder roles, tags, draft
decisions — on top of the card / relation coverage that already existed.

Each test writes through the same services the routes and the extension
bridges use (so the events carry exactly what production rows carry),
under a ``request_batch_id`` so they land in one batch, then plans and
executes the rollback of that batch.
"""

from __future__ import annotations

import uuid
from datetime import UTC
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models.architecture_decision import ArchitectureDecision
from app.models.diagram import Diagram
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.relation import Relation
from app.models.risk import Risk, RiskCard
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.models.tag import CardTag, Tag, TagGroup
from app.models.todo import Todo
from app.services import (
    adr_service,
    card_write_service,
    risk_service,
    stakeholder_service,
    tag_service,
)
from app.services.bo_relationship_constants import ER_RELATION
from app.services.event_bus import event_bus, request_batch_id
from app.services.rollback_service import _lock_inverse_writes, execute_rollback, plan_rollback
from tests.conftest import (
    create_budget_line,
    create_card,
    create_card_type,
    create_relation,
    create_user,
)


async def test_execute_checks_authorization_before_conflict_details(monkeypatch):
    from app.services import rollback_service as rs

    sequence = []
    ops = [{"op": "restore_card_fields", "card_id": str(uuid.uuid4())}]

    async def lock(*args):
        sequence.append("lock")

    async def authorize(operations):
        sequence.append("authorize")
        assert operations is ops
        raise HTTPException(403, "Insufficient permissions")

    async def conflict(*args):
        sequence.append("conflict")
        return [{"id": "private-batch"}]

    monkeypatch.setattr(rs, "_lock_inverse_writes", lock)
    monkeypatch.setattr(rs, "_find_conflicting_batches", conflict)
    create = AsyncMock()
    monkeypatch.setattr(rs, "create_batch", create)
    with pytest.raises(HTTPException) as exc:
        await rs.execute_rollback(
            object(), object(), uuid.uuid4(), events=[], operations=ops, authorize=authorize
        )
    assert exc.value.status_code == 403
    assert "private-batch" not in str(exc.value.detail)
    assert sequence == ["lock", "authorize"]
    create.assert_not_awaited()


async def test_execute_checks_conflicts_after_lock_and_authorization(monkeypatch):
    from app.services import rollback_service as rs

    sequence = []

    async def lock(*args):
        sequence.append("lock")

    async def authorize(operations):
        sequence.append("authorize")

    async def conflict(*args):
        sequence.append("conflict")
        return [{"id": "later"}]

    monkeypatch.setattr(rs, "_lock_inverse_writes", lock)
    monkeypatch.setattr(rs, "_find_conflicting_batches", conflict)
    create = AsyncMock()
    monkeypatch.setattr(rs, "create_batch", create)
    with pytest.raises(HTTPException) as exc:
        await rs.execute_rollback(
            object(), object(), uuid.uuid4(), events=[], operations=[], authorize=authorize
        )
    assert exc.value.status_code == 409
    assert sequence == ["lock", "authorize", "conflict"]
    create.assert_not_awaited()


async def _open_batch(db, actor) -> MutationBatch:
    batch = MutationBatch(tool_name="ext:test", actor_user_id=actor.id, dry_run=False)
    db.add(batch)
    await db.flush()
    return batch


class _InBatch:
    """Stamp every event published inside the block with ``batch.id``."""

    def __init__(self, batch: MutationBatch) -> None:
        self.batch = batch

    def __enter__(self):
        self._token = request_batch_id.set(self.batch.id)
        return self

    def __exit__(self, *exc):
        request_batch_id.reset(self._token)


async def _events(db, batch, event_type: str) -> list[Event]:
    rows = await db.execute(
        select(Event).where(Event.batch_id == batch.id, Event.event_type == event_type)
    )
    return list(rows.scalars().all())


@pytest.mark.parametrize(
    "original_type, original_data, later_type, later_data",
    [
        ("card.updated", {}, "card.updated", {"id": ""}),
        ("card.updated", {}, "stakeholder.added", {}),
        ("card.updated", {}, "tag.added", {}),
        ("adr.created", {"id": "entity"}, "adr.signed", {"adr_id": "entity"}),
        ("adr.created", {"id": "entity"}, "adr.signed", {"adr_id": "", "id": "entity"}),
        ("diagram.created", {"id": "entity"}, "diagram.updated", {"id": "entity"}),
    ],
)
async def test_conflict_scan_finds_later_entity_events(
    db, actor, original_type, original_data, later_type, later_data
):
    from datetime import UTC, datetime

    from app.services.rollback_service import _find_conflicting_batches

    card = await create_card(db, name="Conflict scan")
    batch = await _open_batch(db, actor)
    later = await _open_batch(db, actor)
    older = await _open_batch(db, actor)
    batch.created_at = datetime(2025, 1, 2, tzinfo=UTC)
    later.created_at = datetime(2025, 1, 3, tzinfo=UTC)
    older.created_at = datetime(2025, 1, 1, tzinfo=UTC)
    original = Event(event_type=original_type, data=original_data, card_id=card.id)
    for other in (later, older):
        db.add(Event(event_type=later_type, data=later_data, card_id=card.id, batch_id=other.id))
    await db.flush()

    conflicts = await _find_conflicting_batches(db, batch, [original])
    expected = str(card.id) if original_type.startswith("card.") else "entity"
    assert [(item["batch_id"], item["touched_entities"]) for item in conflicts] == [
        (str(later.id), [expected])
    ]


def _ops(result: dict, op: str) -> list[dict]:
    return [r for r in result["results"] if r["op"] == op]


@pytest.fixture
async def actor(db):
    return await create_user(db, role="admin", display_name="Batch Actor")


class TestRiskRollback:
    async def test_created_risk_is_deleted_with_its_links_and_owner_todo(self, db, actor):
        owner = await create_user(db, role="member", display_name="Risk Owner")
        card_a = await create_card(db, name="App A")
        card_b = await create_card(db, name="App B")
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            risk = await risk_service.create_risk(
                db,
                title="Unowned cost centre",
                card_ids=[card_a.id, card_b.id],
                owner_id=owner.id,
                actor_id=None,
                event_extra={"ext": "test"},
            )
        risk_id = risk.id
        link = risk_service.risk_link(risk)
        assert len(await _events(db, batch, "risk.added")) == 2  # fan-out per card
        assert (await _events(db, batch, "risk.added"))[0].data["created"] is True
        todos = (await db.execute(select(Todo).where(Todo.link == link))).scalars().all()
        assert len(todos) == 1

        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        deletes = [o for o in plan["operations"] if o["op"] == "delete_risk"]
        assert len(deletes) == 1, "the per-card fan-out collapses to one reversal"
        assert deletes[0]["detail"] == risk.reference

        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "delete_risk")[0]["status"] == "ok"
        assert (
            await db.execute(select(Risk).where(Risk.id == risk_id))
        ).scalar_one_or_none() is None
        assert (
            await db.execute(select(RiskCard).where(RiskCard.risk_id == risk_id))
        ).scalars().all() == []
        assert (await db.execute(select(Todo).where(Todo.link == link))).scalars().all() == []
        # The reversal is itself a batch that references the original.
        rb = await db.get(MutationBatch, uuid.UUID(result["rollback_batch_id"]))
        assert rb.summary["reverses_batch_id"] == str(batch.id)

    async def test_linking_an_existing_risk_rolls_back_to_an_unlink(self, db, actor):
        card_a = await create_card(db, name="App A")
        card_b = await create_card(db, name="App B")
        earlier = await _open_batch(db, actor)
        with _InBatch(earlier):
            risk = await risk_service.create_risk(
                db, title="Existing", card_ids=[card_a.id], actor_id=None
            )
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await risk_service.link_cards(db, risk.id, [card_b.id])
            await risk_service.publish_risk_event(
                db, risk, "risk.added", [card_b.id], actor_id=None
            )

        plan = await plan_rollback(db, batch)
        assert [o["op"] for o in plan["operations"]] == ["unlink_risk_card"]
        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "unlink_risk_card")[0]["status"] == "ok"
        still = (await db.execute(select(Risk).where(Risk.id == risk.id))).scalar_one_or_none()
        assert still is not None, "the risk itself was not created by this batch"
        linked = await risk_service.linked_card_ids(db, risk.id)
        assert linked == [card_a.id]

    async def test_update_with_changes_restores_the_old_values(self, db, actor):
        card = await create_card(db, name="App")
        owner = await create_user(db, role="member")
        risk = await risk_service.create_risk(db, title="Before", card_ids=[card.id], actor_id=None)
        before = risk_service.risk_snapshot(risk)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            risk.title = "After"
            risk.owner_id = owner.id
            risk.initial_probability = "high"
            risk.initial_level = risk_service.derive_level("high", risk.initial_impact) or "medium"
            await db.flush()
            await risk_service.sync_owner_todo(db, risk, actor_id=None, previous_owner=None)
            changes = risk_service.risk_changes(before, risk)
            assert set(changes) == {"title", "owner_id", "initial_probability"}
            await risk_service.publish_risk_event(
                db,
                risk,
                "risk.updated",
                [card.id],
                actor_id=None,
                extra={"fields": sorted(changes), "changes": changes},
            )
        link = risk_service.risk_link(risk)
        assert len((await db.execute(select(Todo).where(Todo.link == link))).scalars().all()) == 1

        plan = await plan_rollback(db, batch)
        assert [o["op"] for o in plan["operations"]] == ["restore_risk_fields"]
        assert plan["operations"][0]["fields"]["title"] == "Before"
        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "restore_risk_fields")[0]["status"] == "ok"
        await db.refresh(risk)
        assert risk.title == "Before"
        assert risk.owner_id is None
        assert risk.initial_probability == "medium"
        assert risk.initial_level == risk_service.derive_level("medium", risk.initial_impact)
        # Clearing the owner again removes the Todo the update had created.
        assert (await db.execute(select(Todo).where(Todo.link == link))).scalars().all() == []

    async def test_update_without_changes_and_removal_stay_unsupported(self, db, actor):
        card = await create_card(db, name="App")
        risk = await risk_service.create_risk(db, title="R", card_ids=[card.id], actor_id=None)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await risk_service.publish_risk_event(
                db, risk, "risk.updated", [card.id], actor_id=None, extra={"fields": ["title"]}
            )
            await risk_service.publish_risk_event(
                db, risk, "risk.removed", [card.id], actor_id=None
            )
        plan = await plan_rollback(db, batch)
        assert plan["operations"] == []
        assert sorted(e["event_type"] for e in plan["unsupported_events"]) == [
            "risk.removed",
            "risk.updated",
        ]


class TestStakeholderRollback:
    async def _assign(self, db, card, user, role="responsible"):
        row = Stakeholder(card_id=card.id, user_id=user.id, role=role)
        db.add(row)
        await db.flush()
        await stakeholder_service.publish_stakeholder_event(
            db,
            "stakeholder.added",
            row,
            role_label="Responsible",
            user_display_name=user.display_name,
            actor_id=None,
        )
        return row

    async def test_assignment_is_removed_and_payload_names_no_user_id(self, db, actor):
        card = await create_card(db, name="App")
        person = await create_user(db, role="member", display_name="Owner")
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await self._assign(db, card, person)

        plan = await plan_rollback(db, batch)
        (op,) = plan["operations"]
        assert op["op"] == "remove_stakeholder"
        assert op["stakeholder_user_id"] == str(person.id)
        assert "user_id" not in op, "a user_id key would push the rollback event over SSE"
        assert op["detail"] == "Owner · Responsible"

        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "remove_stakeholder")[0]["status"] == "ok"
        assert (
            await stakeholder_service.find_assignment(db, card.id, person.id, "responsible")
        ) is None
        published = (
            (
                await db.execute(
                    select(Event).where(Event.event_type == "rollback.remove_stakeholder")
                )
            )
            .scalars()
            .all()
        )
        assert len(published) == 1
        assert "user_id" not in published[0].data

    async def test_removal_is_reassigned_and_role_change_restored(self, db, actor):
        card = await create_card(db, name="App")
        person = await create_user(db, role="member", display_name="Owner")
        row = await self._assign(db, card, person)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            # Role change, then removal — the reverse order restores both.
            row.role = "observer"
            await db.flush()
            await stakeholder_service.publish_stakeholder_event(
                db,
                "stakeholder.role_changed",
                row,
                role_label="Observer",
                user_display_name=person.display_name,
                actor_id=None,
                extra={"old_role": "responsible", "old_role_label": "Responsible"},
            )
            await stakeholder_service.publish_stakeholder_event(
                db,
                "stakeholder.removed",
                row,
                role_label="Observer",
                user_display_name=person.display_name,
                actor_id=None,
            )
            await db.delete(row)
            await db.flush()

        result = await execute_rollback(db, batch, actor.id)
        statuses = {r["op"]: r["status"] for r in result["results"]}
        assert statuses == {"assign_stakeholder": "ok", "restore_stakeholder_role": "ok"}
        assert await stakeholder_service.find_assignment(db, card.id, person.id, "responsible")
        assert (
            await stakeholder_service.find_assignment(db, card.id, person.id, "observer")
        ) is None


class TestTagRollback:
    async def _tag(self, db, name="Strategic"):
        group = TagGroup(name=f"Group {uuid.uuid4().hex[:6]}", mode="multi")
        db.add(group)
        await db.flush()
        tag = Tag(name=name, tag_group_id=group.id)
        db.add(tag)
        await db.flush()
        return tag

    async def test_added_tag_is_removed_and_removed_tag_is_re_added(self, db, actor):
        card = await create_card(db, name="App")
        kept = await self._tag(db, "Kept")
        added = await self._tag(db, "Added")
        await tag_service.set_card_tags(db, card, [kept.id], mode="replace", actor_id=None)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await tag_service.set_card_tags(db, card, [added.id], mode="replace", actor_id=None)
        assert await tag_service.card_tag_ids(db, card.id) == [added.id]

        plan = await plan_rollback(db, batch)
        assert sorted(o["op"] for o in plan["operations"]) == ["add_card_tag", "remove_card_tag"]
        assert {o["detail"] for o in plan["operations"]} == {"Kept", "Added"}
        result = await execute_rollback(db, batch, actor.id)
        assert {r["op"]: r["status"] for r in result["results"]} == {
            "add_card_tag": "ok",
            "remove_card_tag": "ok",
        }
        assert await tag_service.card_tag_ids(db, card.id) == [kept.id]

    async def test_rollback_is_idempotent_on_a_tag_already_gone(self, db, actor):
        card = await create_card(db, name="App")
        tag = await self._tag(db)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await tag_service.set_card_tags(db, card, [tag.id], mode="add", actor_id=None)
        await db.execute(CardTag.__table__.delete().where(CardTag.card_id == card.id))
        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "remove_card_tag")[0]["reason"] == "already_removed"


class TestDecisionRollback:
    async def test_draft_is_deleted_and_a_signed_one_is_left(self, db, actor):
        card = await create_card(db, name="App")
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            draft = await adr_service.create_decision(
                db, title="Draft", linked_card_ids=[card.id], created_by=actor.id
            )
            signed = await adr_service.create_decision(db, title="Signed", created_by=actor.id)
        signed.status = "signed"
        await db.flush()
        events = await _events(db, batch, "adr.created")
        assert len(events) == 2
        assert all(e.card_id is None for e in events)
        assert {e.data["adr_id"] for e in events} == {str(draft.id), str(signed.id)}

        plan = await plan_rollback(db, batch)
        assert sorted(o["detail"] for o in plan["operations"]) == sorted(
            [draft.reference_number, signed.reference_number]
        )
        result = await execute_rollback(db, batch, actor.id)
        by_id = {r["adr_id"]: r for r in _ops(result, "delete_adr")}
        assert by_id[str(draft.id)]["status"] == "ok"
        assert by_id[str(signed.id)] == {
            **by_id[str(signed.id)],
            "status": "skipped",
            "reason": "adr_not_draft",
        }
        remaining = (await db.execute(select(ArchitectureDecision.id))).scalars().all()
        assert remaining == [signed.id]

    async def test_a_created_revision_is_deleted_like_a_draft(self, db, actor):
        from app.services import decision_standing as ds

        source = await adr_service.create_decision(db, title="Signed", publish=False)
        source.status = "signed"
        await db.flush()
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            revision = await adr_service.create_revision(
                db, source, created_by=actor.id, register=await ds.load_register(db)
            )
        revision_id = revision.id
        [event] = await _events(db, batch, "adr.created")
        assert event.data["revision_of"] == str(source.id)

        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        assert [(o["op"], o["adr_id"], o["detail"]) for o in plan["operations"]] == [
            ("delete_adr", str(revision_id), f"{source.reference_number} · Rev 2")
        ]
        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "delete_adr")[0]["status"] == "ok"
        remaining = (await db.execute(select(ArchitectureDecision.id))).scalars().all()
        assert remaining == [source.id]


class TestDiagramRollback:
    async def test_created_diagram_is_deleted_and_a_published_one_is_left(self, db, actor):
        draft = Diagram(name="Draft canvas", data={"xml": "<x/>"}, created_by=actor.id)
        shared = Diagram(name="Shared canvas", data={}, created_by=actor.id)
        db.add_all([draft, shared])
        await db.flush()
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            for d in (draft, shared):
                await event_bus.publish(
                    "diagram.created",
                    {"id": str(d.id), "name": d.name, "card_ids": []},
                    db=db,
                    user_id=actor.id,
                )
            await event_bus.publish(
                "diagram.updated",
                {"id": str(draft.id), "name": draft.name, "changes": {}},
                db=db,
                user_id=actor.id,
            )
        shared.is_published = True
        await db.flush()

        plan = await plan_rollback(db, batch)
        assert sorted(o["diagram_id"] for o in plan["operations"]) == sorted(
            [str(draft.id), str(shared.id)]
        )
        assert [u["event_type"] for u in plan["unsupported_events"]] == ["diagram.updated"]
        assert plan["unsupported_events"][0]["reason"] == (
            "diagram.updated is not reversed: The previous canvas is not snapshotted."
        )

        result = await execute_rollback(db, batch, actor.id)
        by_id = {r["diagram_id"]: r for r in _ops(result, "delete_diagram")}
        assert by_id[str(draft.id)]["status"] == "ok"
        assert by_id[str(shared.id)]["status"] == "skipped"
        assert by_id[str(shared.id)]["reason"] == "diagram_published"
        remaining = (await db.execute(select(Diagram.id))).scalars().all()
        assert remaining == [shared.id]


class TestMixedBatch:
    async def test_card_with_tag_and_risk_rolls_back_clean_and_todos_stay(self, db, actor):
        """A created card, a tag on it and a risk against it in one batch —
        the order the ops run in must not matter, and the todo the batch
        also wrote is reported, never touched."""
        person = await create_user(db, role="member")
        group = TagGroup(name="G", mode="multi")
        db.add(group)
        await db.flush()
        tag = Tag(name="T", tag_group_id=group.id)
        db.add(tag)
        await db.flush()
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            card = await create_card(db, name="New App")
            from app.services.event_bus import event_bus

            await event_bus.publish("card.created", {"id": str(card.id)}, db=db, card_id=card.id)
            await tag_service.set_card_tags(db, card, [tag.id], mode="add", actor_id=None)
            await risk_service.create_risk(
                db, title="R", card_ids=[card.id], owner_id=person.id, actor_id=None
            )
            todo = Todo(card_id=card.id, description="Please review", assigned_to=person.id)
            db.add(todo)
            await db.flush()
            await event_bus.publish("todo.created", {"id": str(todo.id)}, db=db, card_id=card.id)
        card_id = card.id

        plan = await plan_rollback(db, batch)
        # A todo a PERSON created stays: the event carries no ``ext``.
        assert [e["event_type"] for e in plan["unsupported_events"]] == ["todo.created"]
        assert "not reversed" in plan["unsupported_events"][0]["reason"]
        result = await execute_rollback(db, batch, actor.id)
        assert all(r["status"] in ("ok", "skipped") for r in result["results"] if "status" in r)
        from app.models.card import Card

        assert (
            await db.execute(select(Card).where(Card.id == card_id))
        ).scalar_one_or_none() is None
        assert (await db.execute(select(Risk))).scalars().all() == []


class TestPpmRollupRollback:
    async def test_ppm_rollup_is_declined_and_the_edit_beside_it_reversed(self, db, actor):
        """An Initiative's costBudget is calculated from its PPM budget lines;
        rolling back the batch that moved it must leave it following those
        lines (which a rollback does not touch), while a plain edit of the
        same card in the same batch is still reversed."""
        from app.api.v1 import ppm

        await create_card_type(db, key="Initiative", label="Initiative")
        card = await create_card(
            db, card_type="Initiative", name="Before", attributes={"costBudget": 100.0}
        )
        await create_budget_line(db, initiative_id=card.id, amount=250.0)
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            card.name = "After"
            await event_bus.publish(
                "card.updated",
                {"id": str(card.id), "changes": {"name": {"old": "Before", "new": "After"}}},
                db=db,
                card_id=card.id,
            )
            await ppm._sync_initiative_costs(db, str(card.id), actor.id)
        card_id = card.id
        [edit, rollup] = sorted(
            await _events(db, batch, "card.updated"), key=lambda e: e.data.get("source") or ""
        )
        assert rollup.data["source"] == "ppm_cost_rollup"
        assert rollup.data["changes"]["attributes"]["new"]["costBudget"] == 250.0

        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == [
            {
                "event_id": str(rollup.id),
                "op": "unsupported",
                "event_type": "card.updated",
                "reason": (
                    "card.updated is not reversed: the change was calculated from the "
                    "project's PPM work packages, tasks, budgets and costs, which a "
                    "rollback leaves in place; the card keeps following them."
                ),
            }
        ]
        assert [(o["op"], o["event_id"]) for o in plan["operations"]] == [
            ("restore_card_fields", str(edit.id))
        ]

        result = await execute_rollback(db, batch, actor.id)
        assert [r["status"] for r in _ops(result, "restore_card_fields")] == ["ok"]
        from app.models.card import Card

        restored = (await db.execute(select(Card).where(Card.id == card_id))).scalar_one()
        await db.refresh(restored)
        assert restored.name == "Before"
        assert restored.attributes["costBudget"] == 250.0


class TestExtensionTodoRollback:
    """A todo an extension created (``data["ext"]`` on the event) is the
    batch's to take back — a rule that misfired on fifty cards left fifty
    requests nobody asked for. Everything a person did on top stays."""

    async def _ext_todo(self, db, actor, batch, *, description="Review", status="open"):
        from app.services.event_bus import event_bus

        person = await create_user(db, role="member")
        todo = Todo(
            description=description,
            assigned_to=person.id,
            status=status,
            external_source="rules",
        )
        db.add(todo)
        await db.flush()
        with _InBatch(batch):
            await event_bus.publish(
                "todo.created",
                {"todo_id": str(todo.id), "description": description, "ext": "rules"},
                db=db,
            )
        return todo

    async def test_open_extension_todo_is_deleted(self, db, actor):
        batch = await _open_batch(db, actor)
        todo = await self._ext_todo(db, actor, batch, description="Fill in the owner")
        todo_id = todo.id

        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        (op,) = plan["operations"]
        assert op["op"] == "delete_todo" and op["todo_id"] == str(todo_id)
        assert op["detail"] == "Fill in the owner"
        result = await execute_rollback(db, batch, actor.id)
        assert _ops(result, "delete_todo")[0]["status"] == "ok"
        assert (
            await db.execute(select(Todo).where(Todo.id == todo_id))
        ).scalar_one_or_none() is None

    async def test_completed_extension_todo_stays(self, db, actor):
        batch = await _open_batch(db, actor)
        todo = await self._ext_todo(db, actor, batch, status="done")
        todo_id = todo.id

        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "delete_todo")
        assert op["status"] == "skipped" and op["reason"] == "already_completed"
        assert (await db.execute(select(Todo).where(Todo.id == todo_id))).scalar_one()

    async def test_rolled_forward_occurrence_is_declined(self, db, actor):
        from app.services.event_bus import event_bus

        batch = await _open_batch(db, actor)
        todo = Todo(description="Quarterly check", external_source="rules")
        db.add(todo)
        await db.flush()
        with _InBatch(batch):
            await event_bus.publish(
                "todo.created",
                {"todo_id": str(todo.id), "ext": "rules", "rolled_forward": True},
                db=db,
            )
        plan = await plan_rollback(db, batch)
        assert plan["operations"] == []
        assert "recurring" in plan["unsupported_events"][0]["reason"]

    async def test_system_todo_is_never_deleted(self, db, actor):
        from app.services.event_bus import event_bus

        batch = await _open_batch(db, actor)
        todo = Todo(description="Sign off", is_system=True)
        db.add(todo)
        await db.flush()
        with _InBatch(batch):
            await event_bus.publish(
                "todo.created", {"todo_id": str(todo.id), "ext": "rules"}, db=db
            )
        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "delete_todo")
        assert op["status"] == "skipped" and op["reason"] == "todo_is_system"


class TestAutomationTodoRollback:
    """A to-do an automation rule created (``data["origin"] == "automation"``)
    is the batch's to take back, under the same conditions as an extension's."""

    async def _todo(self, db, batch, *, origin, status="open", is_system=False):
        from app.services.event_bus import event_bus

        todo = Todo(description="Review", status=status, is_system=is_system)
        db.add(todo)
        await db.flush()
        with _InBatch(batch):
            await event_bus.publish(
                "todo.created",
                {"todo_id": str(todo.id), "description": "Review", "origin": origin},
                db=db,
            )
        return todo

    async def test_rollback_deletes_open_automation_todo(self, db, actor):
        batch = await _open_batch(db, actor)
        todo = await self._todo(db, batch, origin="automation")
        todo_id = todo.id
        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        (op,) = plan["operations"]
        assert op["op"] == "delete_todo" and op["todo_id"] == str(todo_id)
        await execute_rollback(db, batch, actor.id)
        assert (
            await db.execute(select(Todo).where(Todo.id == todo_id))
        ).scalar_one_or_none() is None

    async def test_rollback_keeps_completed_automation_todo(self, db, actor):
        batch = await _open_batch(db, actor)
        todo = await self._todo(db, batch, origin="automation", status="done")
        todo_id = todo.id
        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "delete_todo")
        assert op["status"] == "skipped" and op["reason"] == "already_completed"
        assert (await db.execute(select(Todo).where(Todo.id == todo_id))).scalar_one()

    async def test_rollback_keeps_system_automation_todo(self, db, actor):
        batch = await _open_batch(db, actor)
        await self._todo(db, batch, origin="automation", is_system=True)
        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "delete_todo")
        assert op["status"] == "skipped" and op["reason"] == "todo_is_system"

    async def test_rollback_keeps_person_todo(self, db, actor):
        batch = await _open_batch(db, actor)
        todo = await self._todo(db, batch, origin="web")
        plan = await plan_rollback(db, batch)
        assert plan["operations"] == []
        assert [e["event_type"] for e in plan["unsupported_events"]] == ["todo.created"]
        assert (await db.execute(select(Todo).where(Todo.id == todo.id))).scalar_one()


class TestConflicts:
    async def test_a_later_batch_touching_the_same_risk_conflicts(self, db, actor):
        card = await create_card(db, name="App")
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            risk = await risk_service.create_risk(db, title="R", card_ids=[card.id], actor_id=None)
        later = MutationBatch(tool_name="update_risks", actor_user_id=actor.id, dry_run=False)
        db.add(later)
        await db.flush()
        # ``created_at`` is transaction-constant in a test, so push the later
        # batch explicitly past the first one.
        from datetime import timedelta

        later.created_at = batch.created_at + timedelta(seconds=1)
        await db.flush()
        with _InBatch(later):
            await risk_service.publish_risk_event(
                db, risk, "risk.updated", [card.id], actor_id=None, extra={"fields": ["title"]}
            )
        from fastapi import HTTPException

        with pytest.raises(HTTPException) as exc:
            await execute_rollback(db, batch, actor.id)
        assert exc.value.status_code == 409
        touched = exc.value.detail["conflicting_batches"][0]["touched_entities"]
        assert touched == [str(risk.id)]
        forced = await execute_rollback(db, batch, actor.id, force=True)
        assert forced["forced"] is True

    async def test_a_later_review_of_a_batch_created_decision_conflicts(self, client, db, actor):
        """The review events are stored (2.200.0), each in its request's
        auto-batch: asking for and giving a signature on a decision an MCP
        batch created is later work on that decision, so rolling the batch
        back reports both requests as conflicts instead of silently deleting
        a decision people have started to sign."""
        from datetime import timedelta

        from fastapi import HTTPException

        from tests.conftest import auth_headers, create_role

        await create_role(db, key="admin", label="Admin", permissions={"*": True})
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            adr = await adr_service.create_decision(db, title="Batch ADR", created_by=actor.id)
        adr_id = str(adr.id)

        asked = await client.post(
            f"/api/v1/adr/{adr_id}/request-signatures",
            json={"user_ids": [str(actor.id)]},
            headers=auth_headers(actor),
        )
        assert asked.status_code == 200, asked.text
        signed = await client.post(f"/api/v1/adr/{adr_id}/sign", headers=auth_headers(actor))
        assert signed.status_code == 200, signed.text

        later = {}
        for event_type in ("adr.signatures_requested", "adr.signed"):
            (event,) = (
                (await db.execute(select(Event).where(Event.event_type == event_type)))
                .scalars()
                .all()
            )
            assert event.data["id"] == adr_id
            later[event_type] = await db.get(MutationBatch, event.batch_id)
        # ``created_at`` is transaction-constant in a test: order them by hand.
        for offset, other in enumerate(later.values(), start=1):
            other.created_at = batch.created_at + timedelta(seconds=offset)
        await db.flush()

        with pytest.raises(HTTPException) as exc:
            await execute_rollback(db, batch, actor.id)
        assert exc.value.status_code == 409
        conflicts = sorted(exc.value.detail["conflicting_batches"], key=lambda c: c["created_at"])
        assert [(c["batch_id"], c["touched_entities"]) for c in conflicts] == [
            (str(later["adr.signatures_requested"].id), [adr_id]),
            (str(later["adr.signed"].id), [adr_id]),
        ]


class TestSurveyRollback:
    """``survey.sent`` (one event per surveyed card) reverses as ONE close:
    the survey is closed and the requests nobody has answered yet are
    dropped; an answer already given is a person's work and stays."""

    async def _sent_survey(self, db, actor, batch, *, answered: bool = False):
        from app.services.event_bus import event_bus

        a = await create_card(db, name="A")
        b = await create_card(db, name="B")
        person = await create_user(db, role="member")
        survey = Survey(
            name="Refresh",
            status="active",
            target_type_key="Application",
            target_filters={"card_ids": [str(a.id), str(b.id)]},
            target_roles=["responsible"],
            fields=[{"key": "x", "action": "maintain"}],
        )
        db.add(survey)
        await db.flush()
        db.add(SurveyResponse(survey_id=survey.id, card_id=a.id, user_id=person.id))
        db.add(
            SurveyResponse(
                survey_id=survey.id,
                card_id=b.id,
                user_id=person.id,
                status="completed" if answered else "pending",
            )
        )
        await db.flush()
        with _InBatch(batch):
            for card in (a, b):
                await event_bus.publish(
                    "survey.sent",
                    {"survey_id": str(survey.id), "name": "Refresh", "ext": "rules"},
                    db=db,
                    card_id=card.id,
                )
        return survey

    async def _responses(self, db, survey_id):
        return (
            (await db.execute(select(SurveyResponse).where(SurveyResponse.survey_id == survey_id)))
            .scalars()
            .all()
        )

    async def test_two_card_events_plan_one_close(self, db, actor):
        batch = await _open_batch(db, actor)
        survey = await self._sent_survey(db, actor, batch)
        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        (op,) = plan["operations"]
        assert op["op"] == "close_survey" and op["survey_id"] == str(survey.id)
        assert op["detail"] == "Refresh"

    async def test_apply_closes_and_drops_pending_keeps_answered(self, db, actor):
        batch = await _open_batch(db, actor)
        survey = await self._sent_survey(db, actor, batch, answered=True)
        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "close_survey")
        assert op["status"] == "ok"
        assert survey.status == "closed" and survey.closed_at is not None
        rows = await self._responses(db, survey.id)
        assert [r.status for r in rows] == ["completed"]

    async def test_second_apply_skips_an_already_closed_survey(self, db, actor):
        batch = await _open_batch(db, actor)
        survey = await self._sent_survey(db, actor, batch)
        survey.status = "closed"
        await db.flush()
        result = await execute_rollback(db, batch, actor.id)
        (op,) = _ops(result, "close_survey")
        assert op["status"] == "skipped" and op["reason"] == "already_closed"
        assert len(await self._responses(db, survey.id)) == 2


@pytest.mark.parametrize("delete_kind", ["relation", "card"])
async def test_rollback_bo_deletion_is_available_to_inventory_sync(client, db, actor, delete_kind):
    from app.models.bo_operation_receipt import BoOperationReceipt
    from app.services.card_write_service import WriteActor, upsert_relation
    from tests.conftest import auth_headers, create_card_type, create_relation_type, create_role

    await create_role(db)
    await create_card_type(db, key="DataObject", subtypes=[{"key": "Data"}])
    relation_type = "relDataObjectToDataObject"
    await create_relation_type(
        db, key=relation_type, source_type_key="DataObject", target_type_key="DataObject"
    )
    source = await create_card(db, card_type="DataObject", subtype="Data", name="Customer")
    target = await create_card(db, card_type="DataObject", subtype="Data", name="Order")
    batch = await _open_batch(db, actor)
    if delete_kind == "card":
        with _InBatch(batch):
            await event_bus.publish(
                "card.created", {"id": str(source.id)}, db=db, card_id=source.id
            )
    relation_batch = batch if delete_kind == "relation" else await _open_batch(db, actor)
    with _InBatch(relation_batch):
        link, _, _ = await upsert_relation(
            db,
            WriteActor(user_id=actor.id, display_name=actor.display_name),
            type_key=relation_type,
            source_id=source.id,
            target_id=target.id,
        )
    source_id, link_id = source.id, link.id
    headers = auth_headers(actor)
    base = "/api/v1/bo-relationship"
    saved = await client.put(f"{base}/layout", json={}, headers=headers)
    assert saved.status_code == 200, saved.text
    assert any(edge["id"] == str(link_id) for edge in saved.json()["edges"])

    rollback_actor = await create_user(db, role="admin", display_name="Rollback Actor")
    await execute_rollback(db, batch, rollback_actor.id)
    response = await client.get(f"{base}/changes", headers=headers)
    assert response.status_code == 200, response.text
    changes = response.json()["changes"]
    expected = {("edge", str(link_id), "removed")}
    if delete_kind == "card":
        expected.add(("node", str(source_id), "removed"))
    assert {(c["kind"], c["id"], c["change"]) for c in changes} == expected
    proofs = list(
        await db.scalars(
            select(BoOperationReceipt).where(BoOperationReceipt.result_id.in_([source_id, link_id]))
        )
    )
    assert len(proofs) == len(expected)
    assert all(proof.actor_id == rollback_actor.id for proof in proofs)
    accepted = [{k: change[k] for k in ("kind", "id", "revision")} for change in changes]
    synced = await client.put(
        f"{base}/layout", json={"accepted_inventory_changes": accepted}, headers=headers
    )
    assert synced.status_code == 200, synced.text
    assert all(edge["id"] != str(link_id) for edge in synced.json()["edges"])
    if delete_kind == "card":
        assert all(node["id"] != str(source_id) for node in synced.json()["nodes"])


@pytest.mark.parametrize("delete_kind", ["relation", "card", "recreate_relation", None])
async def test_rollback_prelocks_only_the_affected_endpoints(db, monkeypatch, delete_kind):
    deleted = await create_card(db, name="Deleted")
    incoming = await create_card(db, name="Incoming")
    outgoing = await create_card(db, name="Outgoing")
    direct_source = await create_card(db, name="Direct source")
    direct_target = await create_card(db, name="Direct target")
    event_card = await create_card(db, name="In event only")
    restored = await create_card(db, name="Restored fields")
    unrelated = await create_card(db, name="Unrelated")
    await create_relation(db, type_key=ER_RELATION, source_id=incoming.id, target_id=deleted.id)
    await create_relation(db, type_key=ER_RELATION, source_id=deleted.id, target_id=outgoing.id)
    direct = await create_relation(
        db, type_key=ER_RELATION, source_id=direct_source.id, target_id=direct_target.id
    )
    untouched = await create_relation(
        db, type_key=ER_RELATION, source_id=restored.id, target_id=unrelated.id
    )
    events = [
        Event(event_type="card.updated", card_id=event_card.id),
        Event(event_type="relation.created"),
    ]
    ops = [
        {"op": "restore_card_fields", "card_id": str(restored.id)},
        {
            "op": "unsupported",
            "relation_id": str(untouched.id),
            "type": ER_RELATION,
            "source_id": str(outgoing.id),
            "target_id": str(unrelated.id),
        },
        {"op": "delete_card", "card_id": "invalid"},
        {"op": "delete_relation", "relation_id": "invalid"},
    ]
    expected_cards = {event_card.id, restored.id}
    expected_relations = set()
    if delete_kind == "card":
        ops.append({"op": "delete_card", "card_id": str(deleted.id)})
        expected_cards.update((deleted.id, incoming.id, outgoing.id))
        expected_relations.update(
            ((ER_RELATION, incoming.id, deleted.id), (ER_RELATION, deleted.id, outgoing.id))
        )
    if delete_kind == "relation":
        ops.append({"op": "delete_relation", "relation_id": str(direct.id)})
        expected_cards.update((direct_source.id, direct_target.id))
        expected_relations.add((ER_RELATION, direct_source.id, direct_target.id))
    if delete_kind == "recreate_relation":
        ops.append(
            {
                "op": "recreate_relation",
                "type": ER_RELATION,
                "source_id": str(incoming.id),
                "target_id": str(direct_target.id),
            }
        )
        expected_cards.update((incoming.id, direct_target.id))
        expected_relations.add((ER_RELATION, incoming.id, direct_target.id))

    calls = []
    lock_relations = card_write_service.lock_bo_relation_writes
    lock_cards = card_write_service.lock_relation_endpoints

    async def record_relation_locks(session, pairs):
        calls.append(("relation keys", set(pairs)))
        await lock_relations(session, pairs)

    async def record_card_locks(session, card_ids):
        calls.append(("card rows", set(card_ids)))
        return await lock_cards(session, card_ids)

    monkeypatch.setattr(card_write_service, "lock_bo_relation_writes", record_relation_locks)
    monkeypatch.setattr(card_write_service, "lock_relation_endpoints", record_card_locks)
    await _lock_inverse_writes(db, events, ops)
    assert calls == [("relation keys", expected_relations), ("card rows", expected_cards)]


async def test_rollback_skips_a_relation_deleted_between_lookup_and_lock(db, actor, monkeypatch):
    source = await create_card(db, name="Source")
    target = await create_card(db, name="Target")
    relation = await create_relation(db, source_id=source.id, target_id=target.id)
    batch = await _open_batch(db, actor)
    with _InBatch(batch):
        await event_bus.publish("relation.created", {"id": str(relation.id)}, db=db)

    lock_relation = card_write_service.lock_relation_for_write

    async def delete_before_lock(session, loaded):
        # Simulate a committed deletion between the initial read and the re-read.
        await session.delete(loaded)
        await session.flush()
        return await lock_relation(session, loaded)

    monkeypatch.setattr(card_write_service, "lock_relation_for_write", delete_before_lock)
    result = await execute_rollback(db, batch, actor.id)
    assert await db.get(Relation, relation.id) is None
    [op] = _ops(result, "delete_relation")
    assert (op["relation_id"], op["status"], op["reason"]) == (
        str(relation.id),
        "skipped",
        "already_deleted",
    )


@pytest.mark.parametrize("delete_kind", ["relation", "card"])
async def test_rollback_and_inventory_relation_delete_do_not_deadlock(test_engine, delete_kind):
    import asyncio

    from sqlalchemy import delete, func
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.bo_operation_receipt import BoOperationReceipt
    from app.models.card import Card
    from app.models.card_type import CardType
    from app.models.relation import Relation
    from app.models.relation_type import RelationType
    from app.models.user import User
    from app.services.card_write_service import delete_relation, lock_relation_for_write
    from tests.conftest import create_card_type, create_relation, create_relation_type

    async with AsyncSession(test_engine, expire_on_commit=False) as session, session.begin():
        actor = await create_user(session, role="admin")
        ct = await create_card_type(session, key="DataObject")
        rt = await create_relation_type(
            session,
            key="relDataObjectToDataObject",
            source_type_key="DataObject",
            target_type_key="DataObject",
        )
        source = await create_card(session, card_type="DataObject")
        target = await create_card(session, card_type="DataObject")
        relation = await create_relation(
            session, type_key=rt.key, source_id=source.id, target_id=target.id
        )
        batch = await _open_batch(session, actor)
        with _InBatch(batch):
            if delete_kind == "relation":
                await event_bus.publish("relation.created", {"id": str(relation.id)}, db=session)
            else:
                await event_bus.publish(
                    "card.created", {"id": str(source.id)}, db=session, card_id=source.id
                )

    rollback_pid = None
    ready = asyncio.Event()

    async def rollback():
        nonlocal rollback_pid
        async with AsyncSession(test_engine) as session, session.begin():
            current_batch = await session.get(MutationBatch, batch.id)
            rollback_pid = await session.scalar(select(func.pg_backend_pid()))
            ready.set()
            await execute_rollback(session, current_batch, actor.id)

    async def wait_blocked():
        async with AsyncSession(test_engine) as observer:
            while not await observer.scalar(select(func.pg_blocking_pids(rollback_pid))):
                await asyncio.sleep(0.01)

    task = None
    try:
        async with AsyncSession(test_engine) as session, session.begin():
            current = await session.get(Relation, relation.id)
            locked = await lock_relation_for_write(session, current)
            task = asyncio.create_task(rollback())
            await asyncio.wait_for(ready.wait(), timeout=5)
            await asyncio.wait_for(wait_blocked(), timeout=5)
            await asyncio.wait_for(delete_relation(session, actor.id, locked), timeout=5)
            await asyncio.wait_for(session.flush(), timeout=5)
        if delete_kind == "relation":
            with pytest.raises(HTTPException) as exc:
                await asyncio.wait_for(task, timeout=5)
            assert exc.value.status_code == 409
            assert exc.value.detail["error"] == "rollback_conflict"
        else:
            await asyncio.wait_for(task, timeout=5)
    finally:
        if task is not None:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        async with AsyncSession(test_engine) as cleanup, cleanup.begin():
            batch_ids = select(MutationBatch.id).where(MutationBatch.actor_user_id == actor.id)
            await cleanup.execute(
                delete(Event).where((Event.user_id == actor.id) | Event.batch_id.in_(batch_ids))
            )
            await cleanup.execute(
                delete(BoOperationReceipt).where(BoOperationReceipt.actor_id == actor.id)
            )
            await cleanup.execute(
                delete(MutationBatch).where(MutationBatch.actor_user_id == actor.id)
            )
            await cleanup.execute(delete(Card).where(Card.id.in_([source.id, target.id])))
            await cleanup.execute(delete(RelationType).where(RelationType.id == rt.id))
            await cleanup.execute(delete(CardType).where(CardType.id == ct.id))
            await cleanup.execute(delete(User).where(User.id == actor.id))


async def test_removed_stage_cannot_be_restored_even_with_force(db, actor):
    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = []
    card = await create_card(db, name="Stage rollback")
    batch = await _open_batch(db, actor)
    with _InBatch(batch):
        await event_bus.publish(
            "card.updated",
            {"id": str(card.id), "changes": {"lifecycle_stage": {"old": "removed", "new": None}}},
            db=db,
            card_id=card.id,
        )
    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id, force=True)
    assert exc.value.status_code == 409
    assert exc.value.detail == {
        "error": "rollback_conflict",
        "message": "Lifecycle stage is no longer available",
        "conflicting_batches": [],
    }
    assert card.lifecycle_stage is None


async def test_rollback_refreshes_card_after_lock_before_restoring_legacy_attributes(db, actor):
    from sqlalchemy import update

    from app.models.card import Card

    card = await create_card(db, name="Concurrent rollback", attributes={"other": "old"})
    batch = await _open_batch(db, actor)
    await db.execute(
        update(Card)
        .where(Card.id == card.id)
        .values(attributes={"other": "new"})
        .execution_options(synchronize_session=False)
    )
    await execute_rollback(
        db,
        batch,
        actor.id,
        events=[],
        operations=[
            {
                "op": "restore_card_fields",
                "card_id": str(card.id),
                "fields": {"attr_legacy": "restored"},
            }
        ],
    )
    assert card.attributes == {"other": "new", "legacy": "restored"}


@pytest.mark.parametrize("new_stage", ["three", None])
async def test_stage_rollback_rejects_later_unbatched_edit_unless_forced(db, actor, new_stage):
    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = [
        {"key": key, "label": key, "color": "#123456"} for key in ("one", "two", "three")
    ]
    card = await create_card(db, name="Stage changes")
    card.lifecycle_stage = "one"
    await db.flush()
    batch = await _open_batch(db, actor)
    writer = card_write_service.WriteActor.from_user(actor)
    with _InBatch(batch):
        await card_write_service.update_card(db, writer, card, {"lifecycle_stage": "two"})
    await card_write_service.update_card(db, writer, card, {"lifecycle_stage": new_stage})
    await db.flush()

    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id)
    assert exc.value.status_code == 409
    assert exc.value.detail == {
        "error": "rollback_conflict",
        "message": "Lifecycle stage or approval changed since the batch",
        "conflicting_batches": [],
    }
    assert card.lifecycle_stage == new_stage
    await execute_rollback(db, batch, actor.id, force=True)
    assert card.lifecycle_stage == "one"


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("tie_earlier", [False, True])
async def test_stage_rollback_rejects_ambiguous_simultaneous_batch_events(
    db, actor, force, tie_earlier
):
    from datetime import UTC, datetime

    from sqlalchemy import update

    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = [
        {"key": key, "label": key, "color": "#123456"} for key in ("one", "two", "three", "four")
    ]
    card = await create_card(db, name="Stage changes")
    card.lifecycle_stage = "one"
    await db.flush()
    batch = await _open_batch(db, actor)
    writer = card_write_service.WriteActor.from_user(actor)
    with _InBatch(batch):
        for stage in ("two", "three", "four"):
            await card_write_service.update_card(db, writer, card, {"lifecycle_stage": stage})
    await db.flush()
    events = (await db.scalars(select(Event).where(Event.batch_id == batch.id))).all()
    stages = {
        event.data["changes"]["lifecycle_stage"]["new"]: event.id
        for event in events
        if "lifecycle_stage" in event.data.get("changes", {})
    }
    assert set(stages) == {"two", "three", "four"}
    older = datetime(2025, 1, 1, tzinfo=UTC)
    newer = datetime(2025, 1, 2, tzinfo=UTC)
    for stage, event_id in stages.items():
        timestamp = older if stage == "two" or (stage == "three" and tie_earlier) else newer
        await db.execute(update(Event).where(Event.id == event_id).values(created_at=timestamp))
    await db.flush()

    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id, force=force)
    assert exc.value.status_code == 409
    assert exc.value.detail == {
        "error": "rollback_conflict",
        "message": "Lifecycle stage history has an ambiguous order",
        "conflicting_batches": [],
    }
    assert card.lifecycle_stage == "four"


async def test_stage_rollback_preserves_a_later_approval_decision(db, actor):
    from datetime import UTC, datetime

    from sqlalchemy import update

    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = [
        {"key": key, "label": key, "color": "#123456"} for key in ("one", "two", "three")
    ]
    card = await create_card(db, name="Approval decision")
    card.lifecycle_stage = "one"
    card.approval_status = "APPROVED"
    await db.flush()
    batch = await _open_batch(db, actor)
    writer = card_write_service.WriteActor.from_user(actor)
    with _InBatch(batch):
        await card_write_service.update_card(db, writer, card, {"lifecycle_stage": "two"})
        await card_write_service.update_card(db, writer, card, {"lifecycle_stage": "three"})
    await db.flush()
    events = (await db.scalars(select(Event).where(Event.batch_id == batch.id))).all()
    stage_events = [event for event in events if "lifecycle_stage" in event.data.get("changes", {})]
    assert len(stage_events) == 2
    for event in stage_events:
        day = 1 if event.data["changes"]["lifecycle_stage"]["new"] == "two" else 2
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(created_at=datetime(2025, 1, day, tzinfo=UTC))
        )
    card.approval_status = "APPROVED"
    await db.flush()

    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id)
    assert exc.value.status_code == 409
    assert exc.value.detail["error"] == "rollback_conflict"
    assert card.lifecycle_stage == "three"
    assert card.approval_status == "APPROVED"

    card.approval_status = "BROKEN"
    await db.flush()
    plan = await plan_rollback(db, batch)
    assert all(
        "approval_status" not in op.get("fields", {})
        for op in plan["operations"]
        if op.get("card_id") == str(card.id)
    )
    await execute_rollback(db, batch, actor.id)
    assert card.lifecycle_stage == "one"
    assert card.approval_status == "BROKEN"


@pytest.mark.parametrize("reverse", [False, True])
async def test_stage_conflict_uses_latest_approval_even_with_unrelated_events(monkeypatch, reverse):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from app.services import rollback_service as rs

    card_id = uuid.uuid4()
    card = SimpleNamespace(lifecycle_stage="three", approval_status="APPROVED")
    monkeypatch.setattr(rs, "_get_card", AsyncMock(return_value=card))
    events = [
        Event(
            event_type="card.updated",
            card_id=card_id,
            created_at=datetime(2025, 1, day, tzinfo=UTC),
            data={
                "changes": {"lifecycle_stage": {"new": stage}, "approval_status": {"new": approval}}
            },
        )
        for day, stage, approval in [(1, "two", "APPROVED"), (2, "three", "BROKEN")]
    ]
    if reverse:
        events.reverse()
    events.insert(0, Event(event_type="tag.added", data={}))
    events.insert(1, Event(event_type="card.updated", data={"changes": {}}))
    events.insert(
        2,
        Event(
            event_type="card.updated",
            card_id=card_id,
            created_at=datetime(2024, 1, 1, tzinfo=UTC),
            data={"changes": {"lifecycle_stage": {}}},
        ),
    )

    with pytest.raises(HTTPException) as exc:
        await rs._check_stage_rollback_conflicts(None, events, force=False)
    assert exc.value.detail == {
        "error": "rollback_conflict",
        "message": "Lifecycle stage or approval changed since the batch",
        "conflicting_batches": [],
    }
    card.approval_status = "BROKEN"
    await rs._check_stage_rollback_conflicts(None, events, force=False)


@pytest.mark.parametrize("initial_approval", ["DRAFT", "BROKEN"])
@pytest.mark.parametrize("force", [False, True])
async def test_stage_rollback_refuses_to_change_a_later_approved_card(
    db, actor, initial_approval, force
):
    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = [
        {"key": key, "label": key, "color": "#123456"} for key in ("one", "two")
    ]
    card = await create_card(db, name="Later approval")
    card.lifecycle_stage = "one"
    card.approval_status = initial_approval
    await db.flush()
    batch = await _open_batch(db, actor)
    with _InBatch(batch):
        await card_write_service.update_card(
            db, card_write_service.WriteActor.from_user(actor), card, {"lifecycle_stage": "two"}
        )
    card.approval_status = "APPROVED"
    await db.flush()

    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id, force=force)
    assert exc.value.status_code == 409
    assert exc.value.detail == {
        "error": "rollback_conflict",
        "message": "An approved card cannot be restored to different stage or content",
        "conflicting_batches": [],
    }
    assert card.lifecycle_stage == "two"
    assert card.approval_status == "APPROVED"


async def test_stage_rollback_strips_approval_from_other_inverse_operations(db, actor):
    card = await create_card(db, name="Mixed inverses")
    card.lifecycle_stage = "two"
    card.approval_status = "BROKEN"
    await db.flush()
    batch = await _open_batch(db, actor)
    operations = [
        {
            "op": "restore_card_fields",
            "card_id": str(card.id),
            "fields": {"approval_status": "APPROVED"},
        },
        {"op": "restore_card_fields", "card_id": str(card.id), "fields": {"lifecycle_stage": None}},
    ]
    await execute_rollback(db, batch, actor.id, events=[], operations=operations)
    assert card.lifecycle_stage is None
    assert card.approval_status == "BROKEN"


def test_stage_approval_preservation_is_scoped_to_card_and_operation():
    from app.services.rollback_service import _preserve_stage_approvals

    operations = [
        {"op": "restore_card_fields", "card_id": "one", "fields": {"lifecycle_stage": "x"}},
        {"op": "restore_card_fields", "card_id": "one", "fields": {"approval_status": "A"}},
        {"op": "restore_card_fields", "card_id": "two", "fields": {"approval_status": "B"}},
        {"op": "other", "card_id": "one", "fields": {"approval_status": "C"}},
    ]
    result = _preserve_stage_approvals(operations)
    assert result[1]["fields"] == {}
    assert result[2:] == operations[2:]
    assert operations[1]["fields"] == {"approval_status": "A"}
    unchanged = [operations[0], operations[2], operations[3]]
    assert _preserve_stage_approvals(unchanged) is unchanged


async def test_stage_rollback_allows_approved_card_when_final_stage_is_unchanged(db, actor):
    card = await create_card(db, name="Unchanged stage")
    card.approval_status = "APPROVED"
    await db.flush()
    batch = await _open_batch(db, actor)
    operations = [
        {"op": "restore_card_fields", "card_id": str(card.id), "fields": {"lifecycle_stage": None}},
    ]
    await execute_rollback(db, batch, actor.id, events=[], operations=operations, force=True)
    assert card.lifecycle_stage is None
    assert card.approval_status == "APPROVED"


async def test_stage_rollback_does_not_count_content_changes_on_another_card(db, actor):
    approved = await create_card(db, name="Approved stage")
    approved.approval_status = "APPROVED"
    other = await create_card(db, name="Other content")
    other.description = "current"
    await db.flush()
    batch = await _open_batch(db, actor)
    operations = [
        {
            "op": "restore_card_fields",
            "card_id": str(approved.id),
            "fields": {"lifecycle_stage": None},
        },
        {
            "op": "restore_card_fields",
            "card_id": str(other.id),
            "fields": {"description": "earlier"},
        },
    ]
    await execute_rollback(db, batch, actor.id, events=[], operations=operations)
    assert approved.approval_status == "APPROVED"
    assert other.description == "earlier"


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("field", ["description", "attr_legacy"])
async def test_stage_rollback_rejects_approval_breaking_content_on_approved_card(
    db, actor, force, field
):
    card = await create_card(db, name="Approved content", attributes={"legacy": "current"})
    card.description = "current"
    card.approval_status = "APPROVED"
    await db.flush()
    batch = await _open_batch(db, actor)
    operations = [
        {"op": "restore_card_fields", "card_id": str(card.id), "fields": {field: "earlier"}},
        {"op": "restore_card_fields", "card_id": str(card.id), "fields": {"lifecycle_stage": None}},
    ]
    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id, events=[], operations=operations, force=force)
    assert exc.value.status_code == 409
    assert card.lifecycle_stage is None
    assert card.description == "current"
    assert card.attributes == {"legacy": "current"}
    assert card.approval_status == "APPROVED"


class TestMaintainedLifecycleRollback:
    """A phase an installed, licensed extension maintains keeps its current
    date when someone else's change is rolled back; the rest is restored."""

    @pytest.fixture(autouse=True)
    def _maintainer(self):
        from app.services.extensions.registry import extension_registry
        from tests.lifecycle_lock_helpers import load_maintainer

        load_maintainer()
        yield
        extension_registry.clear()

    async def _edited(self, db, actor):
        from app.services.card_write_service import WriteActor, update_card

        card = await create_card(
            db, name="Dated", lifecycle={"plan": "2019-01-01", "active": "2020-01-01"}
        )
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await update_card(
                db,
                WriteActor.from_user(actor),
                card,
                {"lifecycle": {"plan": "2018-01-01", "active": "2021-01-01"}},
            )
        return card, batch

    async def test_a_maintained_phase_is_kept_and_reported(self, db, actor):
        card, batch = await self._edited(db, actor)
        # The extension claimed Active after the edit.
        card.lifecycle_maintained = {"ext": "acme-sync", "phases": ["active"]}
        await db.flush()
        result = await execute_rollback(db, batch, actor.id)
        (restore,) = _ops(result, "restore_card_fields")
        assert restore["status"] == "ok"
        assert restore["locked_phases"] == ["active"]
        await db.refresh(card)
        assert card.lifecycle == {"plan": "2019-01-01", "active": "2021-01-01"}
        assert card.lifecycle_maintained == {"ext": "acme-sync", "phases": ["active"]}

    async def test_an_ineffective_claim_restores_everything(self, db, actor):
        from app.services.extensions.registry import extension_registry

        card, batch = await self._edited(db, actor)
        card.lifecycle_maintained = {"ext": "acme-sync", "phases": ["active"]}
        await db.flush()
        extension_registry.clear()
        result = await execute_rollback(db, batch, actor.id)
        (restore,) = _ops(result, "restore_card_fields")
        assert "locked_phases" not in restore
        await db.refresh(card)
        assert card.lifecycle == {"plan": "2019-01-01", "active": "2020-01-01"}


class TestMaintainedLifecycleRollbackOwnership:
    """Which rollbacks may touch a maintained lifecycle and its claim.

    Only a maintain / release write of the data bridge bypasses the claim, and
    only while no OTHER extension's claim is in force; every other write —
    the owner's own plain ``update_card`` included — is restored like a
    foreign one, and a live claim of another extension is never replaced.
    """

    A = "acme-sync"
    B = "beta-sync"

    @pytest.fixture(autouse=True)
    def _registry(self):
        from app.services.extensions.registry import extension_registry

        yield
        extension_registry.clear()

    def _load(self, *, a_enabled: bool = True) -> None:
        from datetime import datetime, timedelta

        from app.services.extensions.license import Entitlement, LicenseDocument
        from app.services.extensions.registry import ExtensionInfo, extension_registry
        from tests.lifecycle_lock_helpers import MAINTAIN_GRANTS

        def info(key: str, name: str, enabled: bool) -> ExtensionInfo:
            return ExtensionInfo(
                key=key,
                name=name,
                version="1.0.0",
                status="installed",
                enabled=enabled,
                manifest={"grants": MAINTAIN_GRANTS},
            )

        extension_registry.clear()
        extension_registry.load_installed(
            [info(self.A, "Acme Sync", a_enabled), info(self.B, "Beta Sync", True)]
        )
        extension_registry.set_license(
            LicenseDocument(
                licensee="ACME",
                customer_id="cus_1",
                issued_at=datetime.now(UTC) - timedelta(days=1),
                grace_days=30,
                entitlements=[
                    Entitlement(extension_key=self.A, expires_at=None),
                    Entitlement(extension_key=self.B, expires_at=None),
                ],
            )
        )

    @staticmethod
    def _ext(key: str):
        from app.services.card_write_service import WriteActor

        return WriteActor(user_id=None, display_name=key, ext_key=key)

    async def _maintain(self, db, actor, card, key: str, lifecycle: dict, phases: list[str]):
        """A maintain write as the bridge makes it, in a batch of its own."""
        from app.services.card_write_service import update_card

        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await update_card(
                db,
                self._ext(key),
                card,
                {"lifecycle": lifecycle, "lifecycle_maintained": {"ext": key, "phases": phases}},
                lifecycle_maintainer=key,
            )
        await db.flush()
        return batch

    async def test_rolling_back_a_maintain_write_restores_dates_and_claim(self, db, actor):
        self._load()
        card = await create_card(db, name="Owned", lifecycle={"plan": "2019-01-01"})
        batch = await self._maintain(
            db, actor, card, self.A, {"plan": "2019-01-01", "active": "2020-01-01"}, ["active"]
        )
        result = await execute_rollback(db, batch, actor.id)
        (restore,) = _ops(result, "restore_card_fields")
        assert restore["status"] == "ok"
        assert restore["maintainer"] == self.A
        assert "locked_phases" not in restore and "lifecycle_claim_kept" not in restore
        await db.refresh(card)
        assert card.lifecycle == {"plan": "2019-01-01"}
        assert card.lifecycle_maintained is None

    async def test_rolling_back_a_date_move_of_an_existing_claim_restores_the_date(self, db, actor):
        # The claim was already in place: the event carries only `lifecycle`,
        # and the stamped maintainer is what lets the rollback through.
        self._load()
        card = await create_card(
            db,
            name="Moved",
            lifecycle={"active": "2020-01-01"},
            lifecycle_maintained={"ext": self.A, "phases": ["active"]},
        )
        batch = await self._maintain(db, actor, card, self.A, {"active": "2021-01-01"}, ["active"])
        (event,) = await _events(db, batch, "card.updated")
        assert "lifecycle_maintained" not in event.data["changes"]
        assert event.data["lifecycle_maintainer"] == self.A
        result = await execute_rollback(db, batch, actor.id)
        (restore,) = _ops(result, "restore_card_fields")
        assert "locked_phases" not in restore
        await db.refresh(card)
        assert card.lifecycle == {"active": "2020-01-01"}
        assert card.lifecycle_maintained == {"ext": self.A, "phases": ["active"]}

    async def test_rolling_back_the_owners_plain_update_keeps_the_maintained_phases(
        self, db, actor
    ):
        from app.services.card_write_service import update_card

        self._load()
        card = await create_card(
            db,
            name="Plain",
            lifecycle={"plan": "2019-01-01", "active": "2020-01-01"},
            lifecycle_maintained={"ext": self.A, "phases": ["active"]},
        )
        # The owner's plain update_card (an on_behalf_of edit, say): it may
        # move a manual phase; its event snapshots the whole lifecycle dict.
        plain = await _open_batch(db, actor)
        with _InBatch(plain):
            await update_card(
                db,
                self._ext(self.A),
                card,
                {"lifecycle": {"plan": "2018-01-01", "active": "2020-01-01"}},
            )
        await db.flush()
        # Later the extension re-derives Active.
        await self._maintain(
            db, actor, card, self.A, {"plan": "2018-01-01", "active": "2021-01-01"}, ["active"]
        )
        result = await execute_rollback(db, plain, actor.id)
        (restore,) = _ops(result, "restore_card_fields")
        assert "maintainer" not in restore
        assert restore["locked_phases"] == ["active"]
        await db.refresh(card)
        assert card.lifecycle == {"plan": "2019-01-01", "active": "2021-01-01"}
        assert card.lifecycle_maintained == {"ext": self.A, "phases": ["active"]}

    async def test_rolling_back_an_old_claim_never_touches_another_extensions_live_claim(
        self, db, actor
    ):
        self._load()
        card = await create_card(db, name="Taken over", lifecycle={"plan": "2019-01-01"})
        # A claims Active (marker None -> A).
        a_batch = await self._maintain(
            db, actor, card, self.A, {"plan": "2019-01-01", "active": "2020-01-01"}, ["active"]
        )
        # A is disabled; B takes the claim over and moves the date.
        self._load(a_enabled=False)
        await self._maintain(
            db, actor, card, self.B, {"plan": "2019-01-01", "active": "2022-01-01"}, ["active"]
        )
        result = await execute_rollback(db, a_batch, actor.id, force=True)
        (restore,) = _ops(result, "restore_card_fields")
        assert restore["status"] == "ok"
        assert restore["lifecycle_claim_kept"] == "Beta Sync"
        assert restore["locked_phases"] == ["active"]
        await db.refresh(card)
        assert card.lifecycle_maintained == {"ext": self.B, "phases": ["active"]}
        assert card.lifecycle == {"plan": "2019-01-01", "active": "2022-01-01"}

    async def test_a_kept_foreign_claim_still_restores_the_fields_after_it(self, db, actor):
        from app.services.rollback_service import _apply_restore_card_fields

        self._load()
        card = await create_card(
            db,
            name="Renamed",
            lifecycle={"active": "2022-01-01"},
            lifecycle_maintained={"ext": self.B, "phases": ["active"]},
        )
        # The claim comes first in the snapshot; the name after it still goes back.
        op = {
            "op": "restore_card_fields",
            "card_id": str(card.id),
            "maintainer": self.A,
            "fields": {"lifecycle_maintained": None, "name": "Original"},
        }
        result = await _apply_restore_card_fields(db, op)
        assert result["status"] == "ok"
        assert result["lifecycle_claim_kept"] == "Beta Sync"
        assert "locked_phases" not in result
        assert card.name == "Original"
        assert card.lifecycle_maintained == {"ext": self.B, "phases": ["active"]}

    async def test_an_own_claim_is_restored_to_its_earlier_value_before_the_dates(self, db, actor):
        from app.services.rollback_service import _apply_restore_card_fields

        self._load()
        card = await create_card(
            db,
            name="Widened",
            lifecycle={"active": "2021-01-01", "endOfLife": "2030-01-01"},
            lifecycle_maintained={"ext": self.A, "phases": ["active", "endOfLife"]},
        )
        # The owner's maintain write widened the claim and moved the dates;
        # undoing it puts back the narrower claim (not None) and then the dates.
        op = {
            "op": "restore_card_fields",
            "card_id": str(card.id),
            "maintainer": self.A,
            "fields": {
                "lifecycle_maintained": {"ext": self.A, "phases": ["active"]},
                "lifecycle": {"active": "2020-01-01"},
            },
        }
        result = await _apply_restore_card_fields(db, op)
        assert result == {**op, "status": "ok"}
        assert card.lifecycle_maintained == {"ext": self.A, "phases": ["active"]}
        assert card.lifecycle == {"active": "2020-01-01"}

    def test_the_plan_names_the_maintainer_of_a_maintain_write_only(self):
        from app.services.rollback_service import _plan_card_updated

        event = Event(event_type="card.updated", card_id=uuid.uuid4(), data={})
        lc = {"lifecycle": {"old": {}, "new": {}}}
        stamped = {"id": "c", "ext": self.A, "lifecycle_maintainer": self.A, "changes": lc}
        assert _plan_card_updated(event, stamped)["maintainer"] == self.A
        # A plain bridge write carries `ext` but is no maintain write.
        assert "maintainer" not in _plan_card_updated(
            event, {"id": "c", "ext": self.A, "changes": lc}
        )
        # The claim column in the changes means a maintain / release write.
        claim = {**lc, "lifecycle_maintained": {"old": None, "new": {"ext": self.A}}}
        planned = _plan_card_updated(event, {"id": "c", "ext": self.A, "changes": claim})
        assert planned["maintainer"] == self.A
        assert "maintainer" not in _plan_card_updated(event, {"id": "c", "changes": claim})


class TestRelationDeleteRollback:
    """``relation.deleted`` with a snapshot (2.231.0) is reversed by
    recreating the row; one without a snapshot stays unsupported."""

    @pytest.fixture
    async def ends(self, db):
        from tests.conftest import create_relation_type

        await create_card_type(db, key="Application", label="Application")
        await create_card_type(db, key="ITComponent", label="IT Component")
        await create_relation_type(db, key="app_to_itc")
        app = await create_card(db, card_type="Application", name="App")
        itc = await create_card(db, card_type="ITComponent", name="ITC")
        return app, itc

    def _op(self, app, itc, **over) -> dict:
        return {
            "op": "recreate_relation",
            "relation_id": str(uuid.uuid4()),
            "type": "app_to_itc",
            "source_id": str(app.id),
            "target_id": str(itc.id),
            "relation_snapshot": {
                "attributes": {"a": 1},
                "description": "d",
                "lifecycle": {"active": "2024-01-01"},
            },
            **over,
        }

    async def _rows(self, db):
        from app.models.relation import Relation

        return list((await db.execute(select(Relation))).scalars().all())

    async def test_the_route_delete_is_reversed(self, db, actor, ends):
        from app.services import card_write_service
        from tests.conftest import create_relation

        app, itc = ends
        rel = await create_relation(
            db, source_id=app.id, target_id=itc.id, attributes={"note": "x"}
        )
        rel.description = "kept"
        rel_id = rel.id
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await card_write_service.delete_relation(
                db, card_write_service.WriteActor.from_user(actor), rel
            )
        assert await self._rows(db) == []
        plan = await plan_rollback(db, batch)
        assert plan["unsupported_events"] == []
        (op,) = plan["operations"]
        assert {k: op[k] for k in ("op", "relation_id", "type", "source_id", "target_id")} == {
            "op": "recreate_relation",
            "relation_id": str(rel_id),
            "type": "app_to_itc",
            "source_id": str(app.id),
            "target_id": str(itc.id),
        }
        assert op["detail"] == "Application to IT Component"
        result = await execute_rollback(db, batch, actor.id)
        assert [r["status"] for r in _ops(result, "recreate_relation")] == ["ok"]
        (back,) = await self._rows(db)
        assert (back.id, back.attributes, back.description, back.lifecycle) == (
            rel_id,
            {"note": "x"},
            "kept",
            {},
        )
        (published,) = [
            e
            for e in await _events(
                db, await _rollback_batch(db, batch), "rollback.recreate_relation"
            )
        ]
        assert published.data["outcome"] == "ok"

    async def test_a_scrubbed_read_does_not_change_what_rollback_recreates(self, db, actor, ends):
        """History hides a relation's cost values from a reader without cost
        access — all of them once its relation type is gone — but the stored
        event keeps them, so the rollback puts them back."""
        from app.models.relation_type import RelationType
        from app.services import card_write_service
        from app.services.event_cost_scrub import scrub_event_costs
        from app.services.permission_service import PermissionService
        from tests.conftest import create_relation, create_relation_type, create_role

        app, itc = ends
        await create_relation_type(
            db,
            key="costed",
            attributes_schema=[{"key": "costShare", "type": "cost"}],
        )
        await create_role(db, key="reader", label="Reader", permissions={"inventory.view": True})
        reader = await create_user(db, email="reader@test.com", role="reader")
        PermissionService.invalidate_role_cache()
        rel = await create_relation(
            db,
            type_key="costed",
            source_id=app.id,
            target_id=itc.id,
            attributes={"costShare": 9, "note": "n"},
        )
        rel_id = rel.id
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await card_write_service.delete_relation(
                db, card_write_service.WriteActor.from_user(actor), rel
            )
        events = await _events(db, batch, "relation.deleted")
        read = await scrub_event_costs(db, reader, [(e.card_id, e.data) for e in events])
        assert [r["relation_snapshot"]["attributes"] for r in read] == [{"note": "n"}] * 2

        rt = (
            await db.execute(select(RelationType).where(RelationType.key == "costed"))
        ).scalar_one()
        await db.delete(rt)
        await db.flush()
        read = await scrub_event_costs(db, reader, [(e.card_id, e.data) for e in events])
        assert [r["relation_snapshot"]["attributes"] for r in read] == [{}, {}]

        await create_relation_type(
            db, key="costed", attributes_schema=[{"key": "costShare", "type": "cost"}]
        )
        result = await execute_rollback(db, batch, actor.id)
        assert [r["status"] for r in _ops(result, "recreate_relation")] == ["ok"]
        (back,) = await self._rows(db)
        assert (back.id, back.attributes) == (rel_id, {"costShare": 9, "note": "n"})

    async def test_a_delete_without_snapshot_is_not_reversed(self, db, actor, ends):
        app, itc = ends
        batch = await _open_batch(db, actor)
        with _InBatch(batch):
            await event_bus.publish(
                "relation.deleted",
                {"id": str(uuid.uuid4()), "type": "app_to_itc"},
                db=db,
                card_id=app.id,
            )
        plan = await plan_rollback(db, batch)
        assert plan["operations"] == []
        (unsupported,) = plan["unsupported_events"]
        assert unsupported["event_type"] == "relation.deleted"
        assert unsupported["reason"] == (
            "relation.deleted carries no snapshot of the relation (a delete recorded "
            "before 2.231.0, in bulk or by a survey apply)."
        )

    async def test_recreates_in_the_relation_types_direction(self, db, ends):
        from app.services.rollback_service import _apply_recreate_relation

        app, itc = ends
        op = self._op(app, itc, source_id=str(itc.id), target_id=str(app.id))
        out = await _apply_recreate_relation(db, op)
        assert out["status"] == "ok"
        (row,) = await self._rows(db)
        assert (row.source_id, row.target_id) == (app.id, itc.id)
        assert (row.attributes, row.description, row.lifecycle) == (
            {"a": 1},
            "d",
            {"active": "2024-01-01"},
        )

    async def test_an_existing_row_on_the_same_triple_is_left(self, db, ends):
        from app.services.rollback_service import _apply_recreate_relation
        from tests.conftest import create_relation

        app, itc = ends
        await create_relation(db, source_id=app.id, target_id=itc.id)
        out = await _apply_recreate_relation(db, self._op(app, itc))
        assert (out["status"], out["reason"]) == ("skipped", "already_exists")
        assert len(await self._rows(db)) == 1

    async def test_the_same_id_already_back_is_left(self, db, ends):
        from app.services.rollback_service import _apply_recreate_relation
        from tests.conftest import create_relation

        app, itc = ends
        rel = await create_relation(db, source_id=app.id, target_id=itc.id)
        other = await create_card(db, card_type="ITComponent", name="Other")
        op = self._op(app, other, relation_id=str(rel.id))
        out = await _apply_recreate_relation(db, op)
        assert (out["status"], out["reason"]) == ("skipped", "already_exists")
        assert len(await self._rows(db)) == 1

    @pytest.mark.parametrize(
        "over",
        [
            {"relation_id": None},
            {"source_id": "nope"},
            {"target_id": None},
            {"type": ""},
            {"relation_snapshot": None},
        ],
    )
    async def test_an_incomplete_op_is_skipped(self, db, ends, over):
        from app.services.rollback_service import _apply_recreate_relation

        app, itc = ends
        out = await _apply_recreate_relation(db, self._op(app, itc, **over))
        assert (out["status"], out["reason"]) == ("skipped", "missing_target")
        assert await self._rows(db) == []

    async def test_a_gone_relation_type_is_skipped(self, db, ends):
        from app.services.rollback_service import _apply_recreate_relation

        app, itc = ends
        out = await _apply_recreate_relation(db, self._op(app, itc, type="gone"))
        assert (out["status"], out["reason"]) == ("skipped", "relation_type_not_found")
        assert await self._rows(db) == []

    @pytest.mark.parametrize("gone", ["source_id", "target_id"])
    async def test_a_gone_card_is_skipped(self, db, ends, gone):
        from app.services.rollback_service import _apply_recreate_relation

        app, itc = ends
        out = await _apply_recreate_relation(db, self._op(app, itc, **{gone: str(uuid.uuid4())}))
        assert (out["status"], out["reason"]) == ("skipped", "card_not_found")
        assert await self._rows(db) == []

    async def test_both_end_events_plan_one_recreate(self, db, ends):
        from app.services.rollback_service import plan_ops

        app, itc = ends
        snapshot = {"attributes": {}, "description": None, "lifecycle": {}}
        data = {"id": "r-1", "type": "app_to_itc", "relation_snapshot": snapshot}
        events = [
            Event(id=uuid.uuid4(), event_type="relation.deleted", card_id=c.id, data=data)
            for c in (app, itc)
        ]
        ops = plan_ops(events)
        assert [o["op"] for o in ops] == ["recreate_relation"]
        assert ops[0]["relation_snapshot"] == snapshot
        assert ops[0]["detail"] == "app_to_itc"

    async def test_a_plan_without_label_or_type_has_an_empty_detail(self, db, ends):
        from app.services.rollback_service import plan_ops

        app, _ = ends
        data = {"id": "r-2", "relation_snapshot": {}}
        (op,) = plan_ops(
            [Event(id=uuid.uuid4(), event_type="relation.deleted", card_id=app.id, data=data)]
        )
        assert op["op"] == "recreate_relation"
        assert op["detail"] == ""
        assert op["type"] is None


async def _rollback_batch(db, reversed_batch: MutationBatch) -> MutationBatch:
    rows = await db.execute(
        select(MutationBatch).where(MutationBatch.tool_name == "rollback_batch")
    )
    (row,) = [
        b
        for b in rows.scalars().all()
        if b.summary.get("reverses_batch_id") == str(reversed_batch.id)
    ]
    return row


async def test_ownership_relation_rollback_reports_unsupported_and_keeps_independent_changes(
    db, actor
):
    from app.models.relation import Relation
    from app.services import card_write_service
    from app.services.bo_relationship_constants import APPLICATION_RELATION, MASTER, OWNERSHIP_KEY
    from tests.conftest import create_relation, create_relation_type

    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="DataObject", label="Data Object")
    await create_relation_type(
        db, key=APPLICATION_RELATION, source_type_key="Application", target_type_key="DataObject"
    )
    app = await create_card(db, card_type="Application", name="App")
    obj = await create_card(db, card_type="DataObject", name="Object")
    independent = await create_card(db, card_type="Application", name="Independent")
    rel = await create_relation(
        db,
        type_key=APPLICATION_RELATION,
        source_id=app.id,
        target_id=obj.id,
        attributes={OWNERSHIP_KEY: MASTER},
    )
    relation_id = rel.id
    batch = await _open_batch(db, actor)
    with _InBatch(batch):
        await card_write_service.delete_relation(db, actor.id, rel)
        await event_bus.publish(
            "card.restored", {"id": str(independent.id)}, db=db, card_id=independent.id
        )
    plan = await plan_rollback(db, batch)
    assert plan["unsupported_events"]
    assert all(op["op"] != "recreate_relation" for op in plan["operations"])
    result = await execute_rollback(db, batch, actor.id)
    assert any(op["op"] == "unsupported" for op in result["results"])
    assert any(op["op"] == "archive_card" and op["status"] == "ok" for op in result["results"])
    assert await db.get(Relation, relation_id) is None
    await db.refresh(independent)
    assert independent.status == "ARCHIVED"


async def test_a_later_stage_op_is_validated_even_after_a_plain_one(db, actor):
    from tests.conftest import create_card_type

    card_type = await create_card_type(db, key="Application")
    card_type.lifecycle_stages = []
    card = await create_card(db, name="Second op")
    batch = await _open_batch(db, actor)
    operations = [
        {"op": "restore_card_fields", "card_id": str(card.id), "fields": {"name": "Old"}},
        {
            "op": "restore_card_fields",
            "card_id": str(card.id),
            "fields": {"lifecycle_stage": "removed"},
        },
    ]
    with pytest.raises(HTTPException) as exc:
        await execute_rollback(db, batch, actor.id, events=[], operations=operations, force=True)
    assert exc.value.detail["message"] == "Lifecycle stage is no longer available"
