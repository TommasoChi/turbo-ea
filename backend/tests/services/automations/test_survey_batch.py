"""A scheduled rule sends one survey about the cards it matched."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.automation_hold import AutomationHold
from app.models.base import Base
from app.models.card_type import CardType
from app.models.mutation_batch import MutationBatch
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.models.todo import Todo
from app.services import notification_service, rollback_service, survey_service
from app.services.automations import (
    engine,
    gateway,
    model,
    notices,
    subjects,
    survey_batch,
)
from app.services.automations import repository as repo
from app.services.automations import settings as automation_settings
from app.services.event_bus import event_bus
from tests.conftest import create_card, create_role, create_user
from tests.services.automations.conftest import COST_FIELD
from tests.services.automations.test_engine import _count, _rule, _runs

SEND = {
    "kind": "send_survey",
    "name_template": "Check {{rule.name}}",
    "roles": ["owner"],
    "fields": [{"key": "notes", "action": "maintain"}],
}
TODAY = date(2026, 12, 22)


async def _send_rule(db, *, actions_=None, conditions=None, once=True):
    return await _rule(
        db,
        trigger="schedule",
        extra_trigger={"cron": "0 3 * * *"},
        actions_=actions_ or [SEND],
        conditions=conditions,
        once=once,
        name="Ask owners",
    )


async def _holds(db, card, user):
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role="owner"))
    await db.flush()


async def _card(db, name, owner=None, **kw):
    card = await create_card(db, name=name, **kw)
    if owner is not None:
        await _holds(db, card, owner)
    return card


async def _surveys(db) -> list[Survey]:
    return list((await db.execute(select(Survey))).scalars())


async def _asked(db) -> set[tuple[str, str]]:
    rows = await db.execute(select(SurveyResponse.card_id, SurveyResponse.user_id))
    return {(str(c), str(u)) for c, u in rows}


async def _pending(db) -> dict[str, bool]:
    rows = await db.execute(select(AutomationHold.subject_id, AutomationHold.survey_pending))
    return {str(i): p for i, p in rows}


async def _delivery_rows(db):
    return [r for r in await _runs(db) if r.trigger_kind == "survey"]


async def _send(cards, *, dry_run=False, settle=None, fields=None, roles=None):
    kwargs = {
        "name": "S",
        "message": "",
        "description": "",
        "card_type": "Application",
        "card_ids": [str(c.id) for c in cards],
        "roles": roles or ["owner"],
        "fields": fields if fields is not None else [{"key": "notes", "action": "maintain"}],
        "settle": settle,
        "dry_run": dry_run,
    }
    if dry_run:
        return await gateway.send_survey(**kwargs)
    async with gateway.batch({"id": "r1", "name": "R"}, label="t"):
        return await gateway.send_survey(**kwargs)


def _refuse_first_send(monkeypatch):
    real, calls = gateway.send_survey, []

    async def once(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise gateway.Refused("survey_field_unknown", "gone")
        return await real(**kwargs)

    monkeypatch.setattr(gateway, "send_survey", once)


# ── compose ──────────────────────────────────────────────────────────────


def test_compose_renders_the_date_on_one_line():
    action = {
        "name_template": "Due\n{{today}}",
        "message_template": "{{rule.name}}\nplease",
    }
    assert survey_batch.compose({"name": "R"}, action, TODAY) == {
        "name": "Due 2026-12-22",
        "message": "R\nplease",
        "description": "",
    }


def test_an_empty_name_falls_back_to_the_rules_name_and_is_cut_at_200():
    out = survey_batch.compose({"name": "Rule" * 100}, {"name_template": "{{card.name}}"}, TODAY)
    assert out["name"] == ("Rule" * 100)[:200]


def test_compose_renders_the_description_and_invents_no_name():
    out = survey_batch.compose({}, {"description_template": "On {{today}}"}, TODAY)
    assert out == {"name": "", "message": "", "description": "On 2026-12-22"}


# ── flush and record ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("once", "dry_run", "settles"),
    [(True, False, True), (True, True, False), (False, False, False)],
    ids=["once", "test-run", "repeating"],
)
async def test_flush_asks_the_gateway_for_the_rules_survey(monkeypatch, once, dry_run, settles):
    calls: list[dict] = []

    async def fake(**kwargs):
        calls.append(kwargs)
        return gateway.SurveySent(None, 1, 0, 0)

    monkeypatch.setattr(gateway, "send_survey", fake)
    rule = {"id": "r1", "name": "R", "definition": {"subject_type": "Application"}}
    action = {**SEND, "name_template": "{{today}}"}
    await survey_batch.flush(rule, action, ["c1"], once=once, dry_run=dry_run, today=TODAY)
    (kwargs,) = calls
    assert (kwargs.pop("settle") is not None) is settles
    assert kwargs == {
        "name": "2026-12-22",
        "message": "",
        "description": "",
        "card_type": "Application",
        "card_ids": ["c1"],
        "roles": ["owner"],
        "fields": SEND["fields"],
        "dry_run": dry_run,
    }


@pytest.mark.parametrize(
    ("error", "code", "logged"),
    [
        (gateway.Refused("role_unknown", "gone"), "role_unknown", []),
        (RuntimeError("boom"), "unexpected_error", ["Rule r1 could not send its survey"]),
    ],
    ids=["refused", "unexpected"],
)
async def test_flush_turns_a_failure_into_a_failed_delivery(
    monkeypatch, caplog, error, code, logged
):
    async def fake(**kwargs):
        raise error

    monkeypatch.setattr(gateway, "send_survey", fake)
    rule = {"id": "r1", "name": "R", "subject_type": "Application"}
    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        out = await survey_batch.flush(rule, SEND, [], once=True, dry_run=False, today=TODAY)
    assert out == (survey_batch.Delivery("survey", "failed", code), None)
    assert [r.getMessage() for r in caplog.records] == logged


async def test_a_delivery_row_that_cannot_be_written_is_logged(monkeypatch, caplog):
    def no_session():
        raise RuntimeError("no database")

    monkeypatch.setattr(survey_batch, "async_session", no_session)
    delivery = survey_batch.Delivery("survey", "done", "survey_sent")
    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        await survey_batch.record("r1", "e1", delivery)
    assert [r.getMessage() for r in caplog.records] == ["No delivery row for rule r1"]


# ── gateway ──────────────────────────────────────────────────────────────


async def test_no_active_card_left_never_calls_the_survey_service(db, world, monkeypatch):
    await _card(db, "Bystander", world.user)
    gone = [await _card(db, n, world.user, status="ARCHIVED") for n in ("A", "B")]

    async def boom(*a, **kw):
        raise AssertionError("an empty card list surveys the whole type")

    monkeypatch.setattr(survey_service, "resolve_targets", boom)
    settled: list = []

    async def settle(db_, ids):
        settled.extend(ids)

    sent = await _send(gone, settle=settle)
    assert sent == gateway.SurveySent(None, 0, 0, 0)
    assert await _surveys(db) == [] and settled == []


async def test_an_archived_card_is_left_out_and_the_rest_are_asked(db, world):
    live = await _card(db, "Live", world.user)
    gone = await _card(db, "Gone", world.user, status="ARCHIVED")
    settled: list = []

    async def settle(db_, ids):
        settled.extend(ids)

    sent = await _send([live, gone], settle=settle)
    assert (sent.cards, sent.people, sent.requests) == (1, 1, 1)
    assert await _asked(db) == {(str(live.id), str(world.user.id))}
    assert settled == [str(live.id)]


async def test_a_person_is_not_asked_about_a_card_they_cannot_open(db, world):
    await create_role(db, key="blind", label="Blind", permissions={}, is_system=False)
    blind = await create_user(db, role="blind", display_name="No Access")
    card = await _card(db, "Secret", world.user)
    await _holds(db, card, blind)
    # The stakeholder role grants nothing here, and the app role has no inventory.view.
    sent = await _send([card])
    assert (sent.people, sent.requests) == (1, 1)
    assert await _asked(db) == {(str(card.id), str(world.user.id))}


async def test_an_inactive_or_expired_holder_is_not_asked(db, world):
    card = await _card(db, "Billing", world.user)
    await _holds(db, card, world.other)
    world.user.is_active = False
    world.other.access_expires_at = datetime.now(UTC) - timedelta(days=1)
    await db.flush()
    sent = await _send([card])
    assert sent == gateway.SurveySent(None, 1, 0, 0)
    assert await _surveys(db) == []


async def test_a_role_or_field_removed_since_is_a_refusal(db, world):
    # A dry run expires the shared session: keep the id out of the ORM object.
    card = SimpleNamespace(id=(await _card(db, "Billing", world.user)).id)
    for kwargs, code in (
        ({"roles": ["ghost"]}, "role_unknown"),
        ({"fields": [{"key": COST_FIELD, "action": "confirm"}]}, "survey_field_is_cost"),
        ({"fields": [{"key": "ghost", "action": "confirm"}]}, "survey_field_unknown"),
    ):
        for dry_run in (True, False):
            with pytest.raises(gateway.Refused) as caught:
                await _send([card], dry_run=dry_run, **kwargs)
            assert caught.value.code == code
    assert await _surveys(db) == []


async def test_a_type_hidden_since_is_not_surveyed(db, world):
    card = await _card(db, "Billing", world.user)
    ct = await db.scalar(select(CardType).where(CardType.key == "Application"))
    ct.is_hidden = True
    await db.flush()
    assert await _send([card]) == gateway.SurveySent(None, 0, 0, 0)


async def test_a_test_run_counts_the_same_people_and_publishes_nothing(db, world, monkeypatch):
    card = await _card(db, "Billing", world.user)
    published: list = []
    monkeypatch.setattr(event_bus, "publish", lambda *a, **kw: published.append(a))
    sent = await _send([card], dry_run=True)
    assert sent == gateway.SurveySent(None, 1, 1, 1)
    assert await _surveys(db) == [] and published == []


async def test_one_request_notification_per_person(db, world, bell):
    cards = [await _card(db, n, world.user) for n in ("A", "B")]
    sent = await _send(cards)
    assert (sent.people, sent.requests) == (1, 2)
    (row,) = bell
    (survey,) = await _surveys(db)
    assert sent.survey_id == str(survey.id)
    assert (survey.status, survey.created_by) == ("active", None)
    assert row["user_id"] == world.user.id and row["data"]["card_count"] == 2


async def test_a_lost_notification_does_not_fail_a_committed_survey(db, world, monkeypatch):
    card = await _card(db, "Billing", world.user)

    async def boom(*a, **kw):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(notification_service, "deliver_notification_batch", boom)
    assert (await _send([card])).people == 1


async def test_send_notices_takes_uuids_and_text(monkeypatch):
    calls: list = []

    async def fake(recipients, *, notif_type, actor_id=None, require_card_read=False):
        calls.append((recipients, notif_type))
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    uid, cid = uuid.uuid4(), uuid.uuid4()
    await gateway.send_notices([{"user_id": uid, "card_id": cid}], notif_type="survey_request")
    await gateway.send_notices([{"user_id": str(uid), "card_id": str(cid)}])
    assert [n for _, n in calls] == ["survey_request", "automation_notice"]
    assert all(r[0] == {"user_id": uid, "card_id": cid} for r, _ in calls)


# ── scans ────────────────────────────────────────────────────────────────


async def test_a_scan_sends_one_survey_for_all_its_cards(db, world, bell):
    rule = await _send_rule(db)
    cards = [await _card(db, n, world.user) for n in ("A", "B", "C")]
    result = await engine.scan(rule, trigger_kind="schedule")
    (survey,) = await _surveys(db)
    assert survey.name == "Check Ask owners"
    assert await _asked(db) == {(str(c.id), str(world.user.id)) for c in cards}
    assert await _pending(db) == {str(c.id): False for c in cards}
    assert (result.counters["surveys"], result.counters["survey_cards"]) == (1, 3)
    delivery = {
        "kind": "survey",
        "state": "done",
        "code": "survey_sent",
        "params": {"survey_id": str(survey.id), "cards": 3, "people": 1, "requests": 3},
    }
    assert result.deliveries == [delivery]
    (row,) = await _delivery_rows(db)
    assert (row.state, row.error, row.subject_id) == ("done", None, None)
    assert row.summary == {"code": "survey_sent", **delivery["params"]}
    assert str(row.execution_id) == result.execution_id
    assert str(row.batch_id) == result.batch_ids[0]

    again = await engine.scan(rule, trigger_kind="schedule")
    assert (again.fired, again.deliveries, len(await _surveys(db))) == (0, [], 1)


async def test_the_survey_joins_the_scans_batch(db, world):
    rule = await _send_rule(db)
    await _card(db, "A", world.user)
    result = await engine.scan(rule, trigger_kind="schedule")
    (batch,) = (await db.execute(select(MutationBatch))).scalars()
    assert result.batch_ids == [str(batch.id)] and batch.summary["writes"] == 1


async def test_a_retry_resumes_only_the_survey(db, world, bell, monkeypatch):
    rule = await _send_rule(
        db,
        actions_=[
            {"kind": "set_name", "mode": "prefix", "template": "! "},
            {
                "kind": "create_todo",
                "assignee": {"kind": "user", "user_id": str(world.user.id)},
                "description_template": "look",
            },
            {
                "kind": "notify",
                "recipients": [{"kind": "user", "user_id": str(world.user.id)}],
                "title_template": "hi",
            },
            SEND,
        ],
    )
    card = await _card(db, "Billing", world.user)
    _refuse_first_send(monkeypatch)
    first = await engine.scan(rule, trigger_kind="schedule")
    assert first.failed == 1 and await _pending(db) == {str(card.id): True}
    episode = (await repo.get_hold(db, rule["id"], card.id))["episode"]

    second = await engine.scan(rule, trigger_kind="schedule")
    await db.refresh(card)
    assert card.name == "! Billing"
    assert await _count(db, Todo) == 1
    assert [r["title"] for r in bell].count("hi") == 1
    assert len(await _surveys(db)) == 1 and second.failed == 0
    assert [a["kind"] for a in second.reports[0]["actions"]] == ["send_survey"]
    assert await _pending(db) == {str(card.id): False}
    assert (await repo.get_hold(db, rule["id"], card.id))["episode"] == episode


async def test_a_card_whose_hold_was_not_stored_is_not_surveyed(db, world, monkeypatch):
    rule = await _send_rule(db)
    lost = await _card(db, "A", world.user)
    kept = await _card(db, "B", world.user)
    real = repo.record_hold

    async def flaky(db_, rule_id, subject_id, **kw):
        if subject_id == str(lost.id):
            raise RuntimeError("no hold")
        await real(db_, rule_id, subject_id, **kw)

    monkeypatch.setattr(repo, "record_hold", flaky)
    await engine.scan(rule, trigger_kind="schedule")
    assert await _asked(db) == {(str(kept.id), str(world.user.id))}


async def test_a_pending_card_that_stopped_matching_is_released_and_not_asked(
    db, world, monkeypatch
):
    rule = await _send_rule(
        db, conditions={"mode": "all", "members": [{"field": "name", "op": "is", "value": "A"}]}
    )
    card = await _card(db, "A", world.user)
    _refuse_first_send(monkeypatch)
    await engine.scan(rule, trigger_kind="schedule")
    card.name = "Z"
    await db.flush()
    second = await engine.scan(rule, trigger_kind="schedule")
    assert (second.released, second.deliveries) == (1, [])
    assert await _surveys(db) == [] and await _pending(db) == {}


async def test_a_pending_hold_is_final_once_the_action_is_removed(db, world, monkeypatch):
    rule = await _send_rule(db)
    await _card(db, "A", world.user)
    _refuse_first_send(monkeypatch)
    await engine.scan(rule, trigger_kind="schedule")
    rule["definition"]["actions"] = [{"kind": "set_field", "field": "notes", "value": "x"}]
    second = await engine.scan(rule, trigger_kind="schedule")
    assert (second.fired, second.deliveries) == (0, [])


async def test_a_card_the_rule_archived_is_not_surveyed(db, world):
    rule = await _send_rule(db, actions_=[SEND, {"kind": "archive_card", "confirm": True}])
    card = await _card(db, "A", world.user)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.deliveries[0]["code"] == "nobody_to_ask"
    assert await _surveys(db) == [] and await _pending(db) == {str(card.id): True}


async def test_the_501st_card_waits_untouched(db, world, monkeypatch):
    monkeypatch.setattr(model, "MAX_SURVEY_CARDS", 2)
    rule = await _send_rule(db)
    cards = [await _card(db, n, world.user) for n in ("A", "B", "C")]
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.note, result.fired) == ("survey_full", 2)
    assert set(await _pending(db)) == {str(c.id) for c in cards[:2]}
    assert {str(r.subject_id) for r in await _runs(db) if r.subject_id} == set(await _pending(db))
    second = await engine.scan(rule, trigger_kind="schedule")
    assert (second.note, second.fired) == (None, 1)


async def test_exactly_the_limit_has_no_note(db, world, monkeypatch):
    monkeypatch.setattr(model, "MAX_SURVEY_CARDS", 2)
    rule = await _send_rule(db)
    for n in ("A", "B"):
        await _card(db, n, world.user)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.note, result.fired) == (None, 2)


async def test_a_rule_deleted_mid_scan_sends_no_survey(db, world, monkeypatch):
    rule = await _send_rule(db)
    await _card(db, "A", world.user)

    async def gone(db_, rule_id):
        return None

    monkeypatch.setattr(repo, "get_rule", gone)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.deliveries == [] and await _surveys(db) == []


async def test_a_test_run_of_a_draft_fills_deliveries(db, world):
    await _card(db, "A", world.user)
    draft = {
        "id": str(uuid.uuid4()),
        "name": "Draft",
        "subject_type": "Application",
        "definition": {"trigger": {"kind": "schedule"}, "actions": [SEND]},
    }
    result = await engine.scan(draft, trigger_kind="schedule", dry_run=True)
    assert result.deliveries == [
        {
            "kind": "survey",
            "state": "done",
            "code": "survey_sent",
            "params": {"survey_id": None, "cards": 1, "people": 1, "requests": 1},
        }
    ]
    assert result.counters["surveys"] == 1 and result.batch_ids == []
    assert await _surveys(db) == [] and await _runs(db) == []
    assert await _count(db, MutationBatch) == 0


async def test_a_failed_survey_marks_the_rule_failed(db, world, monkeypatch):
    rule = await _send_rule(db)
    await _card(db, "A", world.user)

    async def boom(**kwargs):
        raise RuntimeError("card 1234 exploded")

    monkeypatch.setattr(gateway, "send_survey", boom)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.failed == 1
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"
    (row,) = await _delivery_rows(db)
    assert (row.state, row.error, row.summary, row.batch_id) == (
        "failed",
        "unexpected_error",
        {"code": "unexpected_error"},
        None,
    )


async def test_a_batch_that_cannot_open_leaves_a_failed_row(db, world, monkeypatch):
    rule = await _send_rule(db)
    card = await _card(db, "A", world.user)
    real, calls = engine.ScanBatches.provide, []

    async def second_call_fails(self):
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("no batch")
        return await real(self)

    monkeypatch.setattr(engine.ScanBatches, "provide", second_call_fails)
    result = await engine.scan(rule, trigger_kind="schedule")
    (row,) = await _delivery_rows(db)
    assert (row.state, row.error, result.failed) == ("failed", "unexpected_error", 1)
    assert await _surveys(db) == [] and await _pending(db) == {str(card.id): True}


async def test_a_rule_that_changes_its_own_condition_loses_a_failed_survey(db, world, monkeypatch):
    rule = await _send_rule(
        db,
        conditions={"mode": "all", "members": [{"field": "attributes.notes", "op": "is_empty"}]},
        actions_=[{"kind": "set_field", "field": "notes", "value": "seen"}, SEND],
    )
    await _card(db, "A", world.user)
    _refuse_first_send(monkeypatch)
    await engine.scan(rule, trigger_kind="schedule")
    second = await engine.scan(rule, trigger_kind="schedule")
    assert (second.released, second.deliveries) == (1, [])
    assert await _surveys(db) == []


async def test_all_cards_archived_is_nobody_to_ask_and_keeps_the_holds(db, world):
    rule = await _send_rule(db, actions_=[SEND, {"kind": "archive_card", "confirm": True}])
    cards = [await _card(db, n, world.user) for n in ("A", "B")]
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.deliveries == [
        {"kind": "survey", "state": "done", "code": "nobody_to_ask", "params": {"cards": 0}}
    ]
    assert result.failed == 0 and "surveys" not in result.counters
    assert await _pending(db) == {str(c.id): True for c in cards}


async def test_nobody_to_ask_is_done_and_closes_the_holds(db, world):
    rule = await _send_rule(db)
    card = await _card(db, "A")
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.deliveries[0]["params"] == {"cards": 1}
    assert (result.deliveries[0]["state"], result.failed) == ("done", 0)
    assert await _surveys(db) == [] and await _pending(db) == {str(card.id): False}


async def test_a_rule_that_repeats_keeps_no_hold_and_asks_again(db, world):
    rule = await _send_rule(db, once=False)
    await _card(db, "A", world.user)
    for _ in range(2):
        await engine.scan(rule, trigger_kind="schedule")
    assert len(await _surveys(db)) == 2 and await _pending(db) == {}


async def test_rolling_back_the_scan_closes_its_survey_and_keeps_the_answers(db, world):
    rule = await _send_rule(db)
    await _card(db, "A", world.user)
    result = await engine.scan(rule, trigger_kind="schedule")
    (response,) = (await db.execute(select(SurveyResponse))).scalars()
    response.status, response.responses = "completed", {"notes": {"new_value": "kept"}}
    await db.flush()
    batch = await db.get(MutationBatch, uuid.UUID(result.batch_ids[0]))
    await rollback_service.execute_rollback(db, batch, world.user.id)
    (survey,) = await _surveys(db)
    await db.refresh(survey)
    await db.refresh(response)
    assert survey.status == "closed"
    assert response.responses == {"notes": {"new_value": "kept"}}


# ── one transaction, on real sessions ────────────────────────────────────


@pytest.fixture
async def real_sessions(test_engine, monkeypatch):
    """The shared ``db`` fixture cannot roll back a write, so this one commits and cleans up."""
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    for module in (gateway, engine, notices, automation_settings, survey_batch):
        monkeypatch.setattr(module, "async_session", sessions)

    async def fake_deliver(recipients, **kwargs):
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake_deliver)
    subjects.invalidate_snapshot()
    try:
        yield sessions
    finally:
        subjects.invalidate_snapshot()
        async with sessions() as cleanup:
            for table in reversed(Base.metadata.sorted_tables):
                await cleanup.execute(delete(table))
            await cleanup.commit()


async def test_the_send_and_the_holds_commit_together(real_sessions, monkeypatch):
    from tests.conftest import create_card_type, create_stakeholder_role_def

    async with real_sessions() as db:
        await create_role(db, key="admin", label="Admin")
        await create_card_type(
            db,
            key="Application",
            label="Application",
            fields_schema=[{"section": "G", "fields": [{"key": "notes", "type": "text"}]}],
        )
        await create_stakeholder_role_def(
            db, card_type_key="Application", key="owner", label="Owner"
        )
        user = await create_user(db, role="admin")
        for name in ("A", "B"):
            await _card(db, name, user)
        rule = await _send_rule(db)
        await db.commit()
    real = repo.settle_holds

    async def boom(*a, **kw):
        raise RuntimeError("crash between the send and the holds")

    monkeypatch.setattr(repo, "settle_holds", boom)
    first = await engine.scan(rule, trigger_kind="schedule")
    async with real_sessions() as db:
        assert first.failed == 1
        assert await db.scalar(select(func.count()).select_from(Survey)) == 0
        assert await db.scalar(select(func.count()).select_from(SurveyResponse)) == 0
        assert await db.scalar(select(func.count()).select_from(Notification)) == 0
        assert list((await _pending(db)).values()) == [True, True]

    monkeypatch.setattr(repo, "settle_holds", real)
    await engine.scan(rule, trigger_kind="schedule")
    async with real_sessions() as db:
        assert await db.scalar(select(func.count()).select_from(Survey)) == 1
        assert list((await _pending(db)).values()) == [False, False]
