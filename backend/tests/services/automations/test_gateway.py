"""The gateway: the one path through which rules read and write core data."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import select

from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.services import notification_service
from app.services.automations import episodes, gateway
from app.services.automations import settings as automation_settings
from app.services.card_read_scope import CardReadScope
from tests.conftest import (
    create_card,
    create_card_type,
    create_role,
    create_stakeholder_role_def,
    create_user,
)

RULE = {"id": "rule-1", "name": "Unowned"}


@pytest.fixture(autouse=True)
def _patch_session(monkeypatch, db):
    @asynccontextmanager
    async def fake_session():
        yield db

    monkeypatch.setattr(gateway, "async_session", fake_session)
    monkeypatch.setattr(automation_settings, "async_session", fake_session)


@pytest.fixture
def delivered(monkeypatch):
    calls: list[dict] = []

    async def fake_deliver(recipients, *, notif_type, actor_id=None, require_card_read=False):
        calls.append(
            {
                "recipients": recipients,
                "notif_type": notif_type,
                "actor_id": actor_id,
                "require_card_read": require_card_read,
            }
        )
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake_deliver)
    return calls


@pytest.fixture
async def env(db):
    await create_card_type(db, key="Application", label="Application")
    await create_card_type(db, key="Organization", label="Organization")
    return {}


async def test_update_card_merges_attributes(db, env):
    card = await create_card(db, attributes={"a": 1, "b": 2})
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_card(
            str(card.id), {"attributes": {"b": 3, "c": 4}}, dry_run=False
        )
    assert out.attributes == {"a": 1, "b": 3, "c": 4}
    assert card.attributes == {"a": 1, "b": 3, "c": 4}


async def test_update_card_none_deletes_key(db, env):
    card = await create_card(db, attributes={"a": 1, "b": 2})
    async with gateway.batch(RULE, label="t"):
        await gateway.update_card(str(card.id), {"attributes": {"a": None}}, dry_run=False)
    assert card.attributes == {"b": 2}


async def test_writes_carry_automation_origin_and_rule(db, env):
    card = await create_card(db, attributes={"a": 1})
    async with gateway.batch(RULE, label="t"):
        await gateway.update_card(str(card.id), {"name": "Renamed"}, dry_run=False)
    events = (
        (await db.execute(select(Event).where(Event.event_type == "card.updated"))).scalars().all()
    )
    assert len(events) == 1
    assert events[0].data["origin"] == "automation"
    assert events[0].data["automation"] == {"rule_id": "rule-1", "rule_name": "Unowned"}
    await db.refresh(card)
    assert card.updated_via == "automation"


async def test_batch_groups_writes_and_has_automation_origin(db, env):
    one = await create_card(db, name="One")
    two = await create_card(db, name="Two")
    async with gateway.batch(RULE, label="nightly") as handle:
        await gateway.update_card(str(one.id), {"name": "One!"}, dry_run=False)
        await gateway.update_card(str(two.id), {"name": "Two!"}, dry_run=False)
    batches = list((await db.execute(select(MutationBatch))).scalars().all())
    assert len(batches) == 1
    assert str(batches[0].id) == handle.id
    assert batches[0].tool_name == "automation"
    assert batches[0].origin == "automation"
    assert batches[0].committed_at is not None
    assert batches[0].summary["rule_id"] == "rule-1"
    assert batches[0].summary["rule_name"] == "Unowned"
    assert batches[0].summary["label"] == "nightly"
    events = (
        (await db.execute(select(Event).where(Event.event_type == "card.updated"))).scalars().all()
    )
    assert {e.batch_id for e in events} == {batches[0].id}


async def test_empty_batch_leaves_no_row(db, env):
    async with gateway.batch(RULE, label="nothing"):
        pass
    assert (await db.execute(select(MutationBatch))).scalars().all() == []


async def test_dry_run_writes_nothing_and_publishes_nothing(db, env):
    card = await create_card(db, name="Same", attributes={"a": 1})
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_card(str(card.id), {"name": "Other"}, dry_run=True)
        await gateway.create_card(type="Application", name="Ghost", dry_run=True)
    assert out.name == "Other"
    await db.refresh(card)
    assert card.name == "Same"
    assert (await db.execute(select(Event))).scalars().all() == []
    assert (await db.execute(select(MutationBatch))).scalars().all() == []


async def test_organization_card_is_refused(db, env):
    card = await create_card(db, card_type="Organization", name="Position")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.update_card(str(card.id), {"name": "Hacked"}, dry_run=False)
    assert caught.value.message
    assert card.name == "Position"


async def test_remove_last_required_holder_is_refused(db, env):
    role = await create_stakeholder_role_def(db, key="owner", label="Owner")
    role.is_required = True
    await db.flush()
    holder = await create_user(db, role="admin")
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=holder.id, role="owner"))
    await db.flush()
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.remove_stakeholder(str(card.id), str(holder.id), "owner")
    assert caught.value.code == "required_stakeholder_last_holder"


async def test_create_todo_is_found_by_fire_key(db, env):
    card = await create_card(db)
    user = await create_user(db, role="admin")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    assert await gateway.find_todo(key) is None
    async with gateway.batch(RULE, label="t"):
        made = await gateway.create_todo(
            description="Fix it",
            card_id=str(card.id),
            assigned_to=str(user.id),
            due_date=None,
            link=f"/cards/{card.id}",
            fire_key=key,
            dry_run=False,
        )
    found = await gateway.find_todo(key)
    assert found is not None
    assert found.id == made.id
    assert found.external_ref == episodes.short_ref(key)


async def test_todo_and_decision_never_store_the_card_id(db, env):
    card = await create_card(db)
    user = await create_user(db, role="admin")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        todo = await gateway.create_todo(
            description="Fix it",
            card_id=str(card.id),
            assigned_to=str(user.id),
            due_date=None,
            link=None,
            fire_key=key,
            dry_run=False,
        )
        decision = await gateway.create_decision(
            title="Decide",
            context=None,
            linked_card_ids=[str(card.id)],
            fire_key=key,
            dry_run=False,
        )
    assert str(card.id) not in (todo.external_ref or "")
    assert key not in (todo.external_ref or "")
    assert str(card.id) not in json.dumps(decision.attributes)
    assert key not in json.dumps(decision.attributes)


async def test_create_risk_has_automation_source(db, env):
    card = await create_card(db)
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    assert await gateway.find_risk_by_source_ref(key) is None
    async with gateway.batch(RULE, label="t"):
        risk = await gateway.create_risk(
            title="Risky", card_ids=[str(card.id)], fire_key=key, dry_run=False
        )
    assert risk.source_type == "automation"
    assert risk.source_ref == episodes.short_ref(key)
    found = await gateway.find_risk_by_source_ref(key)
    assert found is not None and found.id == risk.id
    assert risk.linked_card_ids == (str(card.id),)


async def test_risk_notification_is_deferred(db, env, delivered):
    card = await create_card(db)
    owner = await create_user(db, role="admin")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        await gateway.create_risk(
            title="Risky",
            owner_id=str(owner.id),
            card_ids=[str(card.id)],
            fire_key=key,
            dry_run=False,
        )
    assert (await db.execute(select(Notification))).scalars().all() == []
    assert [c["notif_type"] for c in delivered] == ["risk_assigned"]
    assert delivered[0]["actor_id"] is None
    assert delivered[0]["recipients"][0]["user_id"] == owner.id


async def test_deferred_notifications_are_grouped_by_type_and_check_card_read(delivered):
    await gateway._deliver(
        [
            {"notif_type": "card_updated", "user_id": "u1", "title": "a"},
            {"notif_type": "todo_assigned", "user_id": "u2", "title": "b"},
            {"notif_type": "card_updated", "user_id": "u3", "title": "c"},
        ]
    )
    by_type = {c["notif_type"]: c for c in delivered}
    assert set(by_type) == {"card_updated", "todo_assigned"}
    assert [r["user_id"] for r in by_type["card_updated"]["recipients"]] == ["u1", "u3"]
    assert all("notif_type" not in r for c in delivered for r in c["recipients"])
    assert all(c["require_card_read"] is True and c["actor_id"] is None for c in delivered)


async def test_create_decision_is_a_draft_with_the_key(db, env):
    card = await create_card(db)
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    assert await gateway.find_decision(key) is None
    async with gateway.batch(RULE, label="t"):
        decision = await gateway.create_decision(
            title="Decide",
            context="why",
            linked_card_ids=[str(card.id)],
            fire_key=key,
            dry_run=False,
        )
    assert decision.status == "draft"
    assert decision.attributes == {
        "automation": {"rule_id": "rule-1", "ref": episodes.short_ref(key)}
    }
    found = await gateway.find_decision(key)
    assert found is not None and found.id == decision.id


async def test_search_cards_respects_scope(db, env):
    await create_card_type(db, key="Secret", label="Secret")
    await create_card(db, name="Visible")
    await create_card(db, card_type="Secret", name="Hidden")
    scope = CardReadScope(
        role_key="member",
        wildcard=False,
        base_view=True,
        denied_types=frozenset({"Secret"}),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(),
    )
    assert (await gateway.search_cards("Secret", page=1, page_size=10)).total == 1
    page = await gateway.search_cards("Secret", page=1, page_size=10, scope=scope)
    assert page.total == 0 and page.items == ()
    assert [
        c.name
        for c in (
            await gateway.search_cards("Application", page=1, page_size=10, scope=scope)
        ).items
    ] == ["Visible"]


async def test_search_cards_skips_hidden_types(db, env):
    await create_card_type(db, key="Gone", label="Gone", is_hidden=True)
    await create_card(db, card_type="Gone", name="Ghost")
    page = await gateway.search_cards("Gone", page=1, page_size=10)
    assert page.total == 0 and page.items == ()


async def test_settings_clamp_and_default(db):
    assert (await automation_settings.load()).max_cards_per_scan == 2000
    assert (await automation_settings.save({"max_cards_per_scan": 5})).max_cards_per_scan == 100
    assert (
        await automation_settings.save({"max_cards_per_scan": 10**9})
    ).max_cards_per_scan == 20000
    assert (await automation_settings.load()).max_cards_per_scan == 20000


async def test_fallback_user_must_be_active(db):
    user = await create_user(db, role="admin")
    assert (
        await automation_settings.save({"fallback_user_id": str(user.id)})
    ).fallback_user_id == str(user.id)
    user.is_active = False
    await db.flush()
    with pytest.raises(ValueError):
        await automation_settings.save({"fallback_user_id": str(user.id)})
    with pytest.raises(ValueError):
        await automation_settings.save({"unknown": 1})
    assert (await automation_settings.save({"fallback_user_id": None})).fallback_user_id is None


async def test_a_write_outside_a_batch_is_refused(db, env):
    card = await create_card(db)
    with pytest.raises(RuntimeError):
        await gateway.update_card(str(card.id), {"name": "x"}, dry_run=False)


async def test_get_user_and_reads(db, env):
    role = await create_role(db, key="viewer")  # noqa: F841
    user = await create_user(db, role="viewer", display_name="Ada")
    data = await gateway.get_user(str(user.id))
    assert data is not None and data.display_name == "Ada" and data.is_active
    assert await gateway.get_user("nope") is None
    card = await create_card(db, name="Solo")
    assert (await gateway.get_card(str(card.id))).name == "Solo"
    assert await gateway.get_card("nope") is None
    assert [c.name for c in await gateway.get_cards([str(card.id)])] == ["Solo"]
