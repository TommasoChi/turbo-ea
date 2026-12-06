"""Fill-when-empty calculations on card create and update, and the History they leave."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.calculation import Calculation
from app.models.event import Event
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.services import card_write_service as svc
from app.services.card_write_service import WriteActor
from tests.conftest import create_card, create_card_type, create_relation_type, create_user

SCHEMA = [{"section": "Main", "fields": [{"key": "Priority", "label": "P", "type": "text"}]}]


@pytest.fixture
async def env(db):
    await create_card_type(db, key="Initiative", label="Initiative", fields_schema=SCHEMA)
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(
        db, key="init_to_itc", source_type_key="Initiative", target_type_key="ITComponent"
    )
    db.add(
        Calculation(
            name="Default priority",
            formula='"low"',
            target_type_key="Initiative",
            target_field_key="Priority",
            is_active=True,
            execution_order=0,
            only_when_empty=True,
        )
    )
    user = await create_user(db, email="writer@test.com")
    await db.flush()
    return {"actor": WriteActor.from_user(user), "user": user}


def _ordinary(formula):
    return Calculation(
        name="Ordinary",
        formula=formula,
        target_type_key="Initiative",
        target_field_key="Priority",
        is_active=True,
        execution_order=1,
        only_when_empty=False,
    )


async def _updated_event(db, card):
    events = (
        (
            await db.execute(
                select(Event).where(Event.card_id == card.id, Event.event_type == "card.updated")
            )
        )
        .scalars()
        .all()
    )
    assert len(events) == 1
    return events[0].data["changes"]


async def test_create_card_applies_fill_rule(db, env):
    card = await svc.create_card(db, env["actor"], type_key="Initiative", name="I")
    assert card.attributes["Priority"] == "low"


async def test_create_card_keeps_a_value_the_person_gave(db, env):
    card = await svc.create_card(
        db, env["actor"], type_key="Initiative", name="I", attributes={"Priority": "high"}
    )
    assert card.attributes["Priority"] == "high"


async def test_update_card_event_shows_filled_value(db, env):
    card = await create_card(
        db, card_type="Initiative", name="I", attributes={"Priority": "high", "Other": "x"}
    )
    await svc.update_card(db, env["actor"], card, {"attributes": {"Priority": "", "Other": "x"}})
    assert card.attributes["Priority"] == "low"
    changes = await _updated_event(db, card)
    assert changes["attributes"]["old"] == {"Priority": "high", "Other": "x"}
    assert changes["attributes"]["new"] == {"Priority": "low", "Other": "x"}


async def test_update_card_event_gains_attributes_when_only_external_id_changed(db, env):
    card = await create_card(db, card_type="Initiative", name="I", attributes={"Other": "x"})
    await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    changes = await _updated_event(db, card)
    assert changes["attributes"]["old"] == {"Other": "x"}
    assert changes["attributes"]["new"] == {"Other": "x", "Priority": "low"}
    assert changes["external_id"]["new"] == "X-1"


async def test_update_card_dry_run_publishes_no_event(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    await svc.update_card(db, env["actor"], card, {"external_id": "X-1"}, dry_run=True)
    events = (await db.execute(select(Event).where(Event.card_id == card.id))).scalars().all()
    assert events == []


async def test_later_ordinary_calculation_that_clears_the_field_leaves_it_out(db, env):
    db.add(_ordinary("None"))
    card = await create_card(db, card_type="Initiative", name="I")
    assert await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    assert "Priority" not in (card.attributes or {})
    assert "Priority" not in (await _updated_event(db, card))["attributes"]["new"]


async def test_later_ordinary_calculation_wins_in_the_event(db, env):
    db.add(_ordinary('"high"'))
    card = await create_card(db, card_type="Initiative", name="I")
    await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    assert card.attributes["Priority"] == "high"
    assert (await _updated_event(db, card))["attributes"]["new"]["Priority"] == "high"


async def test_rolling_back_the_update_undoes_the_fill_with_it(db, env):
    from app.models.mutation_batch import MutationBatch
    from app.services.event_bus import request_batch_id
    from app.services.rollback_service import execute_rollback

    card = await create_card(db, card_type="Initiative", name="I", attributes={"Other": "x"})
    batch = MutationBatch(tool_name="ext:test", actor_user_id=env["user"].id, dry_run=False)
    db.add(batch)
    await db.flush()
    token = request_batch_id.set(batch.id)
    try:
        await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    finally:
        request_batch_id.reset(token)
    assert card.attributes["Priority"] == "low"
    await execute_rollback(db, batch, env["user"].id)
    await db.refresh(card)
    assert card.attributes == {"Other": "x"}
    assert card.external_id is None


async def test_update_card_fill_does_not_break_approval(db, env):
    card = await create_card(db, card_type="Initiative", name="I", approval_status="APPROVED")
    await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    assert card.attributes["Priority"] == "low"
    assert card.approval_status == "APPROVED"
    assert "approval_status" not in await _updated_event(db, card)


async def test_update_card_notification_lists_only_person_changes(db, env):
    card = await create_card(db, card_type="Initiative", name="I")
    other = await create_user(db, email="watcher@test.com")
    db.add(Stakeholder(card_id=card.id, user_id=other.id, role="owner"))
    await db.flush()
    await svc.update_card(db, env["actor"], card, {"external_id": "X-1"})
    notes = (
        (await db.execute(select(Notification).where(Notification.type == "card_updated")))
        .scalars()
        .all()
    )
    assert [n.data["changes"] for n in notes] == [["external_id"]]


async def test_other_writers_do_not_fill(db, env):
    init = await create_card(db, card_type="Initiative", name="I")
    itc = await create_card(db, card_type="ITComponent", name="C")
    await svc.upsert_relation(
        db, env["actor"], type_key="init_to_itc", source_id=init.id, target_id=itc.id
    )
    assert "Priority" not in (init.attributes or {})


async def test_a_lone_relation_fill_rule_fills_on_a_save_of_another_field(db, monkeypatch):
    from app.models.calculation import Calculation as Calc

    await create_card_type(db, key="Initiative", label="Initiative", fields_schema=SCHEMA)
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(
        db, key="init_to_itc", source_type_key="Initiative", target_type_key="ITComponent"
    )
    db.add(
        Calc(
            name="Only fill",
            formula="len(relations.init_to_itc)",
            target_type_key="Initiative",
            target_field_key="Fed",
            is_active=True,
            execution_order=0,
            only_when_empty=True,
        )
    )
    user = await create_user(db, email="lone@test.com")
    card = await create_card(db, card_type="Initiative", name="I", attributes={"Priority": "x"})
    await svc.update_card(db, WriteActor.from_user(user), card, {"name": "J"})
    assert card.attributes["Fed"] == 0
