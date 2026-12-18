"""Event intake: the filter, the relay on the bus, the bounded queue and the worker."""

from __future__ import annotations

import asyncio
import contextvars
import logging
import uuid

import pytest
from sqlalchemy import select

from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.services.automations import engine, intake
from app.services.automations import repository as repo
from app.services.event_bus import event_bus
from app.services.extensions.events import _deliverable
from app.services.extensions.registry import extension_registry
from tests.conftest import create_card, create_card_type, create_relation
from tests.services.test_extension_events import KEY, load_registry, msg, sub


@pytest.fixture(autouse=True)
def _clean_queue():
    intake._queue.clear()
    intake._overflowing = False
    yield
    intake._queue.clear()
    intake._overflowing = False


async def _stop(*tasks):
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def _until(condition, *, seconds=3.0):
    for _ in range(int(seconds / 0.01)):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


async def _relay_subscriber(before):
    for _ in range(200):
        added = [s for s in event_bus._subscribers if s not in before]
        if added:
            return added[0]
        await asyncio.sleep(0.01)
    raise AssertionError("the relay never subscribed")


# --- accepts -----------------------------------------------------------------


def test_accepts_refuses_automation_origin():
    assert intake.accepts({"event": "card.updated", "data": {"id": "1"}})
    assert not intake.accepts({"event": "card.updated", "data": {"origin": "automation"}})


def test_accepts_refuses_other_prefixes():
    for event in ("card.created", "relation.deleted", "todo.completed"):
        assert intake.accepts({"event": event, "data": {}})
    for event in ("notification.created", "kpi.snapshot", "risk.created", ""):
        assert not intake.accepts({"event": event, "data": {}})


def test_accepts_never_raises():
    assert not intake.accepts({"event": None})
    assert not intake.accepts({"event": "card.updated", "data": "not a dict"})
    assert not intake.accepts({})


def test_event_written_by_an_extension_triggers_rules():
    message = {"event": "card.updated", "data": {"ext": "some-ext", "origin": "ext"}}
    assert intake.accepts(message)


def test_rule_written_event_reaches_extension_subscribers():
    load_registry(grants=["core.events.card"])
    try:
        rule_written = msg(
            "card.updated",
            {"origin": "automation", "automation": {"rule_id": "r", "rule_name": "n"}},
        )
        assert _deliverable(KEY, sub("card."), rule_written)
    finally:
        extension_registry.clear()


# --- the bounded queue ---------------------------------------------------------


def test_queue_drops_oldest_at_5000():
    for n in range(5001):
        intake.enqueue({"event": "card.updated", "data": {"n": n}})
    assert len(intake._queue) == 5000
    assert intake._queue[0]["data"]["n"] == 1
    assert intake._queue[-1]["data"]["n"] == 5000


def test_a_burst_is_logged_once(caplog):
    with caplog.at_level(logging.WARNING, logger="app.services.automations"):
        for n in range(5003):
            intake.enqueue({"event": "card.updated", "data": {"n": n}})
    assert [r.getMessage() for r in caplog.records if "dropping" in r.getMessage()] == [
        "Automation intake queue full: dropping the oldest events"
    ]


# --- the relay -------------------------------------------------------------------


async def test_relay_feeds_the_queue_with_accepted_events_only():
    before = list(event_bus._subscribers)
    task = asyncio.create_task(intake.relay())
    try:
        await _relay_subscriber(before)
        await event_bus.publish("notification.created", {})
        await event_bus.publish("card.updated", {"origin": "automation"})
        await event_bus.publish("card.updated", {"id": "1"})
        await _until(lambda: len(intake._queue) == 1)
        assert intake._queue[0]["data"] == {"id": "1"}
    finally:
        await _stop(task)


async def test_relay_resubscribes_after_drop(caplog):
    before = list(event_bus._subscribers)
    task = asyncio.create_task(intake.relay())
    try:
        first = await _relay_subscriber(before)
        with caplog.at_level(logging.WARNING, logger="app.services.automations"):
            for i in range(first.queue.maxsize + 1):
                await event_bus.publish("card.updated", {"n": i})
            assert first.dropped
            second = await _relay_subscriber(before + [first])
        assert second is not first
        assert not task.done()
        assert any("resubscribing" in r.getMessage() for r in caplog.records)
        intake._queue.clear()
        await event_bus.publish("card.updated", {"after": True})
        await _until(lambda: len(intake._queue) == 1)
        assert intake._queue[0]["data"] == {"after": True}
    finally:
        await _stop(task)


# --- the worker --------------------------------------------------------------------


@pytest.fixture
def handled(monkeypatch):
    calls: list[dict] = []

    async def record(message):
        calls.append(message)

    monkeypatch.setattr(engine, "handle_event", record)
    return calls


async def test_worker_runs_each_message_through_the_engine(handled):
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue({"event": "relation.created", "data": {"n": 1}})
        intake.enqueue({"event": "todo.completed", "data": {"n": 2}})
        await _until(lambda: len(handled) == 2)
        assert [m["data"]["n"] for m in handled] == [1, 2]
    finally:
        await _stop(task)


async def test_worker_gives_each_message_a_fresh_context(monkeypatch):
    marker: contextvars.ContextVar[int] = contextvars.ContextVar("marker", default=0)
    seen: list[int] = []

    async def handler(message):
        seen.append(marker.get())
        marker.set(marker.get() + 1)

    monkeypatch.setattr(engine, "handle_event", handler)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue({"event": "relation.created", "data": {}})
        intake.enqueue({"event": "relation.created", "data": {}})
        await _until(lambda: len(seen) == 2)
        assert seen == [0, 0]
    finally:
        await _stop(task)


async def test_worker_survives_handler_exception(monkeypatch, caplog):
    calls: list[int] = []

    async def handler(message):
        calls.append(message["data"]["n"])
        if message["data"]["n"] == 1:
            raise RuntimeError("boom")

    monkeypatch.setattr(engine, "handle_event", handler)
    task = asyncio.create_task(intake.worker())
    try:
        with caplog.at_level(logging.ERROR, logger="app.services.automations"):
            intake.enqueue({"event": "relation.created", "data": {"n": 1}})
            intake.enqueue({"event": "relation.created", "data": {"n": 2}})
            await _until(lambda: calls == [1, 2])
        assert not task.done()
        assert any("boom" in (r.exc_text or "") for r in caplog.records)
    finally:
        await _stop(task)


def _renamed(card):
    return {
        "event": "card.updated",
        "data": {"id": str(card.id), "changes": {"name": {"old": "Old", "new": "New"}}},
    }


async def test_worker_retries_once_when_change_not_visible(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.3)
    landed = await create_card(db, name="Old")
    never = await create_card(db, name="Old")
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(_renamed(landed))
        await asyncio.sleep(0.1)
        assert handled == []  # the read does not show the rename yet: held back
        landed.name = "New"  # the writer's commit lands during the wait
        await db.flush()
        await _until(lambda: len(handled) == 1)
        await asyncio.sleep(0.4)
        assert [m["data"]["id"] for m in handled] == [str(landed.id)]  # once, not again

        intake.enqueue(_renamed(never))
        await asyncio.sleep(0.8)  # the second read still shows "Old": given up on
        assert len(handled) == 1
    finally:
        await _stop(task)


async def test_a_read_back_ignores_what_the_write_did_not_change(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    # The stored card has a calculated key the event never carried and a newer value for an
    # attribute this write left alone.
    card = await create_card(db, attributes={"notes": "seen", "users": 2, "calc": 9})
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "card.updated",
                "data": {
                    "id": str(card.id),
                    "changes": {
                        "attributes": {
                            "old": {"notes": "a", "users": 1},
                            "new": {"notes": "seen", "users": 1},
                        }
                    },
                },
            }
        )
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_a_changed_attribute_that_is_not_read_back_is_given_up_on(
    db, world, handled, monkeypatch
):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.1)
    card = await create_card(db, attributes={"notes": "old"})
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "card.updated",
                "data": {
                    "id": str(card.id),
                    "changes": {"attributes": {"old": {"notes": "old"}, "new": {"notes": "fresh"}}},
                },
            }
        )
        await asyncio.sleep(0.6)
        assert handled == []
    finally:
        await _stop(task)


MISSING = "00000000-0000-0000-0000-000000000001"


async def test_a_relation_waits_for_an_end_that_is_not_there_yet(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.4)
    present = await create_card(db, name="Here")
    late_id = uuid.uuid4()
    never_id = uuid.uuid4()
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "relation.created",
                "data": {"source_id": str(present.id), "target_id": str(late_id)},
            }
        )
        await asyncio.sleep(0.15)
        assert handled == []  # the end is not committed yet: held back
        db.add(
            Card(
                id=late_id,
                type="Application",
                name="Late",
                status="ACTIVE",
                approval_status="DRAFT",
                data_quality=0.0,
                attributes={},
                lifecycle={},
            )
        )
        await db.flush()  # the writer's commit lands during the wait
        await _until(lambda: len(handled) == 1)
        assert handled[0]["data"]["target_id"] == str(late_id)

        intake.enqueue(
            {
                "event": "relation.created",
                "data": {"source_id": str(present.id), "target_id": str(never_id)},
            }
        )
        await asyncio.sleep(0.9)  # still missing on the second read: given up on
        assert len(handled) == 1
    finally:
        await _stop(task)


async def test_a_relation_to_a_hidden_type_does_not_wait(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    await create_card_type(db, key="Secret", label="Secret", is_hidden=True)
    hidden = await create_card(db, card_type="Secret", name="Hidden")
    present = await create_card(db, name="Here")
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "relation.created",
                "data": {"source_id": str(present.id), "target_id": str(hidden.id)},
            }
        )
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_a_deleted_relation_that_is_gone_does_not_wait(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue({"event": "relation.deleted", "data": {"id": MISSING, "source_id": MISSING}})
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_a_completed_todo_waits_for_its_card(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.2)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue({"event": "todo.completed", "data": {"card_id": MISSING}})
        await asyncio.sleep(0.6)
        assert handled == []
    finally:
        await _stop(task)


async def test_a_completed_todo_without_a_card_is_handled_at_once(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue({"event": "todo.completed", "data": {}})
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_worker_does_not_wait_when_the_change_is_visible(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    card = await create_card(db, name="New")
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "card.updated",
                "data": {"id": str(card.id), "changes": {"name": {"old": "Old", "new": "New"}}},
            }
        )
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_a_created_card_that_stays_missing_is_given_up_on(
    db, world, handled, monkeypatch, caplog
):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.2)
    task = asyncio.create_task(intake.worker())
    try:
        with caplog.at_level(logging.INFO, logger="app.services.automations"):
            intake.enqueue({"event": "card.created", "data": {"id": MISSING}})
            await asyncio.sleep(0.6)
        assert handled == []
        (line,) = [r.getMessage() for r in caplog.records if "gave up" in r.getMessage()]
        assert "card.created" in line and MISSING in line
    finally:
        await _stop(task)


async def test_the_give_up_log_of_a_relation_names_both_ends(
    db, world, handled, monkeypatch, caplog
):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.1)
    present = await create_card(db, name="Here")
    task = asyncio.create_task(intake.worker())
    try:
        with caplog.at_level(logging.INFO, logger="app.services.automations"):
            intake.enqueue(
                {
                    "event": "relation.created",
                    "data": {"source_id": str(present.id), "target_id": MISSING},
                }
            )
            await asyncio.sleep(0.5)
        (line,) = [r.getMessage() for r in caplog.records if "gave up" in r.getMessage()]
        assert str(present.id) in line and MISSING in line
    finally:
        await _stop(task)


async def test_a_dict_field_set_to_null_is_read_back_as_empty(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    card = await create_card(db, lifecycle={})  # PATCH {"lifecycle": null} stores nothing
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "card.updated",
                "data": {
                    "id": str(card.id),
                    "changes": {"lifecycle": {"old": {"active": "2020-01-01"}, "new": None}},
                },
            }
        )
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_a_deleted_relation_waits_while_it_is_still_there(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 0.4)
    source = await create_card(db, name="Source")
    target = await create_card(db, card_type="ITComponent", name="Target")
    going = await create_relation(db, source_id=source.id, target_id=target.id)
    staying = await create_relation(db, source_id=source.id, target_id=target.id)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {
                "event": "relation.deleted",
                "data": {"id": str(going.id), "source_id": str(source.id)},
            }
        )
        await asyncio.sleep(0.15)
        assert handled == []  # the row is still there: the delete has not committed
        await db.delete(going)
        await db.flush()
        await _until(lambda: len(handled) == 1)

        intake.enqueue(
            {
                "event": "relation.deleted",
                "data": {"id": str(staying.id), "source_id": str(source.id)},
            }
        )
        await asyncio.sleep(0.9)  # still there on the second read: given up on
        assert len(handled) == 1
    finally:
        await _stop(task)


async def test_worker_does_not_wait_for_a_deleted_card(db, world, handled, monkeypatch):
    monkeypatch.setattr(intake, "RETRY_DELAY_SECONDS", 5)
    task = asyncio.create_task(intake.worker())
    try:
        intake.enqueue(
            {"event": "card.deleted", "data": {"id": "00000000-0000-0000-0000-000000000001"}}
        )
        await _until(lambda: len(handled) == 1)
    finally:
        await _stop(task)


async def test_own_write_does_not_retrigger(db, world, monkeypatch):
    rule = await repo.insert_rule(
        db,
        data={
            "name": "Stamp",
            "description": "",
            "subject_type": "Application",
            "enabled": True,
            "definition": {
                "trigger": {"kind": "card.updated"},
                "conditions": {"mode": "all", "members": []},
                "actions": [{"kind": "set_field", "field": "notes", "value": "seen"}],
                "options": {"once_per_subject": False, "reconcile": False},
            },
        },
        user_id=None,
    )
    card = await create_card(db, name="Billing")
    calls: list[str] = []
    handled: list[str] = []
    real = engine.handle_event

    async def counting(message):
        calls.append(message["event"])
        await real(message)
        handled.append(message["event"])

    monkeypatch.setattr(engine, "handle_event", counting)
    before = list(event_bus._subscribers)
    relay = asyncio.create_task(intake.relay())
    worker = asyncio.create_task(intake.worker())
    try:
        await _relay_subscriber(before)
        await event_bus.publish("card.updated", {"id": str(card.id), "changes": {}})
        await _until(lambda: len(handled) == 1)  # the rule has written, so its own event is out
        await asyncio.sleep(0.2)  # long enough for that event to come back, were it to retrigger
        assert calls == ["card.updated"]
        await db.refresh(card)
        assert card.attributes["notes"] == "seen"
        runs = (await db.execute(select(AutomationRun))).scalars().all()
        assert [str(r.rule_id) for r in runs] == [str(rule["id"])]
    finally:
        await _stop(relay, worker)
