"""The gateway: the one path through which rules read and write core data."""

from __future__ import annotations

import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.architecture_decision import ArchitectureDecision
from app.models.card_type import CardType
from app.models.event import Event
from app.models.mutation_batch import MutationBatch
from app.models.notification import Notification
from app.models.relation import Relation
from app.models.risk import Risk
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.models.todo import Todo
from app.services import (
    adr_service,
    card_write_service,
    eol_service,
    notification_service,
    risk_service,
)
from app.services import decision_standing as ds
from app.services.automations import episodes, gateway
from app.services.automations import settings as automation_settings
from app.services.card_read_scope import CardReadScope
from app.services.extensions.license import Entitlement, LicenseDocument
from app.services.extensions.registry import ExtensionInfo, extension_registry
from tests.conftest import (
    create_card,
    create_card_type,
    create_relation,
    create_relation_type,
    create_role,
    create_stakeholder_role_def,
    create_tag,
    create_tag_group,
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


async def test_batch_writes_counts_real_writes_and_is_zero_outside_a_batch(db, env):
    card = await create_card(db, name="One")
    assert gateway.batch_writes() == 0
    async with gateway.batch(RULE, label="t"):
        assert gateway.batch_writes() == 0
        await gateway.update_card(str(card.id), {"name": "One!"}, dry_run=False)
        assert gateway.batch_writes() == 1
        await gateway.update_card(str(card.id), {"name": "One!"}, dry_run=False)
        assert gateway.batch_writes() == 1
    assert gateway.batch_writes() == 0


async def test_empty_batch_leaves_no_row(db, env):
    async with gateway.batch(RULE, label="nothing"):
        pass
    assert (await db.execute(select(MutationBatch))).scalars().all() == []


@pytest.fixture
def live_fanout(monkeypatch):
    """What left the process: every message handed to live subscribers."""
    from app.services.event_bus import event_bus

    sent: list[dict] = []
    monkeypatch.setattr(event_bus, "fanout", sent.append)
    return sent


async def _dry_run_everything(db, sent):
    card = await create_card(db, name="Same", attributes={"a": 1})
    other = await create_card(db, name="Other")
    user = await create_user(db, role="admin")
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    group = await create_tag_group(db, name="Env", mode="multi")
    tag = await create_tag(db, group=group, name="one")
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(db, key="app_to_itc")
    itc = await create_card(db, card_type="ITComponent", name="Server")
    held = await create_card(db, name="Held")
    db.add(Stakeholder(card_id=held.id, user_id=user.id, role="owner"))
    await db.flush()
    _, risk = await _risk(db)
    cid, uid = str(card.id), str(user.id)
    other_id, tag_id, itc_id, held_id = str(other.id), str(tag.id), str(itc.id), str(held.id)
    key = episodes.fire_key("rule-9", cid, "abc")
    batches_before = len(await _batches(db))
    events_before = len(await _events(db))
    sent.clear()
    async with gateway.batch(RULE, label="t"):
        await gateway.update_card(cid, {"name": "Changed"}, dry_run=True)
        await gateway.create_card(type="Application", name="Ghost", dry_run=True)
        await gateway.archive_card(other_id, cascade_children=False, dry_run=True)
        await gateway.set_card_tags(cid, [tag_id], "add", dry_run=True)
        await gateway.upsert_relation(
            type="app_to_itc", source_id=cid, target_id=itc_id, dry_run=True
        )
        await gateway.assign_stakeholder(cid, uid, "owner", dry_run=True)
        await gateway.remove_stakeholder(held_id, uid, "owner", dry_run=True)
        await gateway.create_todo(
            description="x",
            card_id=cid,
            assigned_to=uid,
            due_date=None,
            link=None,
            fire_key=key,
            dry_run=True,
        )
        await gateway.create_risk(
            title="x", card_ids=[cid], owner_id=uid, fire_key=key, dry_run=True
        )
        await gateway.update_risk(risk.id, title="Y", owner_id=uid, dry_run=True)
        await gateway.create_decision(
            title="x", context=None, linked_card_ids=[cid], fire_key=key, dry_run=True
        )
    return card, batches_before, events_before


async def test_dry_runs_write_nothing_and_nothing_leaves_the_process(
    db, env, live_fanout, delivered
):
    card, batches_before, events_before = await _dry_run_everything(db, live_fanout)
    await db.refresh(card)
    assert card.name == "Same"
    assert live_fanout == []
    assert delivered == []
    assert len(await _batches(db)) == batches_before
    assert len(await _events(db)) == events_before
    assert (await db.execute(select(Todo))).scalars().all() == []
    assert (await db.execute(select(ArchitectureDecision))).scalars().all() == []
    assert len((await db.execute(select(Stakeholder))).scalars().all()) == 1


async def test_the_fanout_seam_sees_a_dry_run_that_publishes(db, env, live_fanout, monkeypatch):
    """Control for the test above: were a dry run to publish, it would fail."""
    real = adr_service.create_decision

    async def publishing(*args, **kwargs):
        return await real(*args, **{**kwargs, "publish": True})

    monkeypatch.setattr(adr_service, "create_decision", publishing)
    card = await create_card(db, name="Same")
    key = episodes.fire_key("rule-9", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        await gateway.create_decision(
            title="x", context=None, linked_card_ids=[str(card.id)], fire_key=key, dry_run=True
        )
    assert [m["event"] for m in live_fanout] == ["adr.created"]


async def test_organization_card_is_refused(db, env):
    card = await create_card(db, card_type="Organization", name="Position")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.update_card(str(card.id), {"name": "Hacked"}, dry_run=False)
    assert caught.value.code == "http_403"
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
            await gateway.remove_stakeholder(str(card.id), str(holder.id), "owner", dry_run=False)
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


# ── Helpers for the direct tests ─────────────────────────────────────────

NOW = datetime.now(UTC)
TODAY = NOW.date()


async def _events(db, prefix: str = "") -> list[Event]:
    rows = (await db.execute(select(Event))).scalars().all()
    return [e for e in rows if e.event_type.startswith(prefix)]


async def _batches(db) -> list[MutationBatch]:
    return list((await db.execute(select(MutationBatch))).scalars().all())


@pytest.fixture
async def app_and_itc(db, env):
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(db, key="app_to_itc")
    app = await create_card(db, name="App")
    itc = await create_card(db, card_type="ITComponent", name="Server")
    return app, itc


@pytest.fixture
def _registry_cleanup():
    extension_registry.clear()
    yield
    extension_registry.clear()


# ── archive_card ─────────────────────────────────────────────────────────


async def test_archive_card_archives_with_origin_and_rule(db, env):
    card = await create_card(db, name="Old")
    async with gateway.batch(RULE, label="t"):
        assert (
            await gateway.archive_card(str(card.id), cascade_children=False, dry_run=False) is None
        )
    await db.refresh(card)
    assert card.status == "ARCHIVED"
    archived = await _events(db, "card.archived")
    assert len(archived) == 1
    assert archived[0].data["origin"] == "automation"
    assert archived[0].data["automation"] == {"rule_id": "rule-1", "rule_name": "Unowned"}


async def test_archive_card_with_children_needs_cascade(db, env):
    parent = await create_card(db, name="Parent")
    child = await create_card(db, name="Child", parent_id=parent.id)
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.archive_card(str(parent.id), cascade_children=False, dry_run=False)
        assert caught.value.code == "has_children"
        await db.refresh(parent)
        assert parent.status == "ACTIVE"
        await gateway.archive_card(str(parent.id), cascade_children=True, dry_run=False)
    await db.refresh(parent)
    await db.refresh(child)
    assert (parent.status, child.status) == ("ARCHIVED", "ARCHIVED")


async def test_archive_card_dry_run_checks_and_writes_nothing(db, env):
    parent = await create_card(db, name="Parent")
    await create_card(db, name="Child", parent_id=parent.id)
    lone = await create_card(db, name="Lone")
    lone_id, parent_id = str(lone.id), str(parent.id)
    async with gateway.batch(RULE, label="t"):
        await gateway.archive_card(lone_id, cascade_children=False, dry_run=True)
        with pytest.raises(gateway.Refused):
            await gateway.archive_card(parent_id, cascade_children=False, dry_run=True)
    await db.refresh(lone)
    assert lone.status == "ACTIVE"
    assert await _events(db) == []
    assert await _batches(db) == []


async def test_archive_card_refusals(db, env):
    gone = await create_card(db, name="Gone", status="ARCHIVED")
    org = await create_card(db, card_type="Organization", name="Position")
    async with gateway.batch(RULE, label="t"):
        for target, code in ((gone, "already_archived"), (org, "http_403")):
            with pytest.raises(gateway.Refused) as caught:
                await gateway.archive_card(str(target.id), cascade_children=False, dry_run=False)
            assert caught.value.code == code
        with pytest.raises(gateway.Refused) as missing:
            await gateway.archive_card(str(uuid.uuid4()), cascade_children=False, dry_run=False)
        assert missing.value.code == "not_found"
        with pytest.raises(gateway.Refused) as malformed:
            await gateway.archive_card("nope", cascade_children=False, dry_run=False)
        assert malformed.value.code == "invalid_id"
    assert org.status == "ACTIVE"


# ── set_card_tags ────────────────────────────────────────────────────────


@pytest.fixture
async def tagged(db, env):
    group = await create_tag_group(db, name="Env", mode="multi")
    card = await create_card(db, name="Tagged")
    one = await create_tag(db, group=group, name="one", cards=[card])
    two = await create_tag(db, group=group, name="two")
    three = await create_tag(db, group=group, name="three")
    return card, one, two, three


async def test_set_card_tags_add_remove_replace(db, tagged):
    card, one, two, three = tagged
    cid = str(card.id)
    async with gateway.batch(RULE, label="t"):
        added = await gateway.set_card_tags(cid, [str(two.id)], "add", dry_run=False)
        assert set(added) == {str(one.id), str(two.id)}
        removed = await gateway.set_card_tags(cid, [str(one.id)], "remove", dry_run=False)
        assert removed == [str(two.id)]
        replaced = await gateway.set_card_tags(cid, [str(three.id)], "replace", dry_run=False)
        assert replaced == [str(three.id)]
    assert await gateway.get_card_tags(cid) == [str(three.id)]
    tag_events = await _events(db, "tag.")
    assert {e.data["origin"] for e in tag_events} == {"automation"}
    # add two (1) + remove one (1) + replace two with three (remove + add = 2)
    assert len(tag_events) == 4


async def test_set_card_tags_unchanged_set_writes_nothing(db, tagged):
    card, one, _, _ = tagged
    async with gateway.batch(RULE, label="t"):
        await gateway.set_card_tags(str(card.id), [str(one.id)], "add", dry_run=False)
    assert await _batches(db) == []
    assert await _events(db, "tag.") == []


async def test_set_card_tags_dry_run_writes_nothing(db, tagged):
    card, one, _, three = tagged
    cid, one_id, three_id = str(card.id), str(one.id), str(three.id)
    async with gateway.batch(RULE, label="t"):
        await gateway.set_card_tags(cid, [three_id], "replace", dry_run=True)
    assert await gateway.get_card_tags(cid) == [one_id]
    assert await _events(db, "tag.") == []
    assert await _batches(db) == []


async def test_set_card_tags_refusals(db, tagged):
    card, _, _, _ = tagged
    archived = await create_card(db, name="Gone", status="ARCHIVED")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as bad_mode:
            await gateway.set_card_tags(str(card.id), [], "toggle", dry_run=False)
        assert bad_mode.value.code == "invalid"
        with pytest.raises(gateway.Refused) as unknown_tag:
            await gateway.set_card_tags(str(card.id), [str(uuid.uuid4())], "add", dry_run=False)
        assert unknown_tag.value.code == "invalid"
        with pytest.raises(gateway.Refused) as is_archived:
            await gateway.set_card_tags(str(archived.id), [], "add", dry_run=False)
        assert is_archived.value.code == "archived"


# ── upsert_relation ──────────────────────────────────────────────────────


async def test_upsert_relation_creates_and_is_idempotent(db, app_and_itc):
    app, itc = app_and_itc
    kwargs = {"type": "app_to_itc", "source_id": str(app.id), "target_id": str(itc.id)}
    async with gateway.batch(RULE, label="t"):
        first = await gateway.upsert_relation(**kwargs, description="runs on", dry_run=False)
        second = await gateway.upsert_relation(**kwargs, description="runs on", dry_run=False)
    assert first.id == second.id
    assert (first.type, first.source_id, first.target_id) == (
        "app_to_itc",
        str(app.id),
        str(itc.id),
    )
    assert first.description == "runs on"
    rows = (await db.execute(select(Relation))).scalars().all()
    assert len(rows) == 1
    created = await _events(db, "relation.created")
    assert len(created) == 2  # one per end card; the second call added none
    assert created[0].data["origin"] == "automation"
    assert created[0].data["automation"]["rule_id"] == "rule-1"
    # The second call changed nothing: it is not a write.
    batches = await _batches(db)
    assert batches[0].summary["writes"] == 1


async def test_upsert_relation_updates_changed_fields(db, app_and_itc):
    app, itc = app_and_itc
    kwargs = {"type": "app_to_itc", "source_id": str(app.id), "target_id": str(itc.id)}
    async with gateway.batch(RULE, label="t"):
        await gateway.upsert_relation(**kwargs, description="a", dry_run=False)
        out = await gateway.upsert_relation(**kwargs, description="b", dry_run=False)
    assert out.description == "b"
    assert (await _batches(db))[0].summary["writes"] == 2


async def test_upsert_relation_stores_a_swapped_pair_in_the_type_direction(db, app_and_itc):
    app, itc = app_and_itc
    async with gateway.batch(RULE, label="t"):
        out = await gateway.upsert_relation(
            type="app_to_itc", source_id=str(itc.id), target_id=str(app.id), dry_run=False
        )
    assert (out.source_id, out.target_id) == (str(app.id), str(itc.id))
    row = (await db.execute(select(Relation))).scalar_one()
    assert (row.source_id, row.target_id) == (app.id, itc.id)


async def test_upsert_relation_dry_run_writes_nothing(db, app_and_itc):
    app, itc = app_and_itc
    async with gateway.batch(RULE, label="t"):
        out = await gateway.upsert_relation(
            type="app_to_itc", source_id=str(app.id), target_id=str(itc.id), dry_run=True
        )
    assert out.type == "app_to_itc"
    assert (await db.execute(select(Relation))).scalars().all() == []
    assert await _events(db) == []
    assert await _batches(db) == []


async def test_upsert_relation_refusals(db, app_and_itc):
    app, itc = app_and_itc
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as missing:
            await gateway.upsert_relation(
                type="app_to_itc",
                source_id=str(app.id),
                target_id=str(uuid.uuid4()),
                dry_run=False,
            )
        assert missing.value.code == "not_found"
        with pytest.raises(gateway.Refused) as bad_lifecycle:
            await gateway.upsert_relation(
                type="app_to_itc",
                source_id=str(app.id),
                target_id=str(itc.id),
                lifecycle={"nonsense": "2030-01-01"},
                dry_run=False,
            )
        assert bad_lifecycle.value.code == "invalid_lifecycle"
        with pytest.raises(gateway.Refused) as unknown:
            await gateway.upsert_relation(
                type="no_such_type", source_id=str(app.id), target_id=str(itc.id), dry_run=False
            )
        assert unknown.value.code == "unknown_relation_type"
        with pytest.raises(gateway.Refused) as wrong_ends:
            await gateway.upsert_relation(
                type="app_to_itc", source_id=str(app.id), target_id=str(app.id), dry_run=False
            )
        assert wrong_ends.value.code == "invalid_relation_endpoints"


# ── update_risk ──────────────────────────────────────────────────────────


async def _risk(db):
    card = await create_card(db, name="Subject")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="raise"):
        risk = await gateway.create_risk(
            title="Old",
            description="old text",
            card_ids=[str(card.id)],
            fire_key=key,
            dry_run=False,
        )
    return card, risk


async def test_update_risk_changes_every_field_and_never_the_status(db, env, delivered):
    card, risk = await _risk(db)
    owner = await create_user(db, role="admin")
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(
            risk.id,
            title="New",
            description="new text",
            owner_id=str(owner.id),
            target_resolution_date="2031-02-03",
            dry_run=False,
        )
        with pytest.raises(TypeError):
            await gateway.update_risk(risk.id, status="closed", dry_run=False)  # type: ignore[call-arg]
    assert (out.title, out.description) == ("New", "new text")
    assert out.owner_id == str(owner.id)
    assert out.target_resolution_date == "2031-02-03"
    assert set(out.linked_card_ids) == {str(card.id)}
    assert out.status == "identified"
    stored = (await db.execute(select(Risk).where(Risk.id == uuid.UUID(risk.id)))).scalar_one()
    assert stored.status == "identified"
    assert [c["notif_type"] for c in delivered] == ["risk_assigned"]


async def test_update_risk_locks_the_risk_row_before_it_reads_it(db, env):
    from sqlalchemy import event as sa_event

    _, risk = await _risk(db)
    statements: list[str] = []
    bind = db.sync_session.get_bind()

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    sa_event.listen(bind, "before_cursor_execute", record)
    try:
        async with gateway.batch(RULE, label="t"):
            await gateway.update_risk(risk.id, title="Renamed", dry_run=False)
    finally:
        sa_event.remove(bind, "before_cursor_execute", record)
    reads = [q for q in statements if "FROM risks" in q and q.lstrip().startswith("SELECT")]
    assert reads and reads[0].rstrip().endswith("FOR UPDATE")


async def test_update_risk_leaves_unspecified_fields(db, env):
    _, risk = await _risk(db)
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(risk.id, title="  Renamed  ", dry_run=False)
    assert out.title == "Renamed"
    assert out.description == "old text"
    assert out.owner_id is None


async def test_update_risk_dry_run_previews_the_change_and_writes_nothing(db, env, delivered):
    card, risk = await _risk(db)
    owner = await create_user(db, role="admin")
    before = len(await _batches(db))
    risk_events = len(await _events(db, "risk."))
    card_id, owner_id = str(card.id), str(owner.id)
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(risk.id, title="New", owner_id=owner_id, dry_run=True)
    assert (out.title, out.owner_id) == ("New", owner_id)
    assert set(out.linked_card_ids) == {card_id}
    assert out.status == "identified"
    stored = (await db.execute(select(Risk).where(Risk.id == uuid.UUID(risk.id)))).scalar_one()
    assert (stored.title, stored.owner_id) == ("Old", None)
    assert len(await _batches(db)) == before
    assert delivered == []
    assert len(await _events(db, "risk.")) == risk_events


async def test_update_risk_refusals(db, env):
    _, risk = await _risk(db)
    manual = await risk_service.create_risk(db, title="By hand", actor_id=None)
    owner = await create_user(db, role="admin")
    owner.is_active = False
    await db.flush()
    async with gateway.batch(RULE, label="t"):
        for args, kwargs, code in (
            ((str(uuid.uuid4()),), {"title": "x"}, "not_found"),
            ((str(manual.id),), {"title": "x"}, "not_automation_risk"),
            ((risk.id,), {"title": "  "}, "invalid"),
            ((risk.id,), {"owner_id": str(owner.id)}, "inactive_user"),
            ((risk.id,), {"owner_id": str(uuid.uuid4())}, "not_found"),
            ((risk.id,), {"target_resolution_date": "soon"}, "invalid_date"),
            (("nope",), {}, "invalid_id"),
        ):
            with pytest.raises(gateway.Refused) as caught:
                await gateway.update_risk(*args, **kwargs, dry_run=False)
            assert caught.value.code == code


async def test_create_risk_refusals(db, env):
    card = await create_card(db, name="Gone", status="ARCHIVED")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        for kwargs, code in (
            ({"title": " "}, "invalid"),
            ({"title": "x" * 501}, "invalid"),
            ({"title": "ok", "category": "nope"}, "invalid"),
            ({"title": "ok", "probability": "nope"}, "invalid"),
            ({"title": "ok", "impact": "nope"}, "invalid"),
            ({"title": "ok", "target_resolution_date": "soon"}, "invalid_date"),
            ({"title": "ok", "card_ids": [str(card.id)]}, "archived"),
        ):
            with pytest.raises(gateway.Refused) as caught:
                await gateway.create_risk(**kwargs, fire_key=key, dry_run=False)
            assert caught.value.code == code


# ── Dry-run previews ─────────────────────────────────────────────────────


async def _nothing_written(db):
    assert (await db.execute(select(Todo))).scalars().all() == []
    assert (await db.execute(select(Risk))).scalars().all() == []
    assert (await db.execute(select(ArchitectureDecision))).scalars().all() == []
    assert (await db.execute(select(Stakeholder))).scalars().all() == []
    assert await _events(db) == []
    assert await _batches(db) == []


async def test_dry_run_previews_return_what_they_would_create(db, env, delivered):
    card = await create_card(db, name="Subject")
    user = await create_user(db, role="admin")
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    ref = episodes.short_ref(key)
    cid, uid = str(card.id), str(user.id)
    async with gateway.batch(RULE, label="t"):
        todo = await gateway.create_todo(
            description="Fix it",
            card_id=cid,
            assigned_to=uid,
            due_date="2031-01-01",
            link=f"/cards/{cid}",
            fire_key=key,
            dry_run=True,
        )
        risk = await gateway.create_risk(title="Risky", card_ids=[cid], fire_key=key, dry_run=True)
        decision = await gateway.create_decision(
            title="Decide", context="why", linked_card_ids=[cid], fire_key=key, dry_run=True
        )
        holder = await gateway.assign_stakeholder(cid, uid, "owner", dry_run=True)
    assert todo == gateway.TodoData(
        "", cid, "Fix it", "open", uid, "2031-01-01", f"/cards/{cid}", ref
    )
    assert risk == gateway.RiskData(
        "",
        "",
        "Risky",
        "",
        "operational",
        "identified",
        "automation",
        ref,
        "medium",
        "medium",
        risk_service.derive_level("medium", "medium"),
        None,
        None,
        (cid,),
    )
    assert decision == gateway.DecisionData(
        "", "", "Decide", "draft", 1, (cid,), {"automation": {"rule_id": "rule-1", "ref": ref}}
    )
    assert holder == gateway.StakeholderData(cid, uid, "owner")
    await _nothing_written(db)
    assert delivered == []


async def test_dry_run_preview_still_checks_the_cheap_inputs(db, env):
    key = episodes.fire_key("rule-1", "c", "abc")
    one, two = str(uuid.uuid4()), str(uuid.uuid4())
    todo = {
        "description": "x",
        "card_id": "nope",
        "assigned_to": None,
        "due_date": None,
        "link": None,
    }
    async with gateway.batch(RULE, label="t"):
        assert await _code(gateway.create_risk(title="", fire_key=key, dry_run=True)) == "invalid"
        decision = gateway.create_decision(
            title="", context=None, linked_card_ids=[], fire_key=key, dry_run=True
        )
        assert await _code(decision) == "invalid"
        assert await _code(gateway.assign_stakeholder(one, two, " ", dry_run=True)) == "invalid"
        todo_call = gateway.create_todo(**todo, fire_key=key, dry_run=True)
        assert await _code(todo_call) == "invalid_id"


# ── Stakeholders ─────────────────────────────────────────────────────────


async def test_assign_stakeholder_is_idempotent_and_stamped(db, env):
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    user = await create_user(db, role="admin")
    card = await create_card(db)
    async with gateway.batch(RULE, label="t"):
        first = await gateway.assign_stakeholder(str(card.id), str(user.id), "owner", dry_run=False)
        again = await gateway.assign_stakeholder(str(card.id), str(user.id), "owner", dry_run=False)
    assert first == again == gateway.StakeholderData(str(card.id), str(user.id), "owner")
    assert len((await db.execute(select(Stakeholder))).scalars().all()) == 1
    added = await _events(db, "stakeholder.added")
    assert len(added) == 1 and added[0].data["origin"] == "automation"
    assert (await _batches(db))[0].summary["writes"] == 1


async def test_assign_stakeholder_refusals(db, env):
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    await create_stakeholder_role_def(db, card_type_key="Organization", key="owner", label="Owner")
    user = await create_user(db, role="admin")
    gone = await create_user(db, role="admin")
    gone.is_active = False
    card = await create_card(db)
    org = await create_card(db, card_type="Organization", name="Position")
    async with gateway.batch(RULE, label="t"):
        for card_id, user_id, role, code in (
            (card.id, user.id, "nonsense", "invalid"),
            (card.id, gone.id, "owner", "inactive_user"),
            (card.id, uuid.uuid4(), "owner", "not_found"),
            (uuid.uuid4(), user.id, "owner", "not_found"),
            (org.id, user.id, "owner", "http_403"),
        ):
            with pytest.raises(gateway.Refused) as caught:
                await gateway.assign_stakeholder(str(card_id), str(user_id), role, dry_run=False)
            assert caught.value.code == code
        with pytest.raises(gateway.Refused) as blank:
            await gateway.assign_stakeholder(str(card.id), str(user.id), "  ", dry_run=False)
        assert blank.value.code == "invalid"
    assert (await db.execute(select(Stakeholder))).scalars().all() == []


async def test_remove_stakeholder_removes_reports_absence_and_previews(db, env):
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    user = await create_user(db, role="admin")
    card = await create_card(db)
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role="owner"))
    await db.flush()
    args = (str(card.id), str(user.id), "owner")
    async with gateway.batch(RULE, label="t"):
        assert await gateway.remove_stakeholder(*args, dry_run=True) is True
        assert len((await db.execute(select(Stakeholder))).scalars().all()) == 1
        assert await gateway.remove_stakeholder(*args, dry_run=False) is True
        assert await gateway.remove_stakeholder(*args, dry_run=False) is False
        assert await gateway.remove_stakeholder(*args, dry_run=True) is False
    assert (await db.execute(select(Stakeholder))).scalars().all() == []
    removed = await _events(db, "stakeholder.removed")
    assert len(removed) == 1 and removed[0].data["automation"]["rule_id"] == "rule-1"


# ── Refusals from the write path, and what is NOT a refusal ──────────────


async def test_validation_error_arrives_as_refused(db):
    await create_card_type(
        db,
        key="Application",
        label="Application",
        fields_schema=[
            {
                "section": "Main",
                "fields": [
                    {
                        "key": "criticality",
                        "label": "Criticality",
                        "type": "single_select",
                        "options": [{"key": "high", "label": "High"}],
                    }
                ],
            }
        ],
    )
    card = await create_card(db, attributes={"criticality": "high"})
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.update_card(
                str(card.id), {"attributes": {"criticality": "nope"}}, dry_run=False
            )
    assert caught.value.message
    assert card.attributes == {"criticality": "high"}


async def test_a_ppm_timeline_date_refusal_arrives_as_refused(db):
    await create_card_type(db, key="Initiative", label="Initiative")
    card = await create_card(db, card_type="Initiative", name="Programme")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.update_card(
                str(card.id),
                {"attributes": {"actualStart": "2026-05-01", "actualEnd": "2026-04-01"}},
                dry_run=False,
            )
    assert caught.value.code == "http_422"
    assert "Actual End" in caught.value.message


async def test_a_locked_lifecycle_phase_arrives_as_refused(db, env, _registry_cleanup):
    key = "maintainer"
    extension_registry.load_installed(
        [
            ExtensionInfo(
                key=key,
                name="Maintainer",
                version="1.0.0",
                status="installed",
                enabled=True,
                manifest={"grants": ["core.cards.write", "core.cards.maintain_lifecycle"]},
            )
        ]
    )
    extension_registry.set_license(
        LicenseDocument(
            licensee="ACME",
            customer_id="cus_1",
            issued_at=NOW - timedelta(days=1),
            grace_days=30,
            entitlements=[Entitlement(extension_key=key, expires_at=None)],
        )
    )
    card = await create_card(
        db,
        lifecycle={"endOfLife": "2030-01-01"},
        lifecycle_maintained={"ext": key, "phases": ["endOfLife"]},
    )
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.update_card(
                str(card.id), {"lifecycle": {"endOfLife": "2031-01-01"}}, dry_run=False
            )
    assert caught.value.code == "lifecycle_maintained"
    assert card.lifecycle == {"endOfLife": "2030-01-01"}


async def test_update_card_refuses_unwritable_fields_and_unknown_cards(db, env):
    card = await create_card(db)
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as field:
            await gateway.update_card(str(card.id), {"status": "ARCHIVED"}, dry_run=False)
        assert field.value.code == "field_not_writable"
        with pytest.raises(gateway.Refused) as missing:
            await gateway.update_card(str(uuid.uuid4()), {"name": "x"}, dry_run=False)
        assert missing.value.code == "not_found"
        with pytest.raises(gateway.Refused) as shape:
            await gateway.update_card(str(card.id), {"attributes": ["a"]}, dry_run=False)
        assert shape.value.code == "invalid"
        with pytest.raises(gateway.Refused) as parent:
            await gateway.update_card(str(card.id), {"parent_id": "nope"}, dry_run=False)
        assert parent.value.code == "invalid_id"


async def test_an_unexpected_exception_is_not_turned_into_refused(db, env, monkeypatch):
    card = await create_card(db)

    async def boom(*args, **kwargs):
        raise KeyError("a bug, not a refusal")

    monkeypatch.setattr(card_write_service, "update_card", boom)
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(KeyError):
            await gateway.update_card(str(card.id), {"name": "x"}, dry_run=False)


async def test_update_card_clears_the_parent_with_an_empty_value(db, env):
    parent = await create_card(db, name="Parent")
    child = await create_card(db, name="Child", parent_id=parent.id)
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_card(str(child.id), {"parent_id": ""}, dry_run=False)
    assert out.parent_id is None


# ── Writes outside a batch, and the batch itself ─────────────────────────


@pytest.mark.parametrize(
    "name",
    [
        "create_card",
        "archive_card",
        "upsert_relation",
        "set_card_tags",
        "assign_stakeholder",
        "remove_stakeholder",
        "create_todo",
        "create_risk",
        "update_risk",
        "create_decision",
    ],
)
async def test_every_write_outside_a_batch_raises_runtime_error(db, env, name):
    one, two = str(uuid.uuid4()), str(uuid.uuid4())
    key = episodes.fire_key("rule-1", one, "abc")
    calls = {
        "create_card": lambda: gateway.create_card(type="Application", name="x", dry_run=False),
        "archive_card": lambda: gateway.archive_card(one, cascade_children=False, dry_run=False),
        "upsert_relation": lambda: gateway.upsert_relation(
            type="t", source_id=one, target_id=two, dry_run=False
        ),
        "set_card_tags": lambda: gateway.set_card_tags(one, [two], "add", dry_run=False),
        "assign_stakeholder": lambda: gateway.assign_stakeholder(one, two, "owner", dry_run=False),
        "remove_stakeholder": lambda: gateway.remove_stakeholder(one, two, "owner", dry_run=False),
        "create_todo": lambda: gateway.create_todo(
            description="x",
            card_id=one,
            assigned_to=None,
            due_date=None,
            link=None,
            fire_key=key,
            dry_run=False,
        ),
        "create_risk": lambda: gateway.create_risk(title="x", fire_key=key, dry_run=False),
        "update_risk": lambda: gateway.update_risk(one, title="x", dry_run=False),
        "create_decision": lambda: gateway.create_decision(
            title="x", context=None, linked_card_ids=[], fire_key=key, dry_run=False
        ),
    }
    with pytest.raises(RuntimeError):
        await calls[name]()
    assert await _batches(db) == []


async def test_batches_cannot_nest(db, env):
    async with gateway.batch(RULE, label="outer"):
        with pytest.raises(RuntimeError):
            async with gateway.batch(RULE, label="inner"):
                pass


async def test_a_failed_run_keeps_the_writes_it_made_in_a_committed_batch(db, env):
    card = await create_card(db, name="Before")
    with pytest.raises(ValueError):
        async with gateway.batch(RULE, label="t"):
            await gateway.update_card(str(card.id), {"name": "After"}, dry_run=False)
            raise ValueError("the rule failed afterwards")
    rows = await _batches(db)
    assert len(rows) == 1
    assert rows[0].committed_at is not None
    assert rows[0].summary["writes"] == 1
    assert card.name == "After"


async def test_the_batch_context_is_reset_afterwards(db, env):
    from app.services.event_bus import request_automation, request_batch_id, request_origin

    async with gateway.batch(RULE, label="t"):
        assert request_origin.get() == "automation"
        assert request_automation.get() == {"rule_id": "rule-1", "rule_name": "Unowned"}
        assert request_batch_id.get() is not None
    assert request_origin.get() is None
    assert request_automation.get() is None
    assert request_batch_id.get() is None


# ── Reads ────────────────────────────────────────────────────────────────


async def test_get_cards_include_archived_and_unknown_ids(db, env):
    live = await create_card(db, name="Live")
    old = await create_card(db, name="Old", status="ARCHIVED")
    ids = [str(live.id), str(old.id), str(uuid.uuid4()), "nope"]
    assert [c.name for c in await gateway.get_cards(ids)] == ["Live"]
    assert [c.name for c in await gateway.get_cards(ids, include_archived=True)] == ["Live", "Old"]
    assert await gateway.get_cards([]) == []
    assert await gateway.get_cards(["nope"]) == []


async def test_get_cards_leaves_out_hidden_types(db, env):
    await create_card_type(db, key="Gone", label="Gone", is_hidden=True)
    ghost = await create_card(db, card_type="Gone", name="Ghost")
    assert await gateway.get_cards([str(ghost.id)]) == []


async def test_get_card_returns_the_wire_shape(db, env):
    card = await create_card(
        db, name="Shape", attributes={"a": 1}, lifecycle={"active": "2020-01-01"}, alias="sh"
    )
    out = await gateway.get_card(str(card.id))
    assert out is not None
    assert (out.type, out.name, out.alias, out.status) == ("Application", "Shape", "sh", "ACTIVE")
    assert out.attributes == {"a": 1} and out.lifecycle == {"active": "2020-01-01"}
    assert out.parent_id is None and out.lifecycle_maintained is None
    out.attributes["a"] = 2
    assert card.attributes == {"a": 1}


async def test_get_relations_both_directions_in_effect_only(db, app_and_itc):
    app, itc = app_and_itc
    other = await create_card(db, card_type="ITComponent", name="Other")
    retired = await create_card(db, card_type="ITComponent", name="Retired")
    archived = await create_card(db, card_type="ITComponent", name="Archived", status="ARCHIVED")
    live = await create_relation(db, source_id=app.id, target_id=itc.id)
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    await create_relation(
        db, source_id=app.id, target_id=retired.id, lifecycle={"endOfLife": yesterday}
    )
    await create_relation(db, source_id=app.id, target_id=archived.id)
    await create_card_type(db, key="Owner", label="Owner")
    await create_relation_type(
        db, key="owner_to_app", source_type_key="Owner", target_type_key="Application"
    )
    owner = await create_card(db, card_type="Owner", name="Boss")
    inbound = await create_relation(
        db, type_key="owner_to_app", source_id=owner.id, target_id=app.id
    )
    await create_relation(db, source_id=app.id, target_id=other.id)

    rels = await gateway.get_relations(str(app.id))
    assert {r.id for r in rels} == {
        str(live.id),
        str(inbound.id),
        str((await _relation_to(db, other)).id),
    }
    assert await gateway.get_relations("nope") == []
    assert [r.type for r in rels] == sorted(r.type for r in rels)


async def _relation_to(db, card):
    return (await db.execute(select(Relation).where(Relation.target_id == card.id))).scalar_one()


async def test_get_stakeholders_for(db, env):
    await create_card_type(db, key="Gone", label="Gone", is_hidden=True)
    user = await create_user(db, role="admin")
    live = await create_card(db, name="Live")
    old = await create_card(db, name="Old", status="ARCHIVED")
    ghost = await create_card(db, card_type="Gone", name="Ghost")
    for card in (live, old, ghost):
        db.add(Stakeholder(card_id=card.id, user_id=user.id, role="owner"))
    await db.flush()
    out = await gateway.get_stakeholders_for([str(live.id), str(old.id), str(ghost.id), "nope"])
    assert out == [gateway.StakeholderData(str(live.id), str(user.id), "owner")]
    assert await gateway.get_stakeholders_for([]) == []
    assert await gateway.get_stakeholders_for(["nope"]) == []


async def test_get_card_tags_and_tag_groups(db, tagged):
    card, one, two, _ = tagged
    assert await gateway.get_card_tags(str(card.id)) == [str(one.id)]
    assert await gateway.get_card_tags("nope") == []
    groups = await gateway.tag_groups()
    assert len(groups) == 1
    assert groups[0]["name"] == "Env" and groups[0]["mode"] == "multi"
    assert {t["name"] for t in groups[0]["tags"]} == {"one", "two", "three"}
    assert str(two.id) in {t["id"] for t in groups[0]["tags"]}


async def test_card_types_and_relation_types_leave_out_hidden_ones(db, env):
    await create_card_type(db, key="Gone", label="Gone", is_hidden=True)
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(db, key="shown")
    await create_relation_type(db, key="hidden_rel", is_hidden=True)
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    types = await gateway.card_types()
    assert {t["key"] for t in types} == {"Application", "Organization", "ITComponent"}
    app = next(t for t in types if t["key"] == "Application")
    assert app["stakeholder_roles"] == [{"key": "owner", "label": "Owner"}]
    assert app["fields_schema"] == [] and app["subtypes"] == []
    relations = await gateway.relation_types()
    assert [r["key"] for r in relations] == ["shown"]
    assert relations[0]["source_type_key"] == "Application"
    assert relations[0]["lifecycle_enabled"] is False


async def test_get_user_shape_and_inactive_user(db, env):
    user = await create_user(db, role="admin", display_name="Ada", email="ada@example.com")
    user.is_active = False
    await db.flush()
    out = await gateway.get_user(str(user.id))
    assert out == gateway.UserData(str(user.id), "Ada", "ada@example.com", False)
    assert await gateway.get_user(str(uuid.uuid4())) is None


# ── The finders ──────────────────────────────────────────────────────────


async def test_finders_answer_none_for_an_unknown_key(db, env):
    key = episodes.fire_key("rule-1", "nobody", "abc")
    assert await gateway.find_todo(key) is None
    assert await gateway.find_risk_by_source_ref(key) is None
    assert await gateway.find_decision(key) is None


async def test_find_todo_ignores_todos_of_other_sources(db, env):
    card = await create_card(db)
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    db.add(
        Todo(
            description="by hand",
            card_id=card.id,
            external_ref=episodes.short_ref(key),
            external_source="somewhere-else",
        )
    )
    await db.flush()
    assert await gateway.find_todo(key) is None


async def test_find_risk_ignores_a_risk_of_another_source(db, env):
    key = episodes.fire_key("rule-1", "c", "abc")
    await risk_service.create_risk(
        db, title="Manual", source_type="manual", source_ref=episodes.short_ref(key), actor_id=None
    )
    assert await gateway.find_risk_by_source_ref(key) is None


async def test_find_decision_ignores_a_revision_and_a_duplicate(db, env):
    card = await create_card(db)
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        made = await gateway.create_decision(
            title="Decide",
            context="why",
            linked_card_ids=[str(card.id)],
            fire_key=key,
            dry_run=False,
        )
    original = await db.get(ArchitectureDecision, uuid.UUID(made.id))
    revision = await adr_service.create_revision(
        db, original, created_by=None, register=await ds.load_register(db)
    )
    duplicate = await adr_service.duplicate_decision(db, original, created_by=None)
    # A revision that still carried the key, as one written by hand would.
    revision.attributes = dict(original.attributes)
    await db.flush()
    found = await gateway.find_decision(key)
    assert found is not None and found.id == made.id
    assert found.revision_number == 1
    assert found.linked_card_ids == (str(card.id),)
    assert "automation" not in (duplicate.attributes or {})


async def test_create_decision_refuses_an_archived_card_and_a_blank_title(db, env):
    gone = await create_card(db, name="Gone", status="ARCHIVED")
    key = episodes.fire_key("rule-1", str(gone.id), "abc")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as archived:
            await gateway.create_decision(
                title="x",
                context=None,
                linked_card_ids=[str(gone.id)],
                fire_key=key,
                dry_run=False,
            )
        assert archived.value.code == "archived"
        with pytest.raises(gateway.Refused) as blank:
            await gateway.create_decision(
                title=" ", context=None, linked_card_ids=[], fire_key=key, dry_run=False
            )
        assert blank.value.code == "invalid"


async def test_create_todo_refuses_a_bad_link(db, env):
    card = await create_card(db)
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    async with gateway.batch(RULE, label="t"):
        with pytest.raises(gateway.Refused) as caught:
            await gateway.create_todo(
                description="x",
                card_id=str(card.id),
                assigned_to=None,
                due_date=None,
                link="https://elsewhere.example",
                fire_key=key,
                dry_run=False,
            )
    assert "relative" in caught.value.message
    assert (await db.execute(select(Todo))).scalars().all() == []


# ── get_eol_status ───────────────────────────────────────────────────────


@pytest.fixture
def canned_cycles(monkeypatch):
    soon = (TODAY + timedelta(days=90)).isoformat()
    calls: list[set[str]] = []

    async def fake_fetch(products: set[str]) -> dict[str, list[dict]]:
        calls.append(set(products))
        cycles = {"postgresql": [{"cycle": "13", "eol": soon, "support": None, "latest": "13.22"}]}
        return {p: cycles.get(p, []) for p in products}

    monkeypatch.setattr(eol_service, "fetch_cycles_for_products", fake_fetch)
    return calls


async def test_get_eol_status_resolves_linked_and_manual_cards_only(db, env, canned_cycles):
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_card_type(db, key="Hidden", label="Hidden", is_hidden=True)
    linked = await create_card(
        db,
        card_type="ITComponent",
        name="Postgres",
        attributes={"eol_product": "postgresql", "eol_cycle": "13"},
    )
    manual = await create_card(
        db,
        card_type="ITComponent",
        name="Mainframe",
        lifecycle={"endOfLife": (TODAY + timedelta(days=30)).isoformat()},
    )
    bare = await create_card(db, card_type="ITComponent", name="Nothing")
    retired = await create_card(
        db,
        card_type="ITComponent",
        name="Retired",
        status="ARCHIVED",
        lifecycle={"endOfLife": (TODAY - timedelta(days=10)).isoformat()},
    )
    ghost = await create_card(
        db,
        card_type="Hidden",
        name="Ghost",
        lifecycle={"endOfLife": (TODAY - timedelta(days=10)).isoformat()},
    )
    ids = [str(c.id) for c in (linked, manual, bare, retired, ghost)] + ["nope"]
    out = await gateway.get_eol_status(ids)
    assert set(out) == {str(linked.id), str(manual.id)}
    api = out[str(linked.id)]
    assert (api.source, api.status, api.eol_product, api.eol_cycle, api.latest) == (
        "api",
        "approaching",
        "postgresql",
        "13",
        "13.22",
    )
    assert api.eol_date == (TODAY + timedelta(days=90)).isoformat()
    assert (out[str(manual.id)].source, out[str(manual.id)].status) == ("manual", "approaching")
    assert canned_cycles == [{"postgresql"}]
    assert await gateway.get_eol_status([]) == {}
    assert await gateway.get_eol_status(["nope"]) == {}


async def test_get_eol_status_fetches_after_the_session_closed(db, env, monkeypatch):
    await create_card_type(db, key="ITComponent", label="IT Component")
    card = await create_card(
        db,
        card_type="ITComponent",
        name="Mainframe",
        lifecycle={"endOfLife": (TODAY + timedelta(days=30)).isoformat()},
    )
    state = {"open": 0, "open_during_fetch": None}

    @asynccontextmanager
    async def counting_session():
        state["open"] += 1
        try:
            yield db
        finally:
            state["open"] -= 1

    async def fake_resolve(cards, custom_cycles=None):
        state["open_during_fetch"] = state["open"]
        return {}

    monkeypatch.setattr(gateway, "async_session", counting_session)
    monkeypatch.setattr(gateway, "resolve_eol_statuses", fake_resolve)
    assert await gateway.get_eol_status([str(card.id)]) == {}
    assert state["open_during_fetch"] == 0


# ── Fix round 1: a dry run is refused wherever the real run is ───────────


async def _code(awaitable) -> str | None:
    try:
        await awaitable
    except gateway.Refused as e:
        return e.code
    return None


async def _same_refusal(make, expected: str) -> str:
    """The refusal ``make(dry_run)`` gives for a dry run and for the real run: the
    same, and the one expected."""
    async with gateway.batch(RULE, label="t"):
        dry = await _code(make(True))
        real = await _code(make(False))
    assert dry is not None, "the dry run accepted what the real run refuses"
    assert dry == real == expected
    return dry


async def test_assign_stakeholder_dry_run_is_refused_like_the_real_run(db, env):
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    await create_stakeholder_role_def(db, card_type_key="Organization", key="owner", label="Owner")
    user = await create_user(db, role="admin")
    gone = await create_user(db, role="admin")
    gone.is_active = False
    card = await create_card(db)
    archived = await create_card(db, name="Gone", status="ARCHIVED")
    org = await create_card(db, card_type="Organization", name="Position")
    for card_id, user_id, role, code in (
        (org.id, user.id, "owner", "http_403"),
        (archived.id, user.id, "owner", "archived"),
        (uuid.uuid4(), user.id, "owner", "not_found"),
        (card.id, gone.id, "owner", "inactive_user"),
        (card.id, uuid.uuid4(), "owner", "not_found"),
        (card.id, user.id, "nonsense", "invalid"),
    ):
        await _same_refusal(
            lambda dry, c=card_id, u=user_id, r=role: gateway.assign_stakeholder(
                str(c), str(u), r, dry_run=dry
            ),
            code,
        )


async def test_remove_stakeholder_dry_run_is_refused_like_the_real_run(db, env):
    role = await create_stakeholder_role_def(db, key="owner", label="Owner")
    role.is_required = True
    await db.flush()
    holder = await create_user(db, role="admin")
    card = await create_card(db)
    org = await create_card(db, card_type="Organization", name="Position")
    db.add(Stakeholder(card_id=card.id, user_id=holder.id, role="owner"))
    await db.flush()
    card_id, org_id, holder_id = str(card.id), str(org.id), str(holder.id)
    await _same_refusal(
        lambda dry: gateway.remove_stakeholder(card_id, holder_id, "owner", dry_run=dry),
        "required_stakeholder_last_holder",
    )
    await _same_refusal(
        lambda dry: gateway.remove_stakeholder(org_id, holder_id, "owner", dry_run=dry),
        "http_403",
    )
    assert len((await db.execute(select(Stakeholder))).scalars().all()) == 1


async def test_remove_stakeholder_refuses_an_empty_role(db, env):
    card = await create_card(db)
    user = await create_user(db, role="admin")
    await _same_refusal(
        lambda dry: gateway.remove_stakeholder(str(card.id), str(user.id), "  ", dry_run=dry),
        "invalid",
    )


async def test_remove_stakeholder_needs_an_explicit_dry_run():
    with pytest.raises(TypeError):
        await gateway.remove_stakeholder("a", "b", "owner")  # type: ignore[call-arg]


async def test_create_todo_dry_run_is_refused_like_the_real_run(db, env):
    card = await create_card(db)
    archived = await create_card(db, name="Gone", status="ARCHIVED")
    gone = await create_user(db, role="admin")
    gone.is_active = False
    await db.flush()
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    base = {
        "description": "x",
        "card_id": str(card.id),
        "assigned_to": None,
        "due_date": None,
        "link": None,
    }
    for override, code in (
        ({"assigned_to": str(gone.id)}, "inactive_user"),
        ({"assigned_to": str(uuid.uuid4())}, "not_found"),
        ({"assigned_to": "nope"}, "invalid_id"),
        ({"card_id": str(uuid.uuid4())}, "not_found"),
        ({"card_id": str(archived.id)}, "archived"),
        ({"due_date": "soon"}, "invalid_date"),
        ({"link": "https://elsewhere.example"}, "invalid"),
        ({"link": "/" + "x" * 500}, "invalid"),
    ):
        await _same_refusal(
            lambda dry, o=override: gateway.create_todo(**{**base, **o}, fire_key=key, dry_run=dry),
            code,
        )
    assert (await db.execute(select(Todo))).scalars().all() == []


async def test_create_todo_refusal_codes(db, env):
    card = await create_card(db)
    gone = await create_user(db, role="admin")
    gone.is_active = False
    await db.flush()
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    base = {
        "description": "x",
        "card_id": str(card.id),
        "assigned_to": None,
        "due_date": None,
        "link": None,
    }
    async with gateway.batch(RULE, label="t"):
        for override, code in (
            ({"assigned_to": str(gone.id)}, "inactive_user"),
            ({"assigned_to": str(uuid.uuid4())}, "not_found"),
            ({"assigned_to": "nope"}, "invalid_id"),
            ({"card_id": str(uuid.uuid4())}, "not_found"),
            ({"due_date": "soon"}, "invalid_date"),
        ):
            with pytest.raises(gateway.Refused) as caught:
                await gateway.create_todo(**{**base, **override}, fire_key=key, dry_run=False)
            assert caught.value.code == code


async def test_create_risk_dry_run_is_refused_like_the_real_run(db, env):
    archived = await create_card(db, name="Gone", status="ARCHIVED")
    gone = await create_user(db, role="admin")
    gone.is_active = False
    await db.flush()
    key = episodes.fire_key("rule-1", "c", "abc")
    for kwargs, code in (
        ({"card_ids": [str(uuid.uuid4())]}, "not_found"),
        ({"card_ids": [str(archived.id)]}, "archived"),
        ({"owner_id": str(gone.id)}, "inactive_user"),
        ({"owner_id": str(uuid.uuid4())}, "not_found"),
    ):
        await _same_refusal(
            lambda dry, k=kwargs: gateway.create_risk(title="x", **k, fire_key=key, dry_run=dry),
            code,
        )


async def test_update_risk_dry_run_is_refused_like_the_real_run(db, env):
    _, risk = await _risk(db)
    manual = await risk_service.create_risk(db, title="By hand", actor_id=None)
    gone = await create_user(db, role="admin")
    gone.is_active = False
    await db.flush()
    for rid, kwargs, code in (
        (str(uuid.uuid4()), {"title": "x"}, "not_found"),
        (str(manual.id), {"title": "x"}, "not_automation_risk"),
        (risk.id, {"owner_id": str(gone.id)}, "inactive_user"),
        (risk.id, {"owner_id": str(uuid.uuid4())}, "not_found"),
    ):
        await _same_refusal(
            lambda dry, r=rid, k=kwargs: gateway.update_risk(r, **k, dry_run=dry), code
        )


async def test_create_decision_dry_run_is_refused_like_the_real_run(db, env):
    archived = await create_card(db, name="Gone", status="ARCHIVED")
    key = episodes.fire_key("rule-1", "c", "abc")
    for ids, code in (([str(archived.id)], "archived"), ([str(uuid.uuid4())], "not_found")):
        await _same_refusal(
            lambda dry, i=ids: gateway.create_decision(
                title="x", context=None, linked_card_ids=i, fire_key=key, dry_run=dry
            ),
            code,
        )


# ── Fix round 1: update_risk tells the Audit Log what it changed ────────


async def test_update_risk_publishes_what_changed_before_the_commit(db, env, delivered):
    card, risk = await _risk(db)
    owner = await create_user(db, role="admin")
    async with gateway.batch(RULE, label="t") as handle:
        await gateway.update_risk(
            risk.id,
            title="New",
            description="new text",
            owner_id=str(owner.id),
            target_resolution_date="2031-02-03",
            dry_run=False,
        )
    updated = await _events(db, "risk.updated")
    assert len(updated) == 1
    data = updated[0].data
    assert updated[0].card_id == card.id
    assert data["fields"] == sorted(data["changes"])
    assert data["changes"]["title"] == {"old": "Old", "new": "New"}
    assert data["changes"]["description"] == {"old": "old text", "new": "new text"}
    assert data["changes"]["owner_id"] == {"old": None, "new": str(owner.id)}
    assert data["changes"]["target_resolution_date"] == {"old": None, "new": "2031-02-03"}
    assert "status" not in data["changes"]
    assert data["origin"] == "automation"
    assert data["automation"]["rule_id"] == "rule-1"
    assert str(updated[0].batch_id) == handle.id
    added = await _events(db, "risk.added")
    assert [e for e in added if str(e.batch_id) == handle.id] == []


async def test_update_risk_with_nothing_new_writes_and_records_nothing(db, env):
    _, risk = await _risk(db)
    before = len(await _batches(db))
    events_before = len(await _events(db))
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(
            risk.id,
            title="Old",
            description="old text",
            dry_run=False,
        )
    assert out.title == "Old"
    assert len(await _batches(db)) == before
    assert len(await _events(db)) == events_before


# ── Fix round 1: the remaining pins of the review's coverage list ───────


async def test_search_cards_pages_clamps_and_orders_by_name_then_id(db, env):
    for name in ("b", "a", "c", "a"):
        await create_card(db, name=name)
    first = await gateway.search_cards("Application", page=1, page_size=3)
    second = await gateway.search_cards("Application", page=2, page_size=3)
    assert [c.name for c in first.items] == ["a", "a", "b"]
    assert first.items[0].id < first.items[1].id
    assert [c.name for c in second.items] == ["c"]
    assert (first.total, second.total) == (4, 4)
    clamped = await gateway.search_cards("Application", page=0, page_size=0)
    assert (clamped.page, clamped.page_size, len(clamped.items)) == (1, 1, 1)


async def test_get_card_with_a_valid_but_unknown_id_is_none(db, env):
    assert await gateway.get_card(str(uuid.uuid4())) is None


async def test_get_relations_strips_data_ownership_from_the_application_relation(db, env):
    from app.services.bo_relationship_constants import APPLICATION_RELATION, OWNERSHIP_KEY

    await create_card_type(db, key="DataObject", label="Data Object")
    app = await create_card(db, name="App")
    data = await create_card(db, card_type="DataObject", name="Data")
    await create_relation(
        db,
        type_key=APPLICATION_RELATION,
        source_id=app.id,
        target_id=data.id,
        attributes={OWNERSHIP_KEY: "owner", "kept": 1},
    )
    (rel,) = await gateway.get_relations(str(app.id))
    assert rel.attributes == {"kept": 1}


async def test_a_noop_update_card_leaves_no_batch(db, env):
    card = await create_card(db, name="Same")
    async with gateway.batch(RULE, label="t"):
        await gateway.update_card(str(card.id), {"name": "Same"}, dry_run=False)
    assert await _batches(db) == []
    assert await _events(db, "card.") == []


async def test_a_batch_that_cannot_close_does_not_mask_the_run(db, env, monkeypatch, caplog):
    card = await create_card(db, name="Before")

    async def boom(*args, **kwargs):
        raise RuntimeError("audit store down")

    monkeypatch.setattr(gateway.mutation_batch_service, "commit_batch", boom)
    async with gateway.batch(RULE, label="t"):
        await gateway.update_card(str(card.id), {"name": "After"}, dry_run=False)
    assert card.name == "After"
    assert "Could not close automation batch" in caplog.text


def test_refusal_mapping_of_each_error_shape():
    from fastapi import HTTPException

    from app.services import todo_service

    by_error = gateway._refusal(HTTPException(409, {"error": "boom", "message": "no"}))
    assert (by_error.code, by_error.message) == ("boom", "no")
    by_code = gateway._refusal(HTTPException(409, {"code": "c1", "message": "m"}))
    assert by_code.code == "c1"
    bare = gateway._refusal(HTTPException(422, {"detail": "x"}))
    assert (bare.code, bare.message) == ("http_422", "http_422")
    text = gateway._refusal(HTTPException(404, "Card not found"))
    assert (text.code, text.message) == ("http_404", "Card not found")
    todo = gateway._refusal(todo_service.TodoValidationError("bad todo"))
    assert (todo.code, todo.message) == ("invalid", "bad todo")
    other = gateway._refusal(ValueError("odd"))
    assert (other.code, other.message) == ("invalid", "odd")


async def test_settings_save_refuses_a_bad_fallback_and_a_bad_number(db):
    for values in (
        {"fallback_user_id": "not-a-uuid"},
        {"fallback_user_id": str(uuid.uuid4())},
        {"max_cards_per_scan": "many"},
    ):
        with pytest.raises(ValueError):
            await automation_settings.save(values)
    assert (await automation_settings.load()) == automation_settings.AutomationSettings(None, 2000)


# ── Fix round 2 ──────────────────────────────────────────────────────────


async def test_upsert_relation_links_two_cards_of_a_self_referencing_type(db, env):
    await create_relation_type(
        db, key="app_to_app", source_type_key="Application", target_type_key="Application"
    )
    one = await create_card(db, name="One")
    two = await create_card(db, name="Two")
    async with gateway.batch(RULE, label="t"):
        out = await gateway.upsert_relation(
            type="app_to_app", source_id=str(one.id), target_id=str(two.id), dry_run=False
        )
    assert out.type == "app_to_app"


async def test_upsert_relation_refuses_a_hidden_relation_type(db, app_and_itc):
    app, itc = app_and_itc
    await create_relation_type(db, key="hidden_rel", is_hidden=True)
    app_id, itc_id = str(app.id), str(itc.id)
    unknown = await _same_refusal(
        lambda dry: gateway.upsert_relation(
            type="no_such_type", source_id=app_id, target_id=itc_id, dry_run=dry
        ),
        "unknown_relation_type",
    )
    await _same_refusal(
        lambda dry: gateway.upsert_relation(
            type="hidden_rel", source_id=app_id, target_id=itc_id, dry_run=dry
        ),
        unknown,
    )


async def test_search_cards_clamps_the_page_size_to_a_hundred(db, env):
    for i in range(101):
        await create_card(db, name=f"c{i:03d}")
    page = await gateway.search_cards("Application", page=1, page_size=10_000)
    assert (page.page_size, len(page.items), page.total) == (100, 100, 101)


async def test_update_risk_on_a_cardless_risk_counts_no_write(db, env):
    key = episodes.fire_key("rule-1", "c", "abc")
    async with gateway.batch(RULE, label="raise"):
        risk = await gateway.create_risk(title="Old", fire_key=key, dry_run=False)
    before = len(await _batches(db))
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(risk.id, title="New", dry_run=False)
    assert out.title == "New"
    assert len(await _batches(db)) == before


async def test_update_risk_that_changes_nothing_writes_nothing_at_all(db, env, delivered):
    card, risk = await _risk(db)
    owner = await create_user(db, role="admin")
    owner_id = owner.id
    async with gateway.batch(RULE, label="own"):
        await gateway.update_risk(risk.id, owner_id=str(owner_id), dry_run=False)
    rows = (await db.execute(select(Todo).where(Todo.assigned_to == owner_id))).scalars().all()
    assert len(rows) == 1
    rows[0].status = "done"
    todo_id = rows[0].id
    await db.flush()
    delivered.clear()
    before = len(await _batches(db)), len(await _events(db))
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_risk(risk.id, title="Old", owner_id=str(owner_id), dry_run=False)
    assert out.owner_id == str(owner_id)
    assert (len(await _batches(db)), len(await _events(db))) == before
    assert delivered == []
    again = (await db.execute(select(Todo).where(Todo.assigned_to == owner_id))).scalars().all()
    assert [(t.id, t.status) for t in again] == [(todo_id, "done")]


async def test_create_card_real_path_stamps_origin_rule_and_batch(db, env):
    async with gateway.batch(RULE, label="t") as handle:
        out = await gateway.create_card(type="Application", name="Fresh", dry_run=False)
    events = await _events(db, "card.created")
    assert [e.card_id for e in events] == [uuid.UUID(out.id)]
    assert events[0].data["origin"] == "automation"
    assert events[0].data["automation"] == {"rule_id": "rule-1", "rule_name": "Unowned"}
    assert str(events[0].batch_id) == handle.id
    (row,) = await _batches(db)
    assert row.summary["writes"] == 1


async def test_update_card_sets_a_real_parent(db, env):
    parent = await create_card(db, name="Parent")
    child = await create_card(db, name="Child")
    parent_id, child_id = str(parent.id), str(child.id)
    async with gateway.batch(RULE, label="t"):
        out = await gateway.update_card(child_id, {"parent_id": parent_id}, dry_run=False)
    assert out.parent_id == parent_id


async def test_the_batch_context_is_reset_when_the_body_raises(db, env):
    from app.services.event_bus import request_automation, request_batch_id, request_origin

    with pytest.raises(ValueError):
        async with gateway.batch(RULE, label="t"):
            raise ValueError("the rule failed")
    assert request_origin.get() is None
    assert request_automation.get() is None
    assert request_batch_id.get() is None
    async with gateway.batch(RULE, label="again"):
        pass


async def test_no_dry_run_needs_an_open_batch(db, env):
    """The engine's test run opens no batch: each write previews outside one."""
    card = await create_card(db, name="Subject")
    other = await create_card(db, name="Other")
    user = await create_user(db, role="admin")
    await create_stakeholder_role_def(db, key="owner", label="Owner")
    group = await create_tag_group(db, name="Env", mode="multi")
    tag = await create_tag(db, group=group, name="one")
    await create_card_type(db, key="ITComponent", label="IT Component")
    await create_relation_type(db, key="app_to_itc")
    itc = await create_card(db, card_type="ITComponent", name="Server")
    held = await create_card(db, name="Held")
    db.add(Stakeholder(card_id=held.id, user_id=user.id, role="owner"))
    await db.flush()
    key = episodes.fire_key("rule-9", str(card.id), "abc")
    async with gateway.batch(RULE, label="raise"):
        risk = await gateway.create_risk(title="Old", fire_key=key, dry_run=False)
    cid, uid = str(card.id), str(user.id)
    other_id, tag_id, itc_id, held_id = str(other.id), str(tag.id), str(itc.id), str(held.id)
    await gateway.update_card(cid, {"name": "Changed"}, dry_run=True)
    await gateway.create_card(type="Application", name="Ghost", dry_run=True)
    await gateway.archive_card(other_id, cascade_children=False, dry_run=True)
    await gateway.set_card_tags(cid, [tag_id], "add", dry_run=True)
    await gateway.upsert_relation(type="app_to_itc", source_id=cid, target_id=itc_id, dry_run=True)
    await gateway.assign_stakeholder(cid, uid, "owner", dry_run=True)
    await gateway.remove_stakeholder(held_id, uid, "owner", dry_run=True)
    await gateway.create_todo(
        description="x",
        card_id=cid,
        assigned_to=uid,
        due_date=None,
        link=None,
        fire_key=key,
        dry_run=True,
    )
    await gateway.create_risk(title="x", card_ids=[cid], fire_key=key, dry_run=True)
    await gateway.update_risk(risk.id, title="Y", dry_run=True)
    preview = await gateway.create_decision(
        title="x",
        context=None,
        linked_card_ids=[cid],
        fire_key=key,
        dry_run=True,
        rule_id="rule-9",
    )
    assert preview.attributes["automation"]["rule_id"] == "rule-9"
    bare = await gateway.create_decision(
        title="x", context=None, linked_card_ids=[cid], fire_key=key, dry_run=True
    )
    assert bare.attributes["automation"]["rule_id"] == ""


async def test_create_decision_real_run_needs_a_batch_and_names_its_rule(db, env):
    card = await create_card(db, name="Subject")
    key = episodes.fire_key("rule-1", str(card.id), "abc")
    with pytest.raises(RuntimeError):
        await gateway.create_decision(
            title="x",
            context=None,
            linked_card_ids=[],
            fire_key=key,
            dry_run=False,
            rule_id="rule-1",
        )
    async with gateway.batch(RULE, label="t"):
        out = await gateway.create_decision(
            title="x",
            context=None,
            linked_card_ids=[],
            fire_key=key,
            dry_run=False,
            rule_id="ignored",
        )
    assert out.attributes["automation"]["rule_id"] == "rule-1"


async def test_search_cards_after_a_cursor_starts_behind_it_whatever_the_page(db, env):
    for name in ("A", "B", "C", "D"):
        await create_card(db, name=name)
    first = await gateway.search_cards("Application", page=1, page_size=2)
    last = first.items[-1]
    rest = await gateway.search_cards(
        "Application", page=7, page_size=2, after=(last.name, last.id)
    )
    assert [c.name for c in rest.items] == ["C", "D"]
    assert rest.total == 4


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("offset", [-1, 0, 1, None])
@pytest.mark.parametrize("active", [False, True])
async def test_stakeholder_assignment_respects_account_eligibility(
    db, env, monkeypatch, dry_run, offset, active
):
    from app.services import stakeholder_service

    instant = datetime(2026, 12, 19, 12, tzinfo=UTC)

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant

    monkeypatch.setattr(stakeholder_service, "datetime", FrozenDatetime)
    role = await create_stakeholder_role_def(db, key="owner", label="Owner")
    role.is_required = True
    card = await create_card(db)
    user = await create_user(db, role="member")
    user.is_active = active
    user.access_expires_at = None if offset is None else instant + timedelta(seconds=offset)
    await db.flush()
    eligible = active and (offset is None or offset > 0)
    async with gateway.batch(RULE, label="eligibility"):
        if eligible:
            await gateway.assign_stakeholder(str(card.id), str(user.id), "owner", dry_run=dry_run)
        else:
            with pytest.raises(gateway.Refused) as refused:
                await gateway.assign_stakeholder(
                    str(card.id), str(user.id), "owner", dry_run=dry_run
                )
            assert refused.value.code == ("inactive_user" if not active else "expired_user")
    assignments = list(await db.scalars(select(Stakeholder)))
    events = list(await db.scalars(select(Event).where(Event.event_type == "stakeholder.added")))
    assert len(assignments) == len(events) == (1 if eligible and not dry_run else 0)


@pytest.mark.parametrize("dry_run", [False, True])
async def test_expired_required_holder_can_be_removed(db, env, dry_run):
    role = await create_stakeholder_role_def(db, key="owner", label="Owner")
    role.is_required = True
    card = await create_card(db)
    user = await create_user(db, role="member")
    user.access_expires_at = datetime.now(UTC) - timedelta(days=1)
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role="owner"))
    await db.flush()
    async with gateway.batch(RULE, label="revoke expired holder"):
        assert await gateway.remove_stakeholder(
            str(card.id), str(user.id), "owner", dry_run=dry_run
        )
    assert len(list(await db.scalars(select(Stakeholder)))) == (1 if dry_run else 0)


# ── Rule notifications ───────────────────────────────────────────────────


async def test_readable_for_an_inactive_expired_or_partly_allowed_user(db, world):
    await create_role(db, key="viewer", label="Viewer", permissions={"inventory.view": True})
    await create_card_type(
        db, key="Secret", label="Secret", role_permissions={"viewer": {"inventory.view": False}}
    )
    seen = str((await create_card(db)).id)
    hidden = str((await create_card(db, card_type="Secret")).id)
    viewer = await create_user(db, role="viewer")
    ids = [seen, hidden, str(uuid.uuid4())]
    assert await gateway.readable_for(db, str(viewer.id), ids) == {seen}
    assert await gateway.readable_for(db, str(uuid.uuid4()), ids) is None
    viewer.access_expires_at = datetime.now(UTC) + timedelta(days=1)
    await db.flush()
    assert await gateway.readable_for(db, str(viewer.id), ids) == {seen}
    viewer.access_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.flush()
    assert await gateway.readable_for(db, str(viewer.id), ids) is None
    viewer.access_expires_at, viewer.is_active = None, False
    await db.flush()
    assert await gateway.readable_for(db, str(viewer.id), ids) is None


async def test_send_notices_accepts_string_ids(monkeypatch):
    calls = []

    async def fake(recipients, **kwargs):
        calls.append((recipients, kwargs))
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    user, card = uuid.uuid4(), uuid.uuid4()
    rows = [
        {"user_id": str(user), "card_id": str(card), "title": "t"},
        {"user_id": str(user), "card_id": None, "title": "s"},
    ]
    assert await gateway.send_notices(rows) == 2
    assert calls == [
        (
            [
                {"user_id": user, "card_id": card, "title": "t"},
                {"user_id": user, "card_id": None, "title": "s"},
            ],
            {"notif_type": "automation_notice", "actor_id": None},
        )
    ]


# ── surveys ─────────────────────────────────────────────────────────────

SURVEY_ARGS: dict = {
    "name": "Check",
    "message": "Please look",
    "description": "Why we ask",
    "card_type": "Application",
    "roles": ["owner"],
    "fields": [{"key": "notes", "action": "maintain"}],
    "settle": None,
    "dry_run": False,
}


async def _owned(db, user, name="Billing", card_type="Application"):
    card = await create_card(db, name=name, card_type=card_type)
    db.add(Stakeholder(card_id=card.id, user_id=user.id, role="owner"))
    await db.flush()
    return card


async def _send_survey(cards, **kwargs):
    args = {**SURVEY_ARGS, "card_ids": [str(c.id) for c in cards], **kwargs}
    async with gateway.batch(RULE, label="t"):
        return await gateway.send_survey(**args)


async def _survey(db, **kwargs) -> Survey:
    values = {
        "name": "S",
        "target_type_key": "Application",
        "status": "active",
        "sent_at": datetime(2026, 1, 1, tzinfo=UTC),
        **kwargs,
    }
    survey = Survey(**values)
    db.add(survey)
    await db.flush()
    return survey


async def _response(db, survey, card, user, status="pending") -> str:
    response = SurveyResponse(survey_id=survey.id, card_id=card.id, user_id=user.id, status=status)
    db.add(response)
    await db.flush()
    return str(response.id)


async def test_active_surveys_are_newest_first_then_by_id(db, world):
    def uid(n):
        return uuid.UUID(int=n)

    same = datetime(2026, 3, 1, tzinfo=UTC)
    for n in (8, 6, 4, 2, 7, 5, 3):
        await _survey(db, id=uid(n), sent_at=same)
    await _survey(db, id=uid(1), sent_at=datetime(2026, 2, 1, tzinfo=UTC))
    await _survey(db, id=uid(9), sent_at=datetime(2026, 4, 1, tzinfo=UTC))
    found = [s.id for s in await gateway.active_surveys(20)]
    assert found == [str(uid(n)) for n in (9, 2, 3, 4, 5, 6, 7, 8, 1)]


async def test_active_surveys_never_give_a_limit_place_to_an_unsent_one(db, world):
    sent = await _survey(db)
    await _survey(db, sent_at=None)
    assert [s.id for s in await gateway.active_surveys(1)] == [str(sent.id)]


async def test_active_surveys_count_requests_answers_and_people(db, world):
    survey = await _survey(db)
    first, second = await create_card(db, name="A"), await create_card(db, name="B")
    await _response(db, survey, first, world.user, "completed")
    await _response(db, survey, second, world.user)
    await _response(db, survey, first, world.other)
    (data,) = await gateway.active_surveys(10)
    assert data == gateway.SurveyData(str(survey.id), "S", "Application", survey.sent_at, 3, 1, 2)


async def test_open_requests_are_only_the_asked_ones(db, world):
    survey = await _survey(db)
    card = await create_card(db)
    asked = await _response(db, survey, card, world.user)
    await _response(db, survey, card, world.other)
    assert await gateway.open_requests(db, [asked]) == {asked}


async def test_only_surveys_manage_lets_a_person_manage_surveys(db, world):
    for key, permissions in (("surveyor", {"surveys.manage": True}), ("other", {})):
        await create_role(db, key=key, label=key, permissions=permissions, is_system=False)
    surveyor = await create_user(db, role="surveyor")
    other = await create_user(db, role="other")
    assert await gateway.can_manage_surveys(db, str(surveyor.id)) is True
    assert await gateway.can_manage_surveys(db, str(other.id)) is False


@pytest.mark.parametrize(
    ("kwargs", "code", "message"),
    [
        ({"roles": ["ghost"]}, "role_unknown", "A role of the survey no longer exists"),
        (
            {"fields": [{"key": "licence", "action": "confirm"}]},
            "survey_field_is_cost",
            "A rule's survey cannot ask for a cost",
        ),
        (
            {"fields": [{"key": "ghost", "action": "confirm"}]},
            "survey_field_unknown",
            "Field 'ghost' does not exist on Application",
        ),
    ],
    ids=["role", "cost", "field"],
)
async def test_a_refused_survey_says_why(db, world, kwargs, code, message):
    ct = await db.scalar(select(CardType).where(CardType.key == "Application"))
    licence = {"key": "licence", "type": "cost", "label": "Licence"}
    ct.fields_schema = [*ct.fields_schema, {"section": "Money", "fields": [licence]}]
    card = await _owned(db, world.user)
    with pytest.raises(gateway.Refused) as caught:
        await _send_survey([card], **kwargs)
    assert (caught.value.code, caught.value.message) == (code, message)


async def test_a_sent_survey_is_stored_as_given_and_asks_by_request(db, world, delivered):
    owned = await _owned(db, world.user)
    unowned = await create_card(db, name="Unowned")
    sent = await _send_survey([owned, unowned])
    assert (sent.cards, sent.people, sent.requests) == (1, 1, 1)
    (survey,) = (await db.execute(select(Survey))).scalars()
    assert (survey.message, survey.description, survey.target_roles) == (
        "Please look",
        "Why we ask",
        ["owner"],
    )
    assert [c["notif_type"] for c in delivered] == ["survey_request"]


async def test_a_card_of_another_type_is_not_considered(db, world):
    card = await _owned(db, world.user, card_type="ITComponent")
    assert await _send_survey([card]) == gateway.SurveySent(None, 0, 0, 0)


async def test_an_undelivered_request_is_logged_with_its_survey(db, world, monkeypatch, caplog):
    async def boom(*a, **kw):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(notification_service, "deliver_notification_batch", boom)
    card = await _owned(db, world.user)
    with caplog.at_level(logging.ERROR, logger="app.services.automations"):
        sent = await _send_survey([card])
    assert [r.getMessage() for r in caplog.records] == [
        f"Survey {sent.survey_id}: requests not notified"
    ]


async def test_existing_ids_keeps_what_is_there_archived_and_inactive_included(db):
    await create_role(db, key="admin", label="Admin")
    await create_card_type(db, key="Application", label="Application")
    card = await create_card(db, card_type="Application", name="Old", status="ARCHIVED")
    user = await create_user(db, role="admin")
    user.is_active = False
    await db.flush()
    cards, users = await gateway.existing_ids(
        db,
        cards={str(card.id).upper(), str(uuid.uuid4()), "nonsense"},
        users={str(user.id), str(uuid.uuid4()), "nonsense"},
    )
    assert cards == {str(card.id)} and users == {str(user.id)}
    assert await gateway.existing_ids(db, cards=(), users=()) == (set(), set())
