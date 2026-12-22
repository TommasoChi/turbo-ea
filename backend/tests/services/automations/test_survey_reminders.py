"""A rule about surveys reminds the people who have not answered."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.automation_hold import AutomationHold
from app.models.automation_survey_reminder import AutomationSurveyReminder
from app.models.mutation_batch import MutationBatch
from app.models.survey import Survey, SurveyResponse
from app.services import notification_service, survey_service
from app.services.automations import engine, gateway, survey_reminders
from app.services.automations import repository as repo
from tests.conftest import create_card, create_role, create_user
from tests.services.automations.test_engine import _count, _rule, _runs

REMIND = {
    "kind": "remind_survey",
    "title_template": "{{count}} waiting",
    "message_template": "{{rule.name}}: {{surveys}} on {{today}}",
}
SENT = datetime(2026, 12, 7, 8, 0, 0, 900000, tzinfo=UTC)  # a Monday
NEXT_MONDAY = datetime(2026, 12, 14, 8, 0, 0, 500000, tzinfo=UTC)
TODAY = date(2026, 12, 22)


async def _survey(db, name="Q4", *, sent_at=SENT, asked=(), status="active") -> Survey:
    survey = Survey(name=name, target_type_key="Application", status=status, sent_at=sent_at)
    db.add(survey)
    await db.flush()
    for card, user in asked:
        db.add(SurveyResponse(survey_id=survey.id, card_id=card.id, user_id=user.id))
    await db.flush()
    return survey


async def _blind(db, name="No Access"):
    await create_role(db, key="blind", label="Blind", permissions={}, is_system=False)
    return await create_user(db, role="blind", display_name=name)


async def _flush(surveys, *, now=NEXT_MONDAY, action=REMIND, dry_run=False):
    rule = {"id": "r-1", "name": "Chase"}
    ids = [str(s.id) for s in surveys]
    return await survey_reminders.flush(rule, action, ids, dry_run=dry_run, now=now)


async def _counts(db) -> dict[tuple[str, str], int]:
    rows = await db.execute(
        select(
            AutomationSurveyReminder.survey_id,
            AutomationSurveyReminder.user_id,
            AutomationSurveyReminder.reminders,
        )
    )
    return {(str(s), str(u)): n for s, u, n in rows}


async def _remind_rule(db, **kw):
    return await _rule(
        db,
        trigger="schedule",
        extra_trigger={"cron": "0 8 * * 1"},
        subject_type="__surveys__",
        actions_=[REMIND],
        once=False,
        name="Chase",
        **kw,
    )


def _done(people, requests, surveys):
    return {"people": people, "requests": requests, "surveys": surveys}


# ── compose ──────────────────────────────────────────────────────────────


def _item(survey_id="s-1", name="Q4", card_id="c-1"):
    return {"survey_id": survey_id, "survey_name": name, "card_id": card_id, "user_id": "u-1"}


def test_one_request_links_to_its_answer_form():
    out = survey_reminders.compose({"id": "r-1", "name": "Chase"}, REMIND, [_item()], TODAY)
    assert out == {
        "title": "1 waiting",
        "message": "Chase: Q4 on 2026-12-22",
        "link": "/surveys/s-1/respond/c-1",
        "card_id": "c-1",
        "data": {"rule_id": "r-1", "survey_id": "s-1"},
    }


def test_several_requests_name_the_surveys_and_no_card():
    items = [_item(), _item(card_id="c-2"), _item("s-2", "Q3", "c-3")]
    out = survey_reminders.compose({"id": "r-1", "name": "Chase"}, REMIND, items, TODAY)
    assert (out["title"], out["message"]) == ("3 waiting", "Chase: Q4, Q3 on 2026-12-22")
    assert (out["link"], out["card_id"]) == ("/todos?tab=surveys", None)
    assert out["data"] == {"rule_id": "r-1", "survey_ids": ["s-1", "s-2"]}


def test_the_texts_are_cut_and_the_title_is_one_line():
    action = {"title_template": "a\nb" * 200, "message_template": "m" * 3000}
    out = survey_reminders.compose({"id": "r", "name": "R"}, action, [_item()], TODAY)
    assert "\n" not in out["title"] and len(out["title"]) == 200
    assert len(out["message"]) == 2000
    blank = survey_reminders.compose(
        {"id": "r", "name": "R"}, {"title_template": "{{card.name}}"}, [_item()], TODAY
    )
    assert blank["title"] == "R"


# ── flush ────────────────────────────────────────────────────────────────


async def test_a_weekly_rule_reminds_every_week(db, world, bell):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user)])
    for week in (0, 1):
        out = await _flush([survey], now=NEXT_MONDAY + timedelta(weeks=week))
        assert (out.kind, out.state, out.code) == ("survey_reminder", "done", "reminders_sent")
        assert out.params == _done(1, 1, 1)
    assert len(bell) == 2
    assert await _counts(db) == {(str(survey.id), str(world.user.id)): 2}


async def test_a_reminder_waits_for_after_days_and_stops_at_max(db, world, bell):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user)])
    action = {**REMIND, "after_days": 8, "max_reminders": 1}
    assert (await _flush([survey], action=action)).code == "nobody_to_remind"
    later = NEXT_MONDAY + timedelta(days=1)
    assert (await _flush([survey], action=action, now=later)).code == "reminders_sent"
    far = later + timedelta(days=30)
    assert (await _flush([survey], action=action, now=far)).code == "nobody_to_remind"
    assert len(bell) == 1


async def test_one_reminder_per_person_for_all_surveys(db, world, bell):
    a, b = [await create_card(db, name=n) for n in ("A", "B")]
    one = await _survey(db, "One", asked=[(a, world.user), (b, world.other)])
    two = await _survey(db, "Two", asked=[(b, world.user)])
    out = await _flush([one, two])
    assert out.params == _done(2, 3, 2)
    mine = next(r for r in bell if r["user_id"] == world.user.id)
    assert (mine["title"], mine["card_id"], mine["link"]) == (
        "2 waiting",
        None,
        "/todos?tab=surveys",
    )
    theirs = next(r for r in bell if r["user_id"] == world.other.id)
    assert (theirs["card_id"], theirs["link"]) == (b.id, f"/surveys/{one.id}/respond/{b.id}")


async def test_the_reminder_has_its_own_notification_type(db, world, monkeypatch):
    seen: list = []

    async def fake(recipients, *, notif_type, **kw):
        seen.append(notif_type)
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    card = await create_card(db, name="Billing")
    await _flush([await _survey(db, asked=[(card, world.user)])])
    assert seen == ["automation_survey_reminder"]


async def test_a_card_the_person_cannot_open_is_not_counted(db, world, bell):
    a, b = [await create_card(db, name=n) for n in ("A", "B")]
    blind = await _blind(db)
    survey = await _survey(db, asked=[(a, blind), (b, world.user)])
    assert (await _flush([survey])).params == _done(1, 1, 1)
    assert [r["user_id"] for r in bell] == [world.user.id]
    assert list(await _counts(db)) == [(str(survey.id), str(world.user.id))]


async def test_unopenable_requests_do_not_block_the_newer_ones(db, world, bell, monkeypatch):
    monkeypatch.setattr(survey_reminders, "PAGE_SIZE", 2)
    monkeypatch.setattr(survey_reminders, "REQUEST_LIMIT", 2)
    blind = await _blind(db)
    cards = [await create_card(db, name=n) for n in "ABCD"]
    old = [
        await _survey(db, f"Old {i}", sent_at=SENT - timedelta(days=3 - i), asked=[(c, blind)])
        for i, c in enumerate(cards[:3])
    ]
    new = await _survey(db, "New", asked=[(cards[3], world.user)])
    out = await _flush([*old, new])
    assert out.params == _done(1, 1, 1)
    assert [r["user_id"] for r in bell] == [world.user.id]


@pytest.mark.parametrize(("asked", "limited"), [(2, False), (3, True)])
async def test_one_openable_request_too_many_says_so(db, world, bell, monkeypatch, asked, limited):
    monkeypatch.setattr(survey_reminders, "PAGE_SIZE", 2)
    monkeypatch.setattr(survey_reminders, "REQUEST_LIMIT", 2)
    cards = [await create_card(db, name=n) for n in "ABC"[:asked]]
    survey = await _survey(db, asked=[(c, world.user) for c in cards])
    out = await _flush([survey])
    assert out.params == {**_done(1, 2, 1), **({"limited": True} if limited else {})}


async def test_inactive_or_expired_gets_nothing_and_claims_nothing(db, world, bell):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user), (card, world.other)])
    world.user.is_active = False
    world.other.access_expires_at = datetime.now(UTC) - timedelta(days=1)
    await db.flush()
    out = await _flush([survey], now=datetime.now(UTC) + timedelta(days=30))
    assert out.code == "nobody_to_remind" and bell == [] and await _counts(db) == {}


async def test_access_lost_between_the_read_and_the_send_claims_nothing(
    db, world, bell, monkeypatch
):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user)])
    real, calls = gateway.readable_for, []

    async def once(db_, user_id, card_ids):
        calls.append(user_id)
        return await real(db_, user_id, card_ids) if len(calls) == 1 else set()

    monkeypatch.setattr(gateway, "readable_for", once)
    out = await _flush([survey])
    assert out.code == "nobody_to_remind" and bell == [] and await _counts(db) == {}


async def test_run_now_after_the_schedule_sends_nothing(db, world, bell):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user)])
    await _flush([survey])
    again = await _flush([survey], now=NEXT_MONDAY + timedelta(hours=2))
    assert (again.state, again.code, len(bell)) == ("done", "nobody_to_remind", 1)


async def test_a_failing_person_does_not_stop_the_others(db, world, monkeypatch, caplog):
    sent: list = []

    async def fake(recipients, **kw):
        if recipients[0]["user_id"] == world.user.id:
            raise RuntimeError("smtp down")
        sent.extend(recipients)
        return len(recipients)

    monkeypatch.setattr(notification_service, "deliver_notification_batch", fake)
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user), (card, world.other)])
    with caplog.at_level(logging.ERROR):
        out = await _flush([survey])
    assert [r["user_id"] for r in sent] == [world.other.id]
    assert (out.state, out.code, out.params) == ("failed", "unexpected_error", _done(1, 1, 1))
    assert "smtp down" in caplog.text
    # Claimed before the send, so the failed reminder is never sent twice.
    sid = str(survey.id)
    assert await _counts(db) == {(sid, str(u.id)): 1 for u in (world.user, world.other)}


async def test_a_reminder_claimed_meanwhile_is_not_sent_again(db, world, bell, monkeypatch):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user)])
    real, calls = gateway.readable_for, []

    async def compete(db_, user_id, card_ids):
        calls.append(user_id)
        if len(calls) == 2:  # after the due read, before this claim
            await repo.claim_reminders(
                db_, user_id, [survey.id], now=NEXT_MONDAY, before=SENT, max_reminders=3
            )
        return await real(db_, user_id, card_ids)

    monkeypatch.setattr(gateway, "readable_for", compete)
    out = await _flush([survey])
    assert out.code == "nobody_to_remind" and bell == []
    assert await _counts(db) == {(str(survey.id), str(world.user.id)): 1}


async def test_a_crash_of_the_whole_flush_is_a_failed_delivery(db, world, monkeypatch):
    async def boom(*a, **kw):
        raise RuntimeError("db gone")

    monkeypatch.setattr(survey_reminders.repository, "due_survey_requests", boom)
    out = await _flush([await _survey(db)])
    assert (out.state, out.code) == ("failed", "unexpected_error")


async def test_a_test_run_claims_nothing_and_counts_the_same_people(db, world, bell):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, asked=[(card, world.user), (card, world.other)])
    out = await _flush([survey], dry_run=True)
    assert (out.code, out.params) == ("reminders_sent", _done(2, 2, 1))
    assert bell == [] and await _counts(db) == {}


# ── scans ────────────────────────────────────────────────────────────────


def _now() -> datetime:
    return datetime.now(UTC)


async def _old(days=10) -> datetime:
    return _now() - timedelta(days=days)


async def test_a_survey_rule_walks_the_active_surveys_only(db, world, bell):
    card = await create_card(db, name="Billing")
    live = await _survey(db, "Live", sent_at=await _old(), asked=[(card, world.user)])
    await _survey(db, "Closed", sent_at=await _old(), status="closed")
    await _survey(db, "Draft", sent_at=None, status="draft")
    rule = await _remind_rule(db)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert (result.scanned, result.fired, result.failed, result.truncated) == (1, 1, 0, False)
    assert result.counters == {"reminder_surveys": 1, "reminded": 1}
    assert result.deliveries == [
        {
            "kind": "survey_reminder",
            "state": "done",
            "code": "reminders_sent",
            "params": _done(1, 1, 1),
        }
    ]
    rows = {r.trigger_kind: r for r in await _runs(db)}
    per_survey, delivery = rows["schedule"], rows["survey_reminder"]
    assert (per_survey.subject_id, per_survey.subject_type, per_survey.subject_name) == (
        live.id,
        "__surveys__",
        "Live",
    )
    assert per_survey.summary["actions"][0]["code"] == "survey_reminder_added"
    assert (delivery.subject_id, delivery.subject_type) == (None, "__surveys__")
    assert delivery.summary == {"code": "reminders_sent", **_done(1, 1, 1)}


async def test_a_survey_rule_reads_its_conditions(db, world, bell):
    await _survey(db, "Fresh", sent_at=_now())
    await _survey(db, "Waiting", sent_at=await _old())
    old = {"mode": "all", "members": [{"field": "sent_days_ago", "op": "gte", "value": 7}]}
    result = await engine.scan(await _remind_rule(db, conditions=old), trigger_kind="schedule")
    assert (result.scanned, result.matched) == (2, 1)


async def test_a_survey_rule_opens_no_batch_and_holds_nothing(db, world, bell):
    card = await create_card(db, name="Billing")
    await _survey(db, sent_at=await _old(), asked=[(card, world.user)])
    # A stored rule that says once per card still holds nothing.
    rule = await _rule(
        db,
        trigger="schedule",
        subject_type="__surveys__",
        actions_=[REMIND],
        once=True,
        extra_trigger={"cron": "0 8 * * 1"},
    )
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.batch_ids == []
    assert await _count(db, MutationBatch) == 0 and await _count(db, AutomationHold) == 0


@pytest.mark.parametrize(("made", "note"), [(2, None), (3, "survey_scan_limit")])
async def test_more_surveys_than_a_scan_checks_says_so(db, world, bell, monkeypatch, made, note):
    monkeypatch.setattr(engine, "SURVEY_SCAN_LIMIT", 2)
    for i in range(made):
        await _survey(db, f"S{i}", sent_at=await _old(10 + i))
    result = await engine.scan(await _remind_rule(db), trigger_kind="schedule")
    assert (result.scanned, result.note, result.truncated) == (2, note, False)


@pytest.mark.parametrize("what", ["answered", "closed"])
async def test_what_changes_during_the_scan_is_not_chased(db, world, bell, monkeypatch, what):
    card = await create_card(db, name="Billing")
    survey = await _survey(db, sent_at=await _old(), asked=[(card, world.user)])
    real = gateway.active_surveys

    async def then_change(limit):
        listed = await real(limit)
        if what == "closed":
            survey.status = "closed"
        else:
            response = (await db.execute(select(SurveyResponse))).scalar_one()
            response.status = "completed"
        await db.flush()
        return listed

    monkeypatch.setattr(gateway, "active_surveys", then_change)
    result = await engine.scan(await _remind_rule(db), trigger_kind="schedule")
    assert result.fired == 1 and bell == []
    assert result.deliveries[0]["code"] == "nobody_to_remind"


@pytest.mark.parametrize("what", ["answered", "closed", "deleted"])
async def test_a_request_no_longer_open_after_the_read_is_left_out(
    db, world, bell, monkeypatch, what
):
    card = await create_card(db, name="Billing")
    gone = await _survey(db, "Gone", asked=[(card, world.user)])
    kept = await _survey(db, "Kept", asked=[(card, world.user)])
    real = survey_reminders._due

    async def then_change(*args, **kwargs):
        due = await real(*args, **kwargs)
        if what == "deleted":
            await survey_service.delete_survey(db, gone)
        elif what == "closed":
            gone.status = "closed"
        else:
            response = await db.scalar(
                select(SurveyResponse).where(SurveyResponse.survey_id == gone.id)
            )
            response.status = "completed"
        await db.flush()
        return due

    monkeypatch.setattr(survey_reminders, "_due", then_change)
    out = await _flush([gone, kept])
    assert (out.code, out.params) == ("reminders_sent", _done(1, 1, 1))
    assert [r["data"]["survey_id"] for r in bell] == [str(kept.id)]
    assert await _counts(db) == {(str(kept.id), str(world.user.id)): 1}


async def test_a_failed_reminder_marks_the_rule_failed(db, world, monkeypatch):
    async def boom(*a, **kw):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(notification_service, "deliver_notification_batch", boom)
    card = await create_card(db, name="Billing")
    await _survey(db, sent_at=await _old(), asked=[(card, world.user)])
    rule = await _remind_rule(db)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert result.failed == 1
    assert (await repo.get_rule(db, rule["id"]))["last_outcome"] == "failed"


async def test_the_reminder_limit_is_a_note(db, world, bell, monkeypatch):
    monkeypatch.setattr(survey_reminders, "REQUEST_LIMIT", 1)
    cards = [await create_card(db, name=n) for n in "AB"]
    await _survey(db, sent_at=await _old(), asked=[(c, world.user) for c in cards])
    result = await engine.scan(await _remind_rule(db), trigger_kind="schedule")
    assert result.note == "reminder_limit"


async def test_a_test_run_of_a_survey_rule_writes_nothing(db, world, bell):
    card = await create_card(db, name="Billing")
    await _survey(db, sent_at=await _old(), asked=[(card, world.user)])
    rule = await _remind_rule(db)
    result = await engine.scan(rule, trigger_kind="test_run", dry_run=True)
    assert result.counters["reminded"] == 1
    assert await _runs(db) == [] and bell == [] and await _counts(db) == {}


async def test_a_rule_deleted_mid_scan_sends_no_reminder(db, world, bell, monkeypatch):
    card = await create_card(db, name="Billing")
    await _survey(db, sent_at=await _old(), asked=[(card, world.user)])
    rule = await _remind_rule(db)

    async def gone(db_, rule_id):
        return None

    monkeypatch.setattr(repo, "get_rule", gone)
    result = await engine.scan(rule, trigger_kind="schedule")
    assert bell == [] and result.deliveries == []


# ── gateway ──────────────────────────────────────────────────────────────


async def test_active_surveys_are_counted_newest_first(db, world):
    a, b = [await create_card(db, name=n) for n in "AB"]
    old = await _survey(db, "Old", sent_at=SENT, asked=[(a, world.user), (b, world.user)])
    new = await _survey(db, "New", sent_at=NEXT_MONDAY)
    (await db.execute(select(SurveyResponse))).scalars().first().status = "applied"
    await db.flush()
    first, second = await gateway.active_surveys(10)
    assert (first.id, first.requests, first.answered, first.people) == (str(new.id), 0, 0, 0)
    assert second == gateway.SurveyData(
        str(old.id), "Old", "Application", SENT, requests=2, answered=1, people=1
    )
    assert [s.name for s in await gateway.active_surveys(1)] == ["New"]


async def test_who_can_manage_surveys(db, world):
    viewer = await _blind(db)
    assert await gateway.can_manage_surveys(db, str(world.user.id)) is True
    assert await gateway.can_manage_surveys(db, str(viewer.id)) is False
    world.user.access_expires_at = datetime.now(UTC) - timedelta(days=1)
    world.other.is_active = False
    await db.flush()
    assert await gateway.can_manage_surveys(db, str(world.user.id)) is False
    assert await gateway.can_manage_surveys(db, str(world.other.id)) is False
