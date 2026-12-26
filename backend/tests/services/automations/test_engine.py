"""The engine: events, holds, scans and the run of one rule, on the real database."""

from __future__ import annotations

import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.models.architecture_decision import ArchitectureDecision
from app.models.automation_hold import AutomationHold
from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.models.mutation_batch import MutationBatch
from app.models.risk import Risk
from app.models.stakeholder import Stakeholder
from app.models.todo import Todo
from app.services import rollback_service
from app.services.automations import (
    actions,
    batching,
    engine,
    gateway,
    subjects,
    webhook,
    webhook_secrets,
)
from app.services.automations import repository as repo
from app.services.automations import settings as automation_settings
from app.services.automations.settings import AutomationSettings
from app.services.card_read_scope import CardReadScope
from tests.conftest import create_card, create_card_type, create_relation
from tests.services.automations.conftest import COST_FIELD

NAME_IS_BAD = {"mode": "all", "members": [{"field": "name", "op": "contains", "value": "bad"}]}
SET_NOTES = {"kind": "set_field", "field": "notes", "value": "seen"}


async def _rule(
    db,
    *,
    actions_=None,
    conditions=None,
    trigger="card.created",
    once=True,
    subject_type="Application",
    name="Rule",
    enabled=True,
    extra_trigger=None,
):
    definition = {
        "trigger": {"kind": trigger, **(extra_trigger or {})},
        "conditions": conditions or {"mode": "all", "members": []},
        "actions": actions_ if actions_ is not None else [SET_NOTES],
        "options": {"once_per_subject": once, "reconcile": True},
    }
    return await repo.insert_rule(
        db,
        data={
            "name": name,
            "description": "",
            "subject_type": subject_type,
            "enabled": enabled,
            "definition": definition,
        },
        user_id=None,
    )


def _message(event, card, *, user_id=None, **data):
    return {
        "event": event,
        "card_id": str(card.id),
        "user_id": user_id,
        "data": {"id": str(card.id), **data},
    }


async def _subject(card, **kw):
    data = await gateway.get_card(str(card.id))
    return await subjects.build_subject(data, need={"tags", "stakeholders", "relations"}, **kw)


async def _runs(db):
    return list((await db.execute(select(AutomationRun))).scalars().all())


async def _count(db, model):
    return (await db.execute(select(func.count()).select_from(model))).scalar()


async def test_event_run_fires_matching_rule(db, world):
    rule = await _rule(db)
    card = await create_card(db, name="Billing")
    await engine.handle_event(_message("card.created", card))
    await db.refresh(card)
    runs = await _runs(db)
    assert card.attributes["notes"] == "seen"
    assert [(r.state, r.trigger_kind, r.subject_type) for r in runs] == [
        ("done", "card.created", "Application")
    ]
    assert str(runs[0].subject_id) == str(card.id)
    assert (await repo.get_hold(db, rule["id"], card.id)) is not None
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "done"


async def test_an_event_a_rule_itself_caused_is_ignored(db, world):
    await _rule(db)
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card, origin="automation"))
    assert await _runs(db) == []


async def test_a_rule_for_another_trigger_or_type_does_not_run(db, world):
    await _rule(db, trigger="card.updated")
    await _rule(db, subject_type="ITComponent", name="Other")
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    assert await _runs(db) == []


async def test_a_disabled_rule_does_not_run(db, world):
    await _rule(db, enabled=False)
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    assert await _runs(db) == []


async def test_non_matching_releases_hold(db, world):
    rule = await _rule(db, conditions=NAME_IS_BAD, trigger="card.updated")
    card = await create_card(db, name="fine")
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    await engine.handle_event(_message("card.updated", card, changes={}))
    assert await repo.get_hold(db, rule["id"], card.id) is None
    assert await _runs(db) == []


async def test_a_rule_that_is_not_triggered_still_releases_a_card_that_stopped_matching(db, world):
    rule = await _rule(db, conditions=NAME_IS_BAD, trigger="card.created")
    card = await create_card(db, name="fine")
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    await engine.handle_event(_message("card.updated", card, changes={}))
    assert await repo.get_hold(db, rule["id"], card.id) is None


async def test_once_per_card_skips_held_card(db, world):
    rule = await _rule(db)
    card = await create_card(db)
    first = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    second = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert (first.fired, second.fired, second.skipped_reason) == (True, False, "already_fired")
    assert len(await _runs(db)) == 1


async def test_a_rule_that_is_not_once_per_card_fires_every_time(db, world):
    rule = await _rule(db, once=False)
    card = await create_card(db)
    for _ in range(2):
        await engine.run_rule(
            rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
        )
    assert len(await _runs(db)) == 2
    assert await _count(db, AutomationHold) == 0


async def test_force_ignores_hold(db, world):
    rule = await _rule(db)
    card = await create_card(db)
    await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    again = await engine.run_rule(
        rule,
        await _subject(card),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        force=True,
    )
    assert again.fired
    assert len(await _runs(db)) == 2


async def test_first_failure_stops_and_marks_failed(db, world):
    rule = await _rule(
        db,
        actions_=[
            {"kind": "set_field", "field": "users", "value": "many"},
            {"kind": "set_name", "template": "Renamed"},
        ],
    )
    card = await create_card(db, name="Billing")
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    await db.refresh(card)
    run = (await _runs(db))[0]
    assert (out.state, out.error) == ("failed", "value_not_a_number")
    assert (run.state, run.error) == ("failed", "value_not_a_number")
    assert card.name == "Billing"
    assert [a["status"] for a in out.actions] == ["failed"]
    assert out.actions[0]["code"] == "value_not_a_number"
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_failed_run_still_holds_card(db, world):
    rule = await _rule(db, actions_=[{"kind": "set_field", "field": "users", "value": "many"}])
    card = await create_card(db)
    await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert await repo.get_hold(db, rule["id"], card.id) is not None


async def test_the_fire_key_is_stored_nowhere(db, world):
    rule = await _rule(db, actions_=[SET_NOTES, {"kind": "stop"}])
    card = await create_card(db)
    await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    run = (await _runs(db))[0]
    hold = await repo.get_hold(db, rule["id"], card.id)
    key = f"{rule['id']}:{card.id}:{hold['episode']}"
    assert key not in str(run.summary) and key not in str(hold)
    assert "fire_key" not in run.summary


async def test_run_rule_stops_at_a_stop_action(db, world):
    rule = await _rule(
        db, actions_=[SET_NOTES, {"kind": "stop"}, {"kind": "set_name", "template": "x"}]
    )
    card = await create_card(db, name="Billing")
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    await db.refresh(card)
    assert out.state == "done" and card.name == "Billing"
    assert [a["kind"] for a in out.actions] == ["set_field", "stop"]


async def test_an_action_kind_that_is_not_released_fails_the_run(db, world):
    rule = await _rule(db, actions_=[{"kind": "inherit_lifecycle"}])
    card = await create_card(db)
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert (out.state, out.error) == ("failed", "action_not_available")


async def test_an_unexpected_exception_fails_the_run_and_is_logged(db, world, monkeypatch, caplog):
    async def boom(action, run):
        raise ValueError("card 1234 exploded")

    monkeypatch.setitem(actions.EXECUTORS, "set_field", boom)
    rule = await _rule(db)
    card = await create_card(db)
    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        out = await engine.run_rule(
            rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
        )
    assert (out.state, out.error) == ("failed", "unexpected_error")
    assert "exploded" in caplog.text
    assert "exploded" not in str((await _runs(db))[0].summary)


async def test_organization_card_run_fails_with_reason(db, world):
    rule = await _rule(
        db,
        subject_type="Organization",
        actions_=[{"kind": "set_name", "template": "Renamed"}],
    )
    org = await create_card(db, card_type="Organization", name="Org")
    out = await engine.run_rule(
        rule, await _subject(org), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    await db.refresh(org)
    assert (out.state, out.error) == ("failed", "http_403")
    assert org.name == "Org"


async def test_ppm_mapped_date_refusal_fails_the_run_with_reason(db, world):
    await create_card_type(
        db,
        key="Initiative",
        label="Initiative",
        fields_schema=[
            {
                "section": "Dates",
                "fields": [
                    {"key": "actualStart", "type": "date", "label": "Actual start"},
                    {"key": "actualEnd", "type": "date", "label": "Actual end"},
                ],
            }
        ],
    )
    subjects.invalidate_snapshot()
    initiative = await create_card(
        db, card_type="Initiative", name="Plan", attributes={"actualStart": "2026-06-01"}
    )
    rule = await _rule(
        db,
        subject_type="Initiative",
        actions_=[{"kind": "set_field", "field": "actualEnd", "value": "2026-01-01"}],
    )
    out = await engine.run_rule(
        rule,
        await _subject(initiative),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
    )
    assert (out.state, out.error) == ("failed", "http_422")


async def test_summary_never_holds_cost_values(db, world):
    rule = await _rule(
        db,
        actions_=[
            {"kind": "set_field", "field": COST_FIELD, "value": 424242},
            {"kind": "create_risk", **_RISK_PARAMS, "title_template": "Costly"},
        ],
    )
    card = await create_card(db, attributes={COST_FIELD: 31337})
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    stored = str((await _runs(db))[0].summary)
    for blob in (stored, str(out.as_dict())):
        assert "424242" not in blob and "31337" not in blob
    assert COST_FIELD in stored


_RISK_PARAMS = {"category": "operational", "probability": "high", "impact": "medium"}


async def test_run_rule_stores_the_card_type_with_the_subject(db, world):
    rule = await _rule(db)
    card = await create_card(db, name="Billing")
    await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    run = (await _runs(db))[0]
    assert (run.subject_type, run.subject_name) == ("Application", "Billing")


async def test_test_run_persists_nothing(db, world):
    rule = await _rule(
        db, actions_=[SET_NOTES, {"kind": "create_risk", **_RISK_PARAMS, "title_template": "T"}]
    )
    card = await create_card(db)
    batches = await _count(db, MutationBatch)
    out = await engine.run_rule(
        rule,
        await _subject(card),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        dry_run=True,
    )
    await db.refresh(card)
    assert out.fired and out.state == "done"
    assert [a["status"] for a in out.actions] == ["would", "would"]
    assert out.run_id is None
    assert card.attributes == {}
    assert await _runs(db) == []
    assert await _count(db, AutomationHold) == 0
    assert await _count(db, MutationBatch) == batches
    assert await _count(db, Risk) == 0
    assert (await repo.get_rule(db, rule["id"]))["last_run_at"] is None


async def test_a_test_run_of_a_failing_action_reports_the_failure(db, world):
    rule = await _rule(db, actions_=[{"kind": "set_field", "field": "users", "value": "many"}])
    card = await create_card(db)
    out = await engine.run_rule(
        rule,
        await _subject(card),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        dry_run=True,
    )
    assert (out.state, out.error) == ("failed", "value_not_a_number")
    assert await _runs(db) == []


async def test_retry_finds_existing_todo_risk_decision(db, world):
    rule = await _rule(
        db,
        actions_=[
            {
                "kind": "create_todo",
                "description_template": "Look",
                "assignee": {"kind": "user", "user_id": str(world.user.id)},
            },
            {"kind": "create_risk", **_RISK_PARAMS, "title_template": "Risk"},
            {"kind": "create_decision", "title_template": "Decide"},
        ],
    )
    card = await create_card(db)
    for _ in range(2):
        out = await engine.run_rule(
            rule,
            await _subject(card),
            trigger_kind="card.created",
            execution_id=str(uuid.uuid4()),
            force=True,
        )
        assert out.state == "done"
    assert [await _count(db, m) for m in (Todo, Risk, ArchitectureDecision)] == [1, 1, 1]


async def test_rollback_of_batch_undoes_card_todo_risk_decision(db, world):
    rule = await _rule(
        db,
        actions_=[
            {"kind": "set_name", "template": "Renamed"},
            {
                "kind": "create_todo",
                "description_template": "Look",
                "assignee": {"kind": "user", "user_id": str(world.user.id)},
            },
            {"kind": "create_risk", **_RISK_PARAMS, "title_template": "Risk"},
            {"kind": "create_decision", "title_template": "Decide"},
        ],
    )
    card = await create_card(db, name="Billing")
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert out.state == "done" and out.batch_id
    batch = await db.get(MutationBatch, uuid.UUID(out.batch_id))
    await rollback_service.execute_rollback(db, batch, world.user.id)
    await db.refresh(card)
    assert card.name == "Billing"
    assert [await _count(db, m) for m in (Todo, Risk, ArchitectureDecision)] == [0, 0, 0]


async def test_a_run_that_wrote_nothing_links_no_batch(db, world):
    rule = await _rule(db)
    card = await create_card(db, attributes={"notes": "seen"})
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert out.state == "done" and out.batch_id is None
    assert await _count(db, MutationBatch) == 0


async def test_relation_event_evaluates_both_ends(db, world):
    await _rule(db, trigger="relation.created", extra_trigger={"relation_type": "app_to_app"})
    one = await create_card(db, name="One")
    two = await create_card(db, name="Two")
    message = {
        "event": "relation.created",
        "card_id": str(one.id),
        "user_id": None,
        "data": {"type": "app_to_app", "source_id": str(one.id), "target_id": str(two.id)},
    }
    await engine.handle_event(message)
    runs = await _runs(db)
    assert {str(r.subject_id) for r in runs} == {str(one.id), str(two.id)}
    assert len({r.execution_id for r in runs}) == 1
    await db.refresh(one)
    await db.refresh(two)
    assert one.attributes["notes"] == two.attributes["notes"] == "seen"


async def test_a_relation_event_of_another_type_does_not_run_the_rule(db, world):
    await _rule(db, trigger="relation.created", extra_trigger={"relation_type": "app_to_app"})
    one = await create_card(db)
    two = await create_card(db)
    message = {
        "event": "relation.created",
        "card_id": str(one.id),
        "data": {"type": "app_to_itc", "source_id": str(one.id), "target_id": str(two.id)},
    }
    await engine.handle_event(message)
    assert await _runs(db) == []


async def test_a_completed_todo_runs_the_rule_on_its_card(db, world):
    await _rule(db, trigger="todo.completed")
    card = await create_card(db)
    await engine.handle_event(
        {"event": "todo.completed", "data": {"card_id": str(card.id), "description": "x"}}
    )
    assert len(await _runs(db)) == 1


async def test_the_actor_of_the_event_reaches_the_templates(db, world):
    rule = await _rule(db, actions_=[{"kind": "set_description", "template": "by {{actor.name}}"}])
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card, user_id=str(world.user.id)))
    await db.refresh(card)
    assert rule and card.description == "by Ada"


async def test_a_rule_does_not_run_on_an_archived_subject(db, world):
    await _rule(db, trigger="card.updated")
    card = await create_card(db, status="ARCHIVED")
    await engine.handle_event(_message("card.updated", card, changes={}))
    assert await _runs(db) == []


async def test_an_archive_trigger_runs_on_the_card_that_was_archived(db, world):
    await _rule(db, trigger="card.archived", actions_=[SET_NOTES])
    card = await create_card(db, status="ARCHIVED")
    await engine.handle_event(_message("card.archived", card))
    assert len(await _runs(db)) == 1


async def test_a_rule_does_not_run_on_a_card_of_a_hidden_type(db, world):
    await create_card_type(db, key="Secret", label="Secret", is_hidden=True)
    await _rule(db, subject_type="Secret")
    card = await create_card(db, card_type="Secret")
    await engine.handle_event(_message("card.created", card))
    assert await _runs(db) == []


async def test_a_change_condition_reads_the_event_changes(db, world):
    conditions = {
        "mode": "all",
        "members": [{"field": "change.attributes.users", "op": "changed"}],
    }
    await _rule(db, trigger="card.updated", conditions=conditions)
    card = await create_card(db)
    changes = {"attributes": {"old": {"users": 1}, "new": {"users": 2}}}
    await engine.handle_event(_message("card.updated", card, changes=changes))
    assert len(await _runs(db)) == 1


# --- scans -------------------------------------------------------------------


async def _cards(db, n, **kw):
    return [await create_card(db, name=f"Card {i:02d}", **kw) for i in range(n)]


async def test_scan_is_one_batch(db, world):
    rule = await _rule(
        db, trigger="schedule", actions_=[{"kind": "set_description", "template": "d"}]
    )
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule")
    batches = list((await db.execute(select(MutationBatch))).scalars().all())
    assert (result.scanned, result.matched, result.fired) == (3, 3, 3)
    assert len(batches) == 1 and result.batch_ids == [str(batches[0].id)]
    assert {r.state for r in await _runs(db)} == {"done"}
    assert {str(r.batch_id) for r in await _runs(db)} == {str(batches[0].id)}
    assert len({r.execution_id for r in await _runs(db)}) == 1
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "done"


async def test_a_scan_that_fires_nothing_opens_no_batch(db, world):
    rule = await _rule(db, trigger="schedule", conditions=NAME_IS_BAD)
    await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.scanned, result.fired, result.batch_ids) == (2, 0, [])
    assert await _count(db, MutationBatch) == 0


async def test_the_write_budget_is_400(db):
    assert batching.BATCH_WRITE_BUDGET == 400


async def test_scan_rotates_batch_at_400_writes(db, world, monkeypatch):
    monkeypatch.setattr(batching, "BATCH_WRITE_BUDGET", 2)
    rule = await _rule(
        db, trigger="schedule", actions_=[{"kind": "set_description", "template": "d"}]
    )
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule")
    batches = list((await db.execute(select(MutationBatch))).scalars().all())
    assert result.fired == 3
    assert len(batches) == 2 and len(result.batch_ids) == 2
    assert all(b.committed_at is not None for b in batches)


async def test_scan_respects_cap(db, world):
    rule = await _rule(db, trigger="schedule")
    await _cards(db, 5)
    result = await engine.scan(rule, trigger_kind="schedule", max_subjects=3)
    assert (result.scanned, result.fired, result.truncated) == (3, 3, True)


async def test_a_real_scan_and_a_test_run_both_take_the_scan_cap_setting(db, world, monkeypatch):
    async def small():
        return AutomationSettings(fallback_user_id=None, max_cards_per_scan=2)

    monkeypatch.setattr(engine.settings, "load", small)
    rule = await _rule(db, trigger="schedule", conditions=NAME_IS_BAD)
    await _cards(db, 3)
    real = await engine.scan(rule, trigger_kind="schedule")
    test_run = await engine.scan(rule, trigger_kind="schedule", dry_run=True)
    assert (real.scanned, real.truncated) == (2, True)
    assert (test_run.scanned, test_run.truncated) == (2, True)


async def test_scan_with_scope_skips_unreadable_cards(db, world):
    rule = await _rule(db, trigger="schedule")
    visible, hidden = await _cards(db, 2)
    scope = CardReadScope(
        role_key="reader",
        wildcard=False,
        base_view=True,
        denied_types=frozenset({"Application"}),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset({visible.id}),
    )
    result = await engine.scan(rule, trigger_kind="schedule", scope=scope)
    await db.refresh(hidden)
    assert (result.scanned, result.fired) == (1, 1)
    assert hidden.attributes == {}
    assert {str(r.subject_id) for r in await _runs(db)} == {str(visible.id)}


async def test_scan_second_pass_skips_held_cards_and_releases_those_that_stopped_matching(
    db, world
):
    rule = await _rule(db, trigger="schedule", conditions=NAME_IS_BAD)
    bad = await create_card(db, name="bad one")
    await engine.scan(rule, trigger_kind="schedule")
    again = await engine.scan(rule, trigger_kind="schedule")
    assert (again.matched, again.fired) == (1, 0)
    bad.name = "fixed"
    await db.flush()
    third = await engine.scan(rule, trigger_kind="schedule")
    assert (third.released, await _count(db, AutomationHold)) == (1, 0)


async def test_scan_reports_progress_and_counts_a_failed_run(db, world):
    rule = await _rule(
        db,
        trigger="schedule",
        actions_=[{"kind": "set_field", "field": "users", "value": "many"}],
    )
    await _cards(db, 2)
    seen: list[dict] = []
    result = await engine.scan(rule, trigger_kind="schedule", progress=seen.append)
    assert result.failed == 2
    assert seen[-1]["scanned"] == 2 and seen[-1]["fired"] == 2
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_a_test_scan_persists_nothing_and_reports_what_it_would_do(db, world):
    rule = await _rule(db, trigger="schedule")
    cards = await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule", dry_run=True)
    await db.refresh(cards[0])
    assert (result.scanned, result.matched) == (2, 2)
    assert all(r["actions"][0]["status"] == "would" for r in result.reports)
    assert cards[0].attributes == {}
    assert await _runs(db) == []
    assert await _count(db, MutationBatch) == 0
    assert await _count(db, AutomationHold) == 0


async def test_scan_notes_that_a_change_condition_cannot_match_without_an_edit(db, world):
    conditions = {"mode": "all", "members": [{"field": "change.name", "op": "changed"}]}
    rule = await _rule(db, trigger="schedule", conditions=conditions)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.note == "change_conditions_need_a_live_update"


async def test_scan_reads_the_end_of_life_of_a_whole_page_for_an_eol_rule(db, world, monkeypatch):
    seen: list[list[str]] = []

    async def fake_eol(ids):
        seen.append(list(ids))
        return {}

    monkeypatch.setattr(gateway, "get_eol_status", fake_eol)
    conditions = {"mode": "all", "members": [{"field": "eol.status", "op": "is_empty"}]}
    rule = await _rule(db, trigger="schedule", conditions=conditions)
    await _cards(db, 2)
    await engine.scan(rule, trigger_kind="schedule", dry_run=True)
    assert len(seen) == 1 and len(seen[0]) == 2


@pytest.mark.parametrize("kind", ["maintain", "card.deleted"])
async def test_an_event_that_is_not_a_trigger_kind_is_ignored(db, world, kind):
    await _rule(db)
    card = await create_card(db)
    await engine.handle_event(_message(kind, card))
    assert await _runs(db) == []


# --- fix round 1 ---------------------------------------------------------------


async def _secret_type(db):
    await create_card_type(db, key="Secret", label="Secret", is_hidden=True)


async def test_a_relation_to_a_card_of_a_hidden_type_is_no_relation_for_a_condition(db, world):
    await _secret_type(db)
    conditions = {"mode": "all", "members": [{"field": "relations.app_to_itc", "op": "is_empty"}]}
    rule = await _rule(db, conditions=conditions)
    card = await create_card(db, name="Billing")
    hidden = await create_card(db, card_type="Secret", name="Hidden")
    await create_relation(db, type_key="app_to_itc", source_id=card.id, target_id=hidden.id)
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert out.matched


async def test_a_visible_relation_still_counts_for_a_condition(db, world):
    conditions = {"mode": "all", "members": [{"field": "relations.app_to_itc", "op": "is_empty"}]}
    rule = await _rule(db, conditions=conditions)
    card = await create_card(db, name="Billing")
    itc = await create_card(db, card_type="ITComponent", name="Server")
    await create_relation(db, type_key="app_to_itc", source_id=card.id, target_id=itc.id)
    out = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert not out.matched


async def test_a_relation_event_to_a_card_of_a_hidden_type_runs_no_rule(db, world):
    await _secret_type(db)
    await _rule(
        db,
        trigger="relation.created",
        extra_trigger={"relation_type": "app_to_itc"},
        actions_=[{"kind": "set_description", "template": "to:{{trigger.target_name}}"}],
    )
    card = await create_card(db, name="Billing")
    hidden = await create_card(db, card_type="Secret", name="Hidden")
    await engine.handle_event(
        {
            "event": "relation.created",
            "card_id": str(card.id),
            "data": {
                "type": "app_to_itc",
                "source_id": str(card.id),
                "target_id": str(hidden.id),
                "source_name": "Billing",
                "target_name": "Hidden",
            },
        }
    )
    await db.refresh(card)
    assert card.description is None
    assert await _runs(db) == []


async def test_the_name_of_a_visible_relation_end_is_rendered(db, world):
    await _rule(
        db,
        trigger="relation.created",
        extra_trigger={"relation_type": "app_to_itc"},
        actions_=[{"kind": "set_description", "template": "to:{{trigger.target_name}}"}],
    )
    card = await create_card(db, name="Billing")
    itc = await create_card(db, card_type="ITComponent", name="Server")
    await engine.handle_event(
        {
            "event": "relation.created",
            "card_id": str(card.id),
            "data": {
                "type": "app_to_itc",
                "source_id": str(card.id),
                "target_id": str(itc.id),
                "target_name": "Server",
            },
        }
    )
    await db.refresh(card)
    assert card.description == "to:Server"


async def _converging(db, world, kind):
    if kind == "assign_stakeholder":
        return [
            {
                "kind": kind,
                "role": "owner",
                "assignee": {"kind": "user", "user_id": str(world.user.id)},
            }
        ]
    if kind == "set_tags":
        return [{"kind": kind, "mode": "add", "tag_ids": [str(world.tag.id)]}]
    if kind == "update_risk":
        return [
            {"kind": "create_risk", **_RISK_PARAMS, "title_template": "Risk"},
            {"kind": kind, "title_template": "Risk"},
        ]
    itc = await create_card(db, card_type="ITComponent", name="Server")
    return [
        {
            "kind": kind,
            "relation_type": "app_to_itc",
            "target": {"kind": "card", "card_id": str(itc.id)},
        }
    ]


CONVERGING = ["assign_stakeholder", "set_tags", "link_relation", "update_risk"]


@pytest.mark.parametrize("kind", CONVERGING)
async def test_a_run_whose_writes_converged_links_no_batch_and_counts_no_write(db, world, kind):
    rule = await _rule(db, actions_=await _converging(db, world, kind), once=False)
    card = await create_card(db)
    first = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    second = await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert first.batch_id and writes_of(first) == 1
    assert (second.state, second.batch_id) == ("done", None)
    assert second.counters == {}
    assert await _count(db, MutationBatch) == 1


def writes_of(outcome):
    return batching.writes_in(outcome.counters)


@pytest.mark.parametrize("kind", CONVERGING)
async def test_a_test_run_counts_no_write_for_a_state_already_in_place(db, world, kind):
    rule = await _rule(db, actions_=await _converging(db, world, kind), once=False)
    card = await create_card(db)
    await engine.run_rule(
        rule, await _subject(card), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    test_run = await engine.run_rule(
        rule,
        await _subject(card),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        dry_run=True,
    )
    assert (test_run.state, test_run.counters) == ("done", {})


@pytest.mark.parametrize("kind", ["assign_stakeholder", "set_tags", "link_relation"])
async def test_a_test_run_counts_the_write_it_would_make(db, world, kind):
    rule = await _rule(db, actions_=await _converging(db, world, kind), once=False)
    card = await create_card(db)
    test_run = await engine.run_rule(
        rule,
        await _subject(card),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        dry_run=True,
    )
    assert writes_of(test_run) == 1


async def test_a_risk_update_that_changes_the_risk_counts_a_write_and_a_test_run_counts_it(
    db, world
):
    rule = await _rule(
        db,
        actions_=[{"kind": "create_risk", **_RISK_PARAMS, "title_template": "Risk"}],
        once=False,
    )
    # Same rule, edited: its fire key is the one the risk was raised under.
    edited = {
        **rule,
        "definition": {
            **rule["definition"],
            "actions": [{"kind": "update_risk", "title_template": "Renamed"}],
        },
    }
    card = await create_card(db)
    held = SimpleNamespace(id=card.id)  # a test run expires the session's instances
    await engine.run_rule(
        rule, await _subject(held), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    test_run = await engine.run_rule(
        edited,
        await _subject(held),
        trigger_kind="card.created",
        execution_id=str(uuid.uuid4()),
        dry_run=True,
    )
    real = await engine.run_rule(
        edited, await _subject(held), trigger_kind="card.created", execution_id=str(uuid.uuid4())
    )
    assert test_run.counters == real.counters == {"risks_updated": 1}
    assert real.batch_id


async def test_a_scan_whose_runs_all_found_the_state_in_place_lists_no_batch(db, world):
    rule = await _rule(
        db,
        trigger="schedule",
        once=False,
        actions_=[{"kind": "set_tags", "mode": "add", "tag_ids": [str(world.tag.id)]}],
    )
    await _cards(db, 2)
    first = await engine.scan(rule, trigger_kind="schedule")
    again = await engine.scan(rule, trigger_kind="schedule")
    assert len(first.batch_ids) == 1
    assert (again.fired, again.batch_ids) == (2, [])
    assert await _count(db, MutationBatch) == 1


async def test_a_failure_opening_the_batch_leaves_no_running_run(db, world, monkeypatch):
    @asynccontextmanager
    async def broken(rule, *, label):
        raise RuntimeError("no batch")
        yield

    monkeypatch.setattr(gateway, "batch", broken)
    await _rule(db)
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    assert await _runs(db) == []


async def test_a_rename_during_a_scan_does_not_run_a_card_twice(db, world, monkeypatch):
    monkeypatch.setattr(engine, "PAGE_SIZE", 2)
    rule = await _rule(
        db,
        trigger="schedule",
        once=False,
        actions_=[{"kind": "set_name", "template": "Z-", "mode": "prefix"}],
    )
    await _cards(db, 5)
    await engine.scan(rule, trigger_kind="schedule")
    names = [c.name for c in (await db.execute(select(Card))).scalars().all()]
    assert not [n for n in names if n.startswith("Z-Z-")]
    assert len(names) == 5


async def test_a_rename_during_a_scan_skips_no_card(db, world, monkeypatch):
    monkeypatch.setattr(engine, "PAGE_SIZE", 2)
    rule = await _rule(
        db,
        trigger="schedule",
        once=False,
        actions_=[{"kind": "set_name", "template": "Z-", "mode": "prefix"}],
    )
    await _cards(db, 5)
    result = await engine.scan(rule, trigger_kind="schedule")
    names = sorted(c.name for c in (await db.execute(select(Card))).scalars().all())
    assert names == [f"Z-Card {i:02d}" for i in range(5)]
    assert result.scanned == 5


async def test_a_scan_that_archives_cards_acts_on_every_page(db, world, monkeypatch):
    monkeypatch.setattr(engine, "PAGE_SIZE", 2)
    rule = await _rule(
        db,
        trigger="schedule",
        once=False,
        actions_=[{"kind": "archive_card", "confirm": True}],
    )
    cards = await _cards(db, 5)
    result = await engine.scan(rule, trigger_kind="schedule")
    states = {c.status for c in (await db.execute(select(Card))).scalars().all()}
    assert (states, result.scanned, result.fired) == ({"ARCHIVED"}, 5, 5)
    assert len(cards) == 5


async def test_a_card_that_cannot_be_read_fails_alone_and_the_scan_goes_on(
    db, world, monkeypatch, caplog
):
    rule = await _rule(db, trigger="schedule", once=False)
    await _cards(db, 3)
    real = engine.build_subject

    async def build(card, **kwargs):
        if card.name == "Card 01":
            raise RuntimeError("unreadable")
        return await real(card, **kwargs)

    monkeypatch.setattr(engine, "build_subject", build)
    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.scanned, result.fired, result.failed) == (3, 2, 1)
    assert "unreadable" in caplog.text


async def test_a_run_that_crashes_outside_its_actions_fails_alone(db, world, monkeypatch):
    rule = await _rule(db, trigger="schedule", once=False)
    await _cards(db, 3)
    real = engine.run_rule

    async def run(rule, subject, **kwargs):
        if subject.card["name"] == "Card 00":
            raise TypeError("'<' not supported")
        return await real(rule, subject, **kwargs)

    monkeypatch.setattr(engine, "run_rule", run)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.scanned, result.fired, result.failed) == (3, 2, 1)


async def test_a_scan_ends_cleanly_when_its_rule_is_deleted_midway(db, world, monkeypatch):
    rule = await _rule(db, trigger="schedule", once=False)
    await _cards(db, 4)
    real_open, calls = repo.open_run, []

    async def open_run(db_, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            await repo.delete_rule(db_, rule["id"])
            raise RuntimeError("the rule is gone")
        return await real_open(db_, **kwargs)

    monkeypatch.setattr(repo, "open_run", open_run)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.scanned, len(calls)) == (2, 2)  # the other two cards were never touched


async def test_a_run_that_writes_more_than_its_actions_rotates_the_batch_early(
    db, world, monkeypatch
):
    monkeypatch.setattr(batching, "BATCH_WRITE_BUDGET", 3)
    rule = await _rule(
        db,
        trigger="schedule",
        actions_=[
            {
                "kind": "create_related_card",
                "card_type": "ITComponent",
                "relation_type": "app_to_itc",
                "name_template": "Part of {{card.name}}",
            }
        ],
    )
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, len(result.batch_ids)) == (3, 3)


async def test_a_progress_callback_that_raises_does_not_stop_the_scan(db, world, caplog):
    rule = await _rule(db, trigger="schedule")
    await _cards(db, 2)

    def boom(_progress):
        raise RuntimeError("cosmetic")

    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        result = await engine.scan(rule, trigger_kind="schedule", progress=boom)
    assert (result.scanned, result.fired) == (2, 2)
    assert "progress callback failed" in caplog.text


async def test_a_crash_in_one_card_still_closes_the_batch(db, world, monkeypatch):
    rule = await _rule(db, trigger="schedule")
    await _cards(db, 2)
    real = engine.run_rule
    calls = []

    async def crash_on_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("crash")
        return await real(*args, **kwargs)

    monkeypatch.setattr(engine, "run_rule", crash_on_second)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed) == (1, 1)
    batches = list((await db.execute(select(MutationBatch))).scalars().all())
    assert len(batches) == 1 and batches[0].committed_at is not None


async def test_a_crash_reading_the_next_page_still_closes_the_batch(db, world, monkeypatch):
    monkeypatch.setattr(engine, "PAGE_SIZE", 1)
    rule = await _rule(db, trigger="schedule")
    await _cards(db, 2)
    real = gateway.search_cards
    calls = []

    async def search(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("crash")
        return await real(*args, **kwargs)

    monkeypatch.setattr(gateway, "search_cards", search)
    with pytest.raises(RuntimeError):
        await engine.scan(rule, trigger_kind="schedule")
    batches = list((await db.execute(select(MutationBatch))).scalars().all())
    assert len(batches) == 1 and batches[0].committed_at is not None


async def test_one_rules_crash_does_not_stop_the_next_rule_of_an_event(db, world, monkeypatch):
    await _rule(db, name="A first")
    await _rule(db, name="B second")
    real = engine.run_rule

    async def crash_for_a(rule, subject, **kwargs):
        if rule["name"] == "A first":
            raise RuntimeError("crash")
        return await real(rule, subject, **kwargs)

    monkeypatch.setattr(engine, "run_rule", crash_for_a)
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    assert len(await _runs(db)) == 1


async def test_one_rules_release_check_crash_does_not_stop_the_next(db, world, monkeypatch):
    first = await _rule(db, name="A first", conditions=NAME_IS_BAD)
    second = await _rule(db, name="B second", conditions=NAME_IS_BAD)
    card = await create_card(db, name="fine")
    for rule in (first, second):
        await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    real = engine.build_subject
    calls = []

    async def crash_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("crash")
        return await real(*args, **kwargs)

    monkeypatch.setattr(engine, "build_subject", crash_once)
    await engine.handle_event(_message("card.updated", card, changes={}))
    assert await _count(db, AutomationHold) == 1


# --- a person's run does not see a relation to a card the person cannot read ----------------


def _scope(*, denied=(), unrestricted=False, readable_ids=()):
    return CardReadScope(
        role_key="reader",
        wildcard=unrestricted,
        base_view=True,
        denied_types=frozenset(denied),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(readable_ids),
    )


def _relation_rule(op, value=None):
    row = {"field": "relations.app_to_itc", "op": op}
    if value is not None:
        row["value"] = value
    return {"mode": "all", "members": [row]}


async def _app_with_hidden_component(db):
    app = await create_card(db, name="App")
    itc = await create_card(db, card_type="ITComponent", name="Secret component")
    await create_relation(db, type_key="app_to_itc", source_id=app.id, target_id=itc.id)
    return app


@pytest.mark.parametrize(
    ("op", "value", "matches"),
    [("count_eq", 1, 0), ("count_eq", 0, 1), ("has_any", None, 0), ("has_none", None, 1)],
)
async def test_a_relation_to_a_card_the_caller_cannot_read_is_not_counted(
    db, world, op, value, matches
):
    await _app_with_hidden_component(db)
    rule = await _rule(db, trigger="schedule", conditions=_relation_rule(op, value))
    result = await engine.scan(
        rule, trigger_kind="schedule", dry_run=True, scope=_scope(denied={"ITComponent"})
    )
    assert (result.scanned, result.matched) == (1, matches)


@pytest.mark.parametrize("scope", [None, _scope(unrestricted=True), _scope()])
async def test_the_same_relation_counts_for_an_unscoped_scan_and_an_unrestricted_caller(
    db, world, scope
):
    await _app_with_hidden_component(db)
    rule = await _rule(db, trigger="schedule", conditions=_relation_rule("count_eq", 1))
    result = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
    assert (result.scanned, result.matched) == (1, 1)


async def test_a_related_reference_does_not_resolve_a_card_the_caller_cannot_read(db, world):
    subject = await create_card(db, name="Subject")
    other = await create_card(db, name="Other")
    await create_relation(db, type_key="app_to_app", source_id=subject.id, target_id=other.id)
    lonely = await create_card(db, name="Lonely")
    set_parent = {
        "kind": "set_parent",
        "target": {"kind": "related", "relation_type": "app_to_app"},
    }
    rule = await _rule(db, trigger="schedule", actions_=[set_parent])
    scope = _scope(denied={"Application"}, readable_ids={subject.id, lonely.id})

    scoped = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
    unscoped = await engine.scan(rule, trigger_kind="schedule", dry_run=True)

    outcome = {r["subject_name"]: r["actions"][0] for r in scoped.reports}
    assert outcome["Subject"] == outcome["Lonely"]
    assert outcome["Subject"]["refs"] == []
    assert "Other" not in str(scoped.reports)
    assert unscoped.reports and "Other" in str(unscoped.reports)


# --- a person's run does not see a parent the person cannot read ------------------------------


async def _child_of_a_held_parent(db, world):
    parent = await create_card(db, name="Parent")
    db.add(Stakeholder(card_id=parent.id, user_id=world.user.id, role="owner"))
    child = await create_card(db, name="Child", parent_id=parent.id)
    lonely = await create_card(db, name="Lonely")
    await db.flush()
    todo = {
        "kind": "create_todo",
        "description_template": "look",
        "assignee": {"kind": "parent_role_holder", "role": "owner"},
    }
    rule = await _rule(db, trigger="schedule", actions_=[todo])
    return rule, child, lonely


async def test_a_parent_the_caller_cannot_read_counts_as_no_parent(db, world):
    rule, child, lonely = await _child_of_a_held_parent(db, world)
    scope = _scope(denied={"Application"}, readable_ids={child.id, lonely.id})
    scoped = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
    outcome = {r["subject_name"]: r["actions"][0] for r in scoped.reports}
    assert outcome["Child"] == outcome["Lonely"]
    for scope in (None, _scope(unrestricted=True), _scope(readable_ids={child.id, lonely.id})):
        seen = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
        assert {r["subject_name"]: r["actions"][0] for r in seen.reports}["Child"] != outcome[
            "Lonely"
        ]


async def test_a_parent_the_caller_cannot_read_loses_its_label_too(db, world):
    parent = await create_card(db, name="Parent")
    child = await create_card(db, name="Child", parent_id=parent.id, parent_label="commercial")
    scope = _scope(denied={"Application"}, readable_ids={child.id})
    data = await gateway.get_card(str(child.id))
    assert data.parent_label == "commercial"
    subject = await subjects.build_subject(data, need=set(), scope=scope)
    assert (subject.card["parent_id"], subject.card["parent_label"]) == (None, None)


async def test_a_parent_the_caller_can_read_stays_the_parent(db, world):
    parent = await create_card(db, name="Parent")
    child = await create_card(db, name="Child", parent_id=parent.id)
    readable = _scope(denied={"Application"}, readable_ids={child.id, parent.id})
    subject = await subjects.build_subject(
        await gateway.get_card(str(child.id)), need=set(), scope=readable
    )
    assert subject.card["parent_id"] == str(parent.id)


# --- a person's test run does not reveal a related card the person cannot read --------------


async def _app_with_a_related_server(db, world):
    app = await create_card(db, name="Billing")
    # Under a parent, so only the lookup (not the sibling-name check at the root) sees it.
    parent = await create_card(db, card_type="ITComponent", name="Rack")
    server = await create_card(db, card_type="ITComponent", name="Server", parent_id=parent.id)
    await create_relation(db, source_id=app.id, target_id=server.id)
    rule = await _rule(
        db,
        trigger="schedule",
        actions_=[
            {
                "kind": "create_related_card",
                "card_type": "ITComponent",
                "relation_type": "app_to_itc",
                "name_template": "Server",
            }
        ],
    )
    return rule, app, server


async def test_a_related_card_the_caller_cannot_read_is_not_reported_as_existing(db, world):
    rule, app, server = await _app_with_a_related_server(db, world)
    scope = _scope(denied={"ITComponent"}, readable_ids={app.id})
    hidden_id = str(server.id)
    scoped = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
    (action,) = scoped.reports[0]["actions"]
    assert action["code"] == "related_card_created"
    assert hidden_id not in str(scoped.reports)


async def test_a_related_card_the_caller_can_read_or_no_person_reads_is_reported_as_existing(
    db, world
):
    rule, app, server = await _app_with_a_related_server(db, world)
    for scope in (None, _scope(unrestricted=True)):
        seen = await engine.scan(rule, trigger_kind="schedule", dry_run=True, scope=scope)
        assert seen.reports[0]["actions"][0]["code"] == "related_card_exists"


# ── notify ──────────────────────────────────────────────────────────────


def _tell(*recipients) -> dict:
    return {"kind": "notify", "recipients": list(recipients), "title_template": "{{card.name}}"}


def _tell_ada(world) -> dict:
    return _tell({"kind": "user", "user_id": str(world.user.id)})


async def test_a_scan_over_three_cards_sends_one_notification(db, world, bell):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule")
    (notice,) = bell
    assert notice["data"]["count"] == 3
    assert result.counters == {"notified": 1}
    assert result.batch_ids == []
    summary = [r for r in await _runs(db) if r.trigger_kind == "summary"]
    assert [(str(r.execution_id), r.subject_id, r.state, r.summary) for r in summary] == [
        (result.execution_id, None, "done", {"code": "summary_sent", "people": 1, "cards": 3})
    ]


@pytest.mark.parametrize("dry_run", [False, True])
async def test_a_scan_with_nobody_readable_holds_nothing(db, world, bell, dry_run):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    world.user.is_active = False
    await db.flush()
    result = await engine.scan(rule, trigger_kind="schedule", dry_run=dry_run)
    assert result.counters == {}


async def test_three_cards_one_person_counts_one_notified(db, world, bell):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.counters["notified"] == 1


async def test_a_test_run_sends_nothing(db, world, bell):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    result = await engine.scan(rule, trigger_kind="schedule", dry_run=True)
    assert result.counters == {"notified": 1}
    assert bell == [] and await _runs(db) == []
    assert await repo.last_notice_sent(db, rule["id"], world.user.id) is None


async def test_a_failing_card_does_not_lose_the_others_notices(db, world, bell, monkeypatch):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    real = engine.run_rule
    seen: list[str] = []

    async def second_fails(rule, subject, **kwargs):
        seen.append(subject.card["id"])
        if len(seen) == 2:
            raise RuntimeError("card exploded")
        return await real(rule, subject, **kwargs)

    monkeypatch.setattr(engine, "run_rule", second_fails)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.failed == 1
    (notice,) = bell
    assert notice["data"]["count"] == 2


async def test_a_role_recipient_is_resolved_without_a_stakeholder_condition(db, world, bell):
    await _rule(db, actions_=[_tell({"kind": "role_holder", "role": "owner"})])
    card = await create_card(db, name="Billing")
    db.add(Stakeholder(card_id=card.id, user_id=world.user.id, role="owner"))
    await db.flush()
    await engine.handle_event(_message("card.created", card))
    assert [(r["user_id"], r["title"]) for r in bell] == [(world.user.id, "Billing")]
    # an event that sends writes no summary row
    assert [r.trigger_kind for r in await _runs(db)] == ["card.created"]


async def test_a_rule_deleted_mid_scan_flushes_nothing(db, world, bell, monkeypatch):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 3)
    real = engine.run_rule
    seen: list[str] = []

    async def deleted_on_second(rule_, subject, **kwargs):
        seen.append(subject.card["id"])
        if len(seen) == 2:
            await repo.delete_rule(db, rule["id"])
            raise RuntimeError("rule gone")
        return await real(rule_, subject, **kwargs)

    monkeypatch.setattr(engine, "run_rule", deleted_on_second)
    await engine.scan(rule, trigger_kind="schedule")
    assert len(seen) == 2 and bell == []
    assert await _runs(db) == []


async def test_a_summary_row_that_cannot_be_written_does_not_fail_the_scan(
    db, world, bell, monkeypatch, caplog
):
    rule = await _rule(db, trigger="schedule", actions_=[_tell_ada(world)])
    await _cards(db, 2)

    async def rule_gone(session, **kwargs):
        raise RuntimeError("foreign key")

    monkeypatch.setattr(repo, "record_summary_run", rule_gone)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.counters["notified"] == 1
    assert rule["id"] in caplog.text
    assert [r.trigger_kind for r in await _runs(db)] == ["schedule", "schedule"]


async def test_a_survey_rule_notifies_once_about_all_its_surveys(db, world, bell):
    from app.models.survey import Survey

    for name in ("One", "Two"):
        db.add(
            Survey(
                name=name,
                target_type_key="Application",
                status="active",
                sent_at=datetime.now(UTC) - timedelta(days=3),
            )
        )
    await db.flush()
    notify = {
        "kind": "notify",
        "recipients": [{"kind": "user", "user_id": str(world.user.id)}],
        "title_template": "{{survey.name}}: {{survey.completion}}% after {{survey.sent_days_ago}}",
    }
    rule = await _rule(
        db,
        trigger="schedule",
        extra_trigger={"cron": "0 3 * * *"},
        subject_type="__surveys__",
        actions_=[notify],
        once=False,
    )
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed) == (2, 0)
    (row,) = bell
    assert sorted(row["message"].split("\n")[1:]) == [
        "• One: 100% after 3",
        "• Two: 100% after 3",
    ]
    summary = next(r for r in await _runs(db) if r.trigger_kind == "summary")
    assert (summary.subject_type, summary.summary) == (
        "__surveys__",
        {"code": "survey_summary_sent", "people": 1, "surveys": 2},
    )


# --- webhooks ----------------------------------------------------------------------------

HOOK_HOST = "hooks.example.com"
HOOK = {"kind": "webhook", "url": f"https://{HOOK_HOST}/tok-123"}
RENAME = {"kind": "set_name", "template": "x ", "mode": "prefix"}


@pytest.fixture
async def hooked(db, world, monkeypatch):
    """The real ``webhook.send`` over a fake network: ``calls`` are the bodies that left,
    ``answer`` is the status, or ``None`` for a host that does not answer."""
    await automation_settings.save({"webhook_allow_hosts": [HOOK_HOST]}, db=db)
    state = SimpleNamespace(calls=[], answer=200)
    real = webhook.send

    async def resolve(host):
        return ["93.184.216.34"]

    async def exchange(address, request):
        state.calls.append(json.loads(request.content))
        if state.answer is None:
            raise OSError("no route")
        return state.answer

    async def send(url, body, **kwargs):
        return await real(url, body, resolve=resolve, exchange=exchange, **kwargs)

    monkeypatch.setattr(webhook, "send", send)
    webhook._unanswered.clear()
    webhook._paused_until.clear()
    yield state
    webhook._unanswered.clear()
    webhook._paused_until.clear()


def _pause():
    webhook._paused_until[HOOK_HOST] = webhook._now() + 300


async def test_a_failed_webhook_keeps_the_card_handled(db, world, hooked):
    hooked.answer = 500
    rule = await _rule(db, actions_=[HOOK])
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    (run,) = await _runs(db)
    assert (run.state, run.error) == ("failed", "webhook_rejected")
    assert await repo.get_hold(db, rule["id"], card.id) is not None
    await engine.handle_event(_message("card.created", card))
    await engine.scan(rule, trigger_kind="schedule")
    assert len(hooked.calls) == 1
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_a_paused_host_on_an_event_is_a_failed_run_and_a_hold(db, world, hooked):
    _pause()
    rule = await _rule(db, actions_=[HOOK])
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    (run,) = await _runs(db)
    assert (run.state, run.error) == ("failed", "webhook_host_paused")
    assert await repo.get_hold(db, rule["id"], card.id) is not None
    assert hooked.calls == []


async def test_actions_after_a_failed_webhook_do_not_run(db, world, hooked):
    hooked.answer = 500
    await _rule(db, actions_=[HOOK, SET_NOTES])
    card = await create_card(db)
    await engine.handle_event(_message("card.created", card))
    await db.refresh(card)
    assert card.attributes == {}
    (run,) = await _runs(db)
    assert [a["kind"] for a in run.summary["actions"]] == ["webhook"]


async def test_a_webhook_only_rule_opens_no_batch(db, world, hooked):
    rule = await _rule(db, trigger="schedule", actions_=[HOOK])
    await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed, result.batch_ids) == (2, 0, [])
    assert result.counters == {"webhooks": 2}
    assert await _count(db, MutationBatch) == 0


async def test_a_survey_rule_calls_once_per_survey(db, world, hooked):
    from app.models.survey import Survey

    for name in ("One", "Two"):
        db.add(
            Survey(
                name=name,
                target_type_key="Application",
                status="active",
                sent_at=datetime.now(UTC) - timedelta(days=3),
            )
        )
    await db.flush()
    rule = await _rule(
        db,
        trigger="schedule",
        extra_trigger={"cron": "0 3 * * *"},
        subject_type="__surveys__",
        actions_=[HOOK],
        once=False,
    )
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed) == (2, 0)
    assert sorted(c["survey"]["name"] for c in hooked.calls) == ["One", "Two"]
    assert all("card" not in c and c["trigger"] == "schedule" for c in hooked.calls)


async def test_a_scan_stops_at_a_paused_host(db, world, hooked):
    hooked.answer = None
    rule = await _rule(db, trigger="schedule", actions_=[RENAME, HOOK])
    cards = await _cards(db, 6)
    result = await engine.scan(rule, trigger_kind="schedule")
    for card in cards:
        await db.refresh(card)
    assert [c.name.startswith("x ") for c in cards] == [True] * 3 + [False] * 3
    held = await repo.held_subject_ids(db, rule["id"])
    assert held == {str(c.id) for c in cards[:3]}
    assert (result.note, result.fired, result.failed) == ("webhook_paused", 3, 4)
    delivery = {
        "kind": "webhook",
        "state": "failed",
        "code": "webhook_host_paused",
        "params": {"host": HOOK_HOST},
    }
    assert result.deliveries == [delivery]
    rows = [r for r in await _runs(db) if r.trigger_kind == "webhook"]
    assert [(r.state, r.error, r.subject_id, r.summary) for r in rows] == [
        (
            "failed",
            "webhook_host_paused",
            None,
            {"code": "webhook_host_paused", "host": HOOK_HOST},
        )
    ]
    assert {r.state for r in await _runs(db)} == {"failed"}

    webhook._unanswered.clear()
    webhook._paused_until.clear()
    hooked.calls.clear()
    hooked.answer = 200
    again = await engine.scan(rule, trigger_kind="schedule")
    assert (again.fired, again.failed, again.note) == (3, 0, None)
    assert sorted(c["card"]["id"] for c in hooked.calls) == sorted(str(c.id) for c in cards[3:])


async def test_a_pause_that_ends_before_the_record_still_leaves_a_trace(
    db, world, hooked, monkeypatch
):
    async def pause_ends(*args, **kwargs):
        webhook._paused_until.clear()

    _pause()
    monkeypatch.setattr(engine, "_send_reminders", pause_ends)
    rule = await _rule(db, trigger="schedule", actions_=[HOOK])
    await _cards(db, 1)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.failed, result.note) == (1, "webhook_paused")
    assert [(r.trigger_kind, r.error) for r in await _runs(db)] == [
        ("webhook", "webhook_host_paused")
    ]
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_a_scan_that_starts_paused_marks_the_rule_failed(db, world, hooked):
    _pause()
    rule = await _rule(db, trigger="schedule", actions_=[HOOK])
    await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed, result.note) == (0, 1, "webhook_paused")
    assert [r.trigger_kind for r in await _runs(db)] == ["webhook"]
    assert await repo.held_subject_ids(db, rule["id"]) == set()
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_a_webhook_after_a_stop_does_not_stop_a_scan(db, world, hooked):
    _pause()
    rule = await _rule(db, trigger="schedule", actions_=[SET_NOTES, {"kind": "stop"}, HOOK])
    await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.fired, result.failed, result.note) == (2, 0, None)


async def test_a_test_run_ignores_the_pause(db, world, hooked):
    _pause()
    rule = await _rule(db, trigger="schedule", actions_=[HOOK])
    await _cards(db, 2)
    result = await engine.scan(rule, trigger_kind="schedule", dry_run=True)
    assert (result.fired, result.failed, result.note) == (2, 0, None)
    assert hooked.calls == [] and await _runs(db) == []


@pytest.mark.parametrize("via", ["event", "scan"])
async def test_no_session_is_open_during_the_call(db, world, hooked, monkeypatch, via):
    open_now = 0
    seen: list[int] = []

    @asynccontextmanager
    async def counted():
        nonlocal open_now
        open_now += 1
        try:
            yield db
        finally:
            open_now -= 1

    for module in (automation_settings, webhook_secrets, gateway, engine):
        monkeypatch.setattr(module, "async_session", counted)
    inner = webhook.send

    async def send(url, body, **kwargs):
        seen.append(open_now)
        return await inner(url, body, **kwargs)

    monkeypatch.setattr(webhook, "send", send)
    await webhook_secrets.put(db, "ci", "s" * 20)
    rule = await _rule(
        db,
        trigger="schedule" if via == "scan" else "card.created",
        actions_=[RENAME, {**HOOK, "secret": "ci"}],
    )
    card = await create_card(db)
    if via == "scan":
        await engine.scan(rule, trigger_kind="schedule")
    else:
        await engine.handle_event(_message("card.created", card))
    assert seen == [0]
