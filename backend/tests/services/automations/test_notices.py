"""One notification per person per rule and delivery: the summary shape, the read check at
sending time and the quiet period."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.automation_notify_queue import AutomationNotifyQueue
from app.models.card import Card
from app.models.role import Role
from app.models.user import User
from app.services import general_settings, notification_service
from app.services.automations import gateway, notices
from app.services.automations import repository as repo
from app.services.automations import settings as automation_settings
from app.services.automations.notices import Notice, compose
from tests.conftest import create_card, create_card_type, create_role, create_user

RULE = {"id": "r-1", "name": "Unowned applications"}
WINDOW = timedelta(minutes=15)


def _notice(i: int, **kw) -> Notice:
    base = {
        "user_id": "u1",
        "card_id": f"card-{i}",
        "card_name": f"App {i}",
        "title": f"App {i} needs an owner",
        "message": f"Nobody owns App {i}.",
        "summary_title": "{{rule.name}}: {{count}} cards",
    }
    base.update(kw)
    return Notice(**base)


# --- compose (pure) ------------------------------------------------------------


def test_one_card_passes_through_unchanged():
    c = compose(RULE, [_notice(1)])
    assert (c.title, c.message) == ("App 1 needs an owner", "Nobody owns App 1.")
    assert c.link == "/cards/card-1" and c.card_id == "card-1"
    assert c.data == {"rule_id": "r-1", "card_ids": ["card-1"]}


def test_several_cards_become_one_summary():
    c = compose(RULE, [_notice(1), _notice(2), _notice(3)])
    assert c.title == "Unowned applications: 3 cards"
    assert c.message.split("\n") == [
        "App 1, App 2, App 3",
        "• App 1 needs an owner",
        "• App 2 needs an owner",
        "• App 3 needs an owner",
    ]
    assert c.link == "/admin/automations/activity?rule=r-1" and c.card_id is None
    assert c.data == {
        "open": "detail",
        "rule_id": "r-1",
        "rule_name": "Unowned applications",
        "count": 3,
        "card_ids": ["card-1", "card-2", "card-3"],
    }


def test_a_line_names_the_card_when_the_title_does_not():
    c = compose(RULE, [_notice(1, title="Needs an owner"), _notice(2, title="")])
    assert c.message.split("\n")[1:] == ["• App 1 — Needs an owner", "• App 2"]


def test_without_a_summary_title_the_rule_and_the_count_are_the_title():
    items = [_notice(i, summary_title=None) for i in (1, 2)]
    assert compose(RULE, items).title == "Unowned applications (2)"
    assert compose({"id": "r", "name": ""}, items).title == "(2)"
    blank = [_notice(i, summary_title="{{nope}}") for i in (1, 2)]
    assert compose(RULE, blank).title == "Unowned applications (2)"


def test_the_summary_title_may_name_the_cards():
    items = [_notice(i, summary_title="{{count}} x {{rule.name}}: {{cards}}") for i in (1, 2)]
    assert compose(RULE, items).title == "2 x Unowned applications: App 1, App 2"


def test_the_first_line_stays_short_with_an_overflow_count():
    items = [_notice(i, card_name=f"Application number {i:02d}") for i in range(12)]
    first = compose(RULE, items).message.split("\n")[0]
    assert len(first.rsplit(" +", 1)[0]) <= 90
    assert first.endswith("+8")


def test_detail_lines_and_listed_ids_are_capped():
    c = compose(RULE, [_notice(i) for i in range(60)])
    lines = c.message.split("\n")
    assert len([ln for ln in lines if ln.startswith("•")]) == 10
    assert lines[-1] == "+50"
    assert c.data["count"] == 60 and len(c.data["card_ids"]) == 50


def test_title_and_message_are_clipped():
    items = [_notice(i, card_name="N" * 400, title="T" * 200) for i in range(60)]
    c = compose(RULE, items)
    # two 400-character detail lines fit, the other 58 are counted
    assert len(c.message) <= 2000 and c.message.endswith("\n+58")
    assert len(compose({"id": "r", "name": "R" * 300}, items[:2]).title) <= 200
    long = [_notice(i, summary_title=None) for i in (1, 2)]
    assert len(compose({"id": "r", "name": "R" * 300}, long).title) == 200


def test_the_same_card_counts_once_and_nothing_is_an_error():
    assert compose(RULE, [_notice(1), _notice(1), _notice(2)]).data["count"] == 2
    with pytest.raises(ValueError):
        compose(RULE, [])


def test_a_card_told_twice_keeps_its_newest_notice():
    c = compose(RULE, [_notice(1, title="Old", message="old"), _notice(1, title="New")])
    assert (c.title, c.message) == ("New", "Nobody owns App 1.")


def test_a_summary_line_carries_the_newest_notice_in_first_seen_order():
    c = compose(RULE, [_notice(1, title="Old"), _notice(2), _notice(1, title="App 1 changed")])
    assert c.message.split("\n")[1:] == ["• App 1 changed", "• App 2 needs an owner"]
    assert c.data["card_ids"] == ["card-1", "card-2"]


# --- delivery ------------------------------------------------------------------


def _record(monkeypatch) -> list[dict]:
    sent: list[dict] = []

    async def fake(recipients, *, notif_type, actor_id=None, require_card_read=False):
        assert notif_type == "automation_notice" and not require_card_read
        sent.extend(recipients)
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    return sent


@pytest.fixture
def sent(rules_env, monkeypatch):
    return _record(monkeypatch)


async def _rule(db, **kw) -> dict:
    data = {"name": "Rule", "subject_type": "Application", "definition": {}, "enabled": True}
    return await repo.insert_rule(db, data={**data, **kw}, user_id=None)


@pytest.fixture
async def env(db, world, sent):
    rule = await _rule(db)
    cards = [str((await create_card(db, name=f"App {i}")).id) for i in range(3)]

    def notice(i: int, user=None, **kw) -> Notice:
        base = {
            "user_id": str((user or world.user).id),
            "card_id": cards[i],
            "card_name": f"App {i}",
            "title": f"App {i} changed",
            "message": f"Look at App {i}.",
        }
        return Notice(**{**base, **kw})

    return rule, cards, notice, sent, world


async def _queued(db, rule) -> list[str]:
    rows = await db.execute(
        select(AutomationNotifyQueue.card_id).where(
            AutomationNotifyQueue.rule_id == uuid.UUID(rule["id"])
        )
    )
    return sorted(str(i) for i in rows.scalars())


def _later() -> datetime:
    return datetime.now(UTC) + WINDOW + timedelta(minutes=1)


async def test_first_event_is_sent_and_the_second_is_queued(db, env):
    rule, cards, notice, sent, world = env
    first = await notices.send_or_queue(rule, [notice(0)])
    second = await notices.send_or_queue(rule, [notice(1)])
    assert (first.sent, first.queued, first.cards) == (1, 0, 1)
    assert (second.sent, second.queued, second.cards) == (0, 1, 0)
    assert [r["title"] for r in sent] == ["App 0 changed"]
    assert sent[0]["user_id"] == world.user.id and sent[0]["card_id"] == uuid.UUID(cards[0])
    assert await _queued(db, rule) == [cards[1]]


async def test_the_tick_sends_one_summary_when_the_window_ends(db, env):
    rule, cards, notice, sent, _ = env
    for i in range(3):
        await notices.send_or_queue(rule, [notice(i)])
    assert await notices.flush_queue(datetime.now(UTC)) == []
    flushed = await notices.flush_queue(_later())
    assert [(f.rule_id, f.people, f.cards) for f in flushed] == [(rule["id"], 1, 2)]
    assert len(sent) == 2 and sent[1]["data"]["count"] == 2 and sent[1]["card_id"] is None
    assert await _queued(db, rule) == []
    assert await notices.flush_queue(_later() + WINDOW * 2) == []


async def test_an_event_after_the_window_takes_the_queue_with_it(db, env):
    rule, cards, notice, sent, world = env
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    await repo.stamp_notice_sent(db, rule["id"], world.user.id, now=datetime.now(UTC) - WINDOW)
    out = await notices.send_or_queue(rule, [notice(2)])
    assert (out.sent, out.queued, out.cards) == (1, 0, 2)
    assert sent[1]["data"]["card_ids"] == [cards[1], cards[2]]
    assert await _queued(db, rule) == []


async def test_a_scan_sends_one_notification_per_person(db, env):
    rule, cards, notice, sent, world = env
    collector = notices.Collector()
    for i in range(3):
        collector.add(notice(i))
    collector.add(notice(0, user=world.other))
    out = await collector.flush(rule, dry_run=False)
    assert (out.sent, out.cards) == (2, 3)
    assert sorted(r["data"].get("count", 1) for r in sent) == [1, 3]
    assert await repo.last_notice_sent(db, rule["id"], world.other.id) is not None


async def test_a_summary_links_to_activity_only_for_who_may_open_it(db, env):
    rule, _, notice, sent, world = env
    await create_role(db, key="reader", label="Reader", permissions={"inventory.view": True})
    reader = await create_user(db, role="reader")
    collector = notices.Collector()
    for user in (world.user, reader):
        collector.add(notice(0, user=user))
        collector.add(notice(1, user=user))
    await collector.flush(rule, dry_run=False)
    links = {r["user_id"]: (r["data"]["open"], r["link"]) for r in sent}
    assert links == {
        world.user.id: ("detail", f"/admin/automations/activity?rule={rule['id']}"),
        reader.id: ("detail", None),
    }


async def test_a_single_card_keeps_its_link_without_the_activity_permission(db, env):
    rule, cards, notice, sent, _ = env
    await create_role(db, key="reader", label="Reader", permissions={"inventory.view": True})
    reader = await create_user(db, role="reader")
    await notices.send_or_queue(rule, [notice(0, user=reader)])
    assert [r["link"] for r in sent] == [f"/cards/{cards[0]}"]


async def test_a_dry_flush_counts_and_touches_nothing(db, env):
    rule, _, notice, sent, world = env
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    stamped = await repo.last_notice_sent(db, rule["id"], world.user.id)
    collector = notices.Collector()
    collector.add(notice(2))
    collector.add(notice(2, user=world.other))
    # A draft being tested has no row.
    out = await collector.flush({"id": "draft", "name": "Draft"}, dry_run=True)
    assert (out.sent, out.cards) == (2, 1)
    assert len(sent) == 1 and len(await _queued(db, rule)) == 1
    assert await repo.last_notice_sent(db, rule["id"], world.user.id) == stamped


async def test_a_scan_takes_the_queue_with_it(db, env):
    rule, cards, notice, sent, _ = env
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    collector = notices.Collector()
    collector.add(notice(2))
    await collector.flush(rule, dry_run=False)
    assert sent[1]["data"]["card_ids"] == [cards[1], cards[2]]
    assert await _queued(db, rule) == []


async def test_a_long_title_is_clipped_and_an_empty_one_is_the_rule_name(db, env):
    rule, _, notice, sent, world = env
    await notices.send_or_queue(rule, [notice(0, title="T" * 300, message="M" * 3000)])
    await notices.send_or_queue(rule, [notice(1, user=world.other, title="  ")])
    assert (len(sent[0]["title"]), len(sent[0]["message"])) == (200, 2000)
    assert sent[1]["title"] == "Rule"
    await notices.send_or_queue(rule, [notice(2, title="", message="M" * 3000)])
    row = (await db.execute(select(AutomationNotifyQueue))).scalar_one()
    assert row.title == "Rule" and len(row.message) == 2000


async def _viewer(db):
    """A user who reads Application and not Secret, and a Secret card."""
    await create_role(db, key="viewer", label="Viewer", permissions={"inventory.view": True})
    await create_card_type(
        db, key="Secret", label="Secret", role_permissions={"viewer": {"inventory.view": False}}
    )
    hidden = await create_card(db, card_type="Secret", name="Hidden thing")
    return await create_user(db, role="viewer"), str(hidden.id)


async def test_unreadable_cards_are_left_out_of_title_text_count_and_ids(db, env):
    rule, cards, notice, sent, _ = env
    viewer, hidden = await _viewer(db)
    collector = notices.Collector()
    for i in (0, 1):
        collector.add(notice(i, user=viewer, summary_title="{{count}} cards: {{cards}}"))
    collector.add(
        notice(2, user=viewer, card_id=hidden, card_name="Hidden thing", title="Hidden title")
    )
    out = await collector.flush(rule, dry_run=False)
    assert (out.sent, out.cards) == (1, 2)
    assert sent[0]["title"] == "2 cards: App 0, App 1"
    assert "Hidden" not in sent[0]["message"]
    assert sent[0]["data"]["count"] == 2
    assert sent[0]["data"]["card_ids"] == [cards[0], cards[1]]


async def test_nothing_readable_sends_and_stamps_nothing(db, env):
    rule, _, notice, sent, _ = env
    viewer, hidden = await _viewer(db)
    out = await notices.send_or_queue(rule, [notice(0, user=viewer, card_id=hidden)])
    assert (out.sent, out.queued) == (0, 0)
    collector = notices.Collector()
    collector.add(notice(0, user=viewer, card_id=hidden))
    assert (await collector.flush(rule, dry_run=False)).sent == 0
    assert sent == [] and await _queued(db, rule) == []
    assert await repo.last_notice_sent(db, rule["id"], viewer.id) is None


async def test_access_is_checked_when_sending_not_when_queueing(db, env):
    rule, cards, notice, sent, _ = env
    viewer, _ = await _viewer(db)
    await notices.send_or_queue(rule, [notice(0, user=viewer)])
    await notices.send_or_queue(rule, [notice(1, user=viewer)])
    await db.execute(update(Card).where(Card.id == uuid.UUID(cards[1])).values(type="Secret"))
    assert await notices.flush_queue(_later()) == []
    assert len(sent) == 1 and await _queued(db, rule) == []


@pytest.mark.parametrize(
    "lost",
    [{"is_active": False}, {"access_expires_at": datetime(2020, 1, 1, tzinfo=UTC)}],
    ids=["inactive", "expired"],
)
async def test_inactive_or_expired_person_gets_nothing(db, env, lost):
    rule, _, notice, sent, world = env
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    await db.execute(update(User).where(User.id == world.user.id).values(**lost))
    assert await notices.flush_queue(_later()) == []
    assert len(sent) == 1 and await _queued(db, rule) == []


async def test_window_zero_sends_every_event(db, env):
    rule, _, notice, sent, world = env
    await general_settings.set_keys(db, {"automations.notify_window_minutes": 0})
    for i in range(2):
        assert (await notices.send_or_queue(rule, [notice(i)])).sent == 1
    assert len(sent) == 2 and await _queued(db, rule) == []
    assert await repo.last_notice_sent(db, rule["id"], world.user.id) is not None


async def test_a_paused_rule_still_flushes_its_queue(db, env):
    rule, _, notice, sent, _ = env
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    await repo.set_enabled(db, rule["id"], False, None)
    assert [f.people for f in await notices.flush_queue(_later())] == [1]
    assert len(sent) == 2


async def test_a_lost_claim_only_inserts_the_new_notice(db, env, monkeypatch):
    rule, cards, notice, sent, world = env
    old = datetime(2026, 1, 1, tzinfo=UTC)
    await notices.send_or_queue(rule, [notice(0)])
    await notices.send_or_queue(rule, [notice(1)])
    await db.execute(update(AutomationNotifyQueue).values(created_at=old))
    await repo.stamp_notice_sent(db, rule["id"], world.user.id, now=old)

    async def lost(*args, **kwargs):
        return False

    monkeypatch.setattr(repo, "claim_quiet_period", lost)
    out = await notices.send_or_queue(rule, [notice(2)])
    assert (out.sent, out.queued) == (0, 1) and len(sent) == 1
    rows = (await db.execute(select(AutomationNotifyQueue))).scalars().all()
    ages = {str(r.card_id): r.created_at == old for r in rows}
    assert ages == {cards[1]: True, cards[2]: False}
    assert await db.scalar(select(func.count()).select_from(AutomationNotifyQueue)) == 2


async def test_one_failing_person_does_not_stop_the_others(db, env, monkeypatch):
    rule, _, notice, sent, world = env
    real = gateway.readable_for

    async def flaky(session, user_id, card_ids):
        if user_id == str(world.user.id):
            raise RuntimeError("boom")
        return await real(session, user_id, card_ids)

    monkeypatch.setattr(gateway, "readable_for", flaky)
    out = await notices.send_or_queue(rule, [notice(0), notice(0, user=world.other)])
    assert out.sent == 1 and [r["user_id"] for r in sent] == [world.other.id]
    collector = notices.Collector()
    collector.add(notice(1))
    collector.add(notice(1, user=world.other))
    assert (await collector.flush(rule, dry_run=False)).sent == 1


async def test_a_flush_for_a_deleted_rule_does_nothing(db, env):
    rule, _, notice, sent, _ = env
    collector = notices.Collector()
    collector.add(notice(0))
    await repo.delete_rule(db, rule["id"])
    assert (await collector.flush(rule, dry_run=False)).sent == 0
    out = await notices.send_or_queue(rule, [notice(1)])
    assert (out.sent, out.queued) == (0, 0) and sent == []


# --- concurrency: real sessions ------------------------------------------------


@pytest.fixture
async def live(test_engine, monkeypatch):
    """A committed rule, person and two cards, and real sessions for the delivery."""
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    monkeypatch.setattr(notices, "async_session", sessions)
    sent = _record(monkeypatch)
    role = f"r{uuid.uuid4().hex[:10]}"
    async with sessions() as db:
        await create_role(db, key=role, label=role, is_system=False)
        user = await create_user(db, role=role)
        rule = await _rule(db)
        cards = [await create_card(db, name=f"Live {i}") for i in range(2)]
        await db.commit()

    def notice(i: int) -> Notice:
        return Notice(str(user.id), str(cards[i].id), f"Live {i}", f"Live {i} changed", "m")

    try:
        yield sessions, rule, user, notice, sent
    finally:
        async with sessions() as db:
            await repo.delete_rule(db, rule["id"])
            await db.execute(delete(Card).where(Card.id.in_([c.id for c in cards])))
            await db.execute(delete(User).where(User.id == user.id))
            await db.execute(delete(Role).where(Role.key == role))
            await db.commit()


async def test_two_concurrent_events_send_once(live, monkeypatch):
    sessions, rule, _, notice, sent = live
    real = gateway.readable_for
    both = asyncio.Barrier(2)

    async def together(db, user_id, card_ids):
        await both.wait()
        return await real(db, user_id, card_ids)

    monkeypatch.setattr(gateway, "readable_for", together)
    async with asyncio.timeout(20):
        results = await asyncio.gather(
            notices.send_or_queue(rule, [notice(0)]), notices.send_or_queue(rule, [notice(1)])
        )
    assert sorted((r.sent, r.queued) for r in results) == [(0, 1), (1, 0)]
    assert len(sent) == 1
    async with sessions() as db:
        assert len(await _queued(db, rule)) == 1


async def test_an_event_during_the_tick_flush_is_sent_once(live, monkeypatch):
    sessions, rule, user, notice, sent = live
    async with sessions() as db:
        await repo.enqueue_notice(
            db,
            rule_id=rule["id"],
            user_id=user.id,
            card_id=notice(0).card_id,
            card_name="Live 0",
            title="Live 0 changed",
            message="m",
            summary_title=None,
        )
        await db.commit()
    real = repo.delete_queued
    claimed, release = asyncio.Event(), asyncio.Event()

    async def held(db, ids):
        claimed.set()
        await release.wait()
        await real(db, ids)

    monkeypatch.setattr(repo, "delete_queued", held)
    async with asyncio.timeout(20):
        tick = asyncio.create_task(notices.flush_queue(datetime.now(UTC)))
        await claimed.wait()
        event = asyncio.create_task(notices.send_or_queue(rule, [notice(1)]))
        await asyncio.sleep(0.5)  # the event now waits on the tick's claim
        assert not event.done()
        release.set()
        flushed, out = await asyncio.gather(tick, event)
    assert [f.people for f in flushed] == [1] and (out.sent, out.queued) == (0, 1)
    assert [r["title"] for r in sent] == ["Live 0 changed"]
    async with sessions() as db:
        assert await _queued(db, rule) == [notice(1).card_id]


async def test_a_title_is_one_line_and_the_message_keeps_its_own(db, env):
    rule, _, notice, sent, _ = env
    await notices.send_or_queue(rule, [notice(0, title="A\r\nBcc: x\x00\ty ", message="1\n2")])
    assert (sent[0]["title"], sent[0]["message"]) == ("A Bcc: x y", "1\n2")


def test_a_summary_title_is_one_line():
    rule = {"id": "r-1", "name": "Two\nlines"}
    c = compose(rule, [_notice(1, summary_title=None), _notice(2, summary_title=None)])
    assert c.title == "Two lines (2)"


async def test_the_window_setting_refuses_a_boolean(db, world):
    with pytest.raises(ValueError):
        await automation_settings.save({"notify_window_minutes": True}, db=db)


def test_a_line_break_in_a_name_adds_no_line_to_a_summary():
    rule = {"id": "r", "name": "R"}
    surveys = [
        notices.SurveyNotice("u", "s-1", "A\nB", "", "m"),
        notices.SurveyNotice("u", "s-2", "C", "late:\n• D", "m"),
    ]
    assert notices.compose_surveys(rule, surveys).message.split("\n") == [
        "A B, C",
        "• A B",
        "• late: • D",
    ]
    cards = [_notice(1, card_name="A\nB", title=""), _notice(2, card_name="C", title="")]
    assert compose(rule, cards).message.split("\n") == ["A B, C", "• A B", "• C"]


# --- rules about surveys -------------------------------------------------------

SURVEY_URL = "/admin/surveys"


def _survey_notice(user, i: int, **kw) -> notices.SurveyNotice:
    base = {
        "user_id": str(user.id),
        "survey_id": f"s-{i}",
        "survey_name": f"Survey {i}",
        "title": f"Survey {i} is late",
        "message": f"About {i}.",
        "summary_title": "{{rule.name}}: {{count}} ({{surveys}})",
    }
    return notices.SurveyNotice(**{**base, **kw})


async def _survey_flush(db, *owed, dry_run=False):
    rule = await repo.insert_rule(
        db,
        data={
            "name": "Chase",
            "description": "",
            "subject_type": "__surveys__",
            "enabled": True,
            "definition": {},
        },
        user_id=None,
    )
    collector = notices.Collector()
    for notice in owed:
        collector.add(notice)
    return rule, await collector.flush(rule, dry_run=dry_run)


@pytest.fixture
async def people(db, rules_env):
    await create_role(db, key="admin", label="Admin")
    await create_role(db, key="plain", label="Plain", permissions={}, is_system=False)
    return (
        await create_user(db, role="admin", display_name="Ada"),
        await create_user(db, role="plain", display_name="Pat"),
    )


async def test_a_survey_notice_needs_surveys_manage(db, people, bell):
    ada, pat = people
    rule, out = await _survey_flush(db, _survey_notice(ada, 1), _survey_notice(pat, 1))
    assert (out.sent, out.cards) == (1, 1)
    (row,) = bell
    assert row["user_id"] == ada.id and row["card_id"] is None
    assert (row["title"], row["link"]) == ("Survey 1 is late", f"{SURVEY_URL}/s-1/results")
    assert row["data"] == {"rule_id": rule["id"], "survey_ids": ["s-1"], "survey_id": "s-1"}


async def test_several_surveys_are_one_notification(db, people, bell):
    ada, _ = people
    rule, out = await _survey_flush(db, _survey_notice(ada, 1), _survey_notice(ada, 2))
    assert (out.sent, out.cards) == (1, 2)
    (row,) = bell
    assert row["title"] == "Chase: 2 (Survey 1, Survey 2)"
    assert row["message"].split("\n") == [
        "Survey 1, Survey 2",
        "• Survey 1 is late",
        "• Survey 2 is late",
    ]
    assert row["link"] == SURVEY_URL
    assert row["data"] == {"rule_id": rule["id"], "survey_ids": ["s-1", "s-2"]}


def test_a_long_survey_summary_keeps_whole_lines_and_its_count():
    owed = [
        notices.SurveyNotice("u", f"s-{i}", f"Survey {i}", f"{i:02d} " + "x" * 197, "m")
        for i in range(11)
    ]
    message = notices.compose_surveys({"id": "r", "name": "R"}, owed).message
    _, *lines, last = message.split("\n")
    assert len(message) <= notices.MAX_MESSAGE
    assert lines == [f"• {n.title}" for n in owed[: len(lines)]]
    assert last == f"+{11 - len(lines)}"


async def test_a_survey_notice_is_never_queued(db, people, bell):
    ada, _ = people
    await _survey_flush(db, _survey_notice(ada, 1))
    await _survey_flush(db, _survey_notice(ada, 1))
    assert len(bell) == 2
    assert await db.scalar(select(func.count()).select_from(AutomationNotifyQueue)) == 0


async def test_a_test_run_counts_who_would_be_told_about_surveys(db, people, bell):
    ada, pat = people
    _, out = await _survey_flush(db, _survey_notice(ada, 1), _survey_notice(pat, 1), dry_run=True)
    assert (out.sent, out.cards, bell) == (1, 1, [])
