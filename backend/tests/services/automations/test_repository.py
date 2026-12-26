"""The Automations repository: rules, runs and holds, one function each, on the real database."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.automation_hold import AutomationHold
from app.models.automation_notify_queue import AutomationNotifyQueue
from app.models.automation_notify_state import AutomationNotifyState
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun
from app.models.automation_survey_reminder import AutomationSurveyReminder
from app.models.survey import Survey, SurveyResponse
from app.models.user import User
from app.services.automations import repository as repo
from app.services.card_read_scope import CardReadScope
from tests.conftest import create_card, create_card_type, create_user

DEFINITION = {"trigger": {"kind": "card_created"}, "conditions": None, "actions": [], "options": {}}

RULE_KEYS = {
    "id",
    "name",
    "description",
    "subject_type",
    "enabled",
    "definition",
    "template_key",
    "last_run_at",
    "last_outcome",
    "created_at",
    "updated_at",
    "created_by",
    "updated_by",
}
RUN_KEYS = {
    "id",
    "rule_id",
    "rule_name",
    "subject_id",
    "subject_type",
    "subject_name",
    "trigger_kind",
    "state",
    "batch_id",
    "execution_id",
    "summary",
    "error",
    "started_at",
    "finished_at",
}


def _data(name="Rule", **extra):
    return {
        "name": name,
        "description": "d",
        "subject_type": "Application",
        "enabled": False,
        "definition": DEFINITION,
        **extra,
    }


def _hiding(*types: str) -> CardReadScope:
    return CardReadScope(
        role_key="reader",
        wildcard=False,
        base_view=True,
        denied_types=frozenset(types),
        allowed_types=frozenset(),
        stakeholder_card_ids=frozenset(),
    )


async def _run(
    db, rule_id, *, subject_id=None, subject_type=None, execution_id=None, state="done", at=None
):
    if subject_id is not None and subject_type is None:
        subject_type = "Application"
    run_id = await repo.open_run(
        db,
        rule_id=rule_id,
        execution_id=execution_id or uuid.uuid4(),
        subject_id=subject_id,
        subject_type=subject_type,
        subject_name="n",
        trigger_kind="card_created",
    )
    await repo.close_run(db, run_id, state=state, summary={}, error=None, batch_id=None)
    if at is not None:
        row = await db.get(AutomationRun, run_id)
        row.started_at = at
        await db.flush()
    return run_id


def _ids(rows):
    return [r["id"] for r in rows]


async def test_insert_rule_returns_the_rule_dict(db):
    user = await create_user(db)
    rule = await repo.insert_rule(db, data=_data(template_key="t1"), user_id=user.id)
    assert set(rule) == RULE_KEYS
    assert rule["name"] == "Rule" and rule["enabled"] is False
    assert rule["definition"] == DEFINITION and rule["template_key"] == "t1"
    assert rule["created_by"] == str(user.id) == rule["updated_by"]
    assert rule["last_run_at"] is None and isinstance(rule["created_at"], str)


async def test_get_rule_and_unknown_id(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    assert (await repo.get_rule(db, rule["id"]))["id"] == rule["id"]
    assert (await repo.get_rule(db, uuid.UUID(rule["id"])))["id"] == rule["id"]
    assert await repo.get_rule(db, uuid.uuid4()) is None


async def test_list_rules_filters_by_enabled_and_orders_by_name(db):
    await repo.insert_rule(db, data=_data("B", enabled=True), user_id=None)
    await repo.insert_rule(db, data=_data("A"), user_id=None)
    assert [r["name"] for r in await repo.list_rules(db)] == ["A", "B"]
    assert [r["name"] for r in await repo.list_rules(db, enabled=True)] == ["B"]
    assert [r["name"] for r in await repo.list_rules(db, enabled=False)] == ["A"]


async def test_update_rule_changes_the_given_fields_and_stamps_the_editor(db):
    creator = await create_user(db)
    editor = await create_user(db)
    rule = await repo.insert_rule(db, data=_data(), user_id=creator.id)
    new_def = {**DEFINITION, "options": {"once": True}}
    out = await repo.update_rule(
        db, rule["id"], data={"name": "New", "definition": new_def}, user_id=editor.id
    )
    assert out["name"] == "New" and out["definition"] == new_def
    assert out["description"] == "d"
    assert out["created_by"] == str(creator.id) and out["updated_by"] == str(editor.id)
    assert await repo.update_rule(db, uuid.uuid4(), data={"name": "x"}, user_id=None) is None


async def test_set_enabled_flips_the_flag(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    assert (await repo.set_enabled(db, rule["id"], True, None))["enabled"] is True
    assert (await repo.set_enabled(db, rule["id"], False, None))["enabled"] is False
    assert await repo.set_enabled(db, uuid.uuid4(), True, None) is None


async def test_stamp_rule_outcome_sets_time_and_outcome(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    await repo.stamp_rule_outcome(db, rule["id"], "failed")
    got = await repo.get_rule(db, rule["id"])
    assert got["last_outcome"] == "failed" and got["last_run_at"] is not None


async def _age(db, rule_id):
    past = datetime(2020, 1, 1, tzinfo=UTC)
    await db.execute(
        update(AutomationRule)
        .where(AutomationRule.id == uuid.UUID(rule_id))
        .values(updated_at=past)
    )
    return past.isoformat()


async def test_stamp_rule_outcome_leaves_updated_at_alone(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    past = await _age(db, rule["id"])
    await repo.stamp_rule_outcome(db, rule["id"], "done")
    assert (await repo.get_rule(db, rule["id"]))["updated_at"] == past


async def test_update_rule_moves_updated_at(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    past = await _age(db, rule["id"])
    await repo.update_rule(db, rule["id"], data={"name": "N"}, user_id=None)
    assert (await repo.get_rule(db, rule["id"]))["updated_at"] != past


async def test_delete_rule_cascades_runs_and_holds(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    keep = await repo.insert_rule(db, data=_data("Keep"), user_id=None)
    card = await create_card(db)
    run_id = await _run(db, rule["id"], subject_id=card.id)
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=run_id)
    await repo.record_hold(db, keep["id"], card.id, fingerprint="f", episode="e", run_id=None)
    assert await repo.delete_rule(db, rule["id"]) is True
    assert await repo.get_rule(db, rule["id"]) is None
    db.expire_all()
    assert (await db.execute(select(AutomationRun))).scalars().all() == []
    holds = (await db.execute(select(AutomationHold))).scalars().all()
    assert [str(h.rule_id) for h in holds] == [keep["id"]]
    assert await repo.delete_rule(db, rule["id"]) is False


async def test_open_and_close_run(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    card = await create_card(db)
    execution = uuid.uuid4()
    batch = uuid.uuid4()
    run_id = await repo.open_run(
        db,
        rule_id=rule["id"],
        execution_id=execution,
        subject_id=card.id,
        subject_type="Application",
        subject_name="x" * 600,
        trigger_kind="card_created",
    )
    assert isinstance(run_id, uuid.UUID)
    opened = await repo.get_run(db, run_id)
    assert opened["state"] == "running" and opened["finished_at"] is None
    assert len(opened["subject_name"]) == 500
    await repo.close_run(
        db, run_id, state="failed", summary={"n": 1}, error="e" * 5000, batch_id=batch
    )
    got = await repo.get_run(db, run_id)
    assert set(got) == RUN_KEYS
    assert got["state"] == "failed" and got["summary"] == {"n": 1}
    assert len(got["error"]) == 4000 and got["batch_id"] == str(batch)
    assert got["rule_name"] == "Rule" and got["execution_id"] == str(execution)
    assert got["subject_id"] == str(card.id) and got["finished_at"] is not None
    assert got["subject_type"] == "Application"


async def test_list_runs_filters_orders_and_limits(db):
    a = await repo.insert_rule(db, data=_data("A"), user_id=None)
    b = await repo.insert_rule(db, data=_data("B"), user_id=None)
    card = await create_card(db)
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    old = await _run(db, a["id"], subject_id=card.id, at=t0)
    new = await _run(db, a["id"], state="failed", at=t0 + timedelta(hours=1))
    other = await _run(db, b["id"], at=t0 + timedelta(hours=2))
    assert _ids(await repo.list_runs(db)) == [str(other), str(new), str(old)]
    assert _ids(await repo.list_runs(db, rule_id=a["id"])) == [str(new), str(old)]
    assert _ids(await repo.list_runs(db, subject_id=card.id)) == [str(old)]
    assert _ids(await repo.list_runs(db, state="failed")) == [str(new)]
    assert _ids(await repo.list_runs(db, limit=1)) == [str(other)]
    assert len(await repo.list_runs(db, limit=0)) == 1


def test_clamp_limit_bounds_the_page():
    assert [repo._clamp_limit(n) for n in (-5, 0, 1, 200, 500, 10_000)] == [1, 1, 1, 200, 500, 500]


async def test_list_runs_hides_rows_of_unreadable_cards(db):
    await create_card_type(db, key="Secret")
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    seen = await create_card(db, card_type="Application")
    hidden = await create_card(db, card_type="Secret")
    ok = await _run(db, rule["id"], subject_id=seen.id)
    no_subject = await _run(db, rule["id"])
    secret = await _run(db, rule["id"], subject_id=hidden.id, subject_type="Secret")
    scope = _hiding("Secret")
    # a row about no card counts cards the reader may not see
    assert _ids(await repo.list_runs(db, scope=scope)) == [str(ok)]
    assert await repo.get_run(db, no_subject, scope=scope) is None
    everything = await repo.list_runs(db, scope=CardReadScope.everything())
    assert len(everything) == 3
    assert len(await repo.list_runs(db)) == 3
    assert await repo.get_run(db, secret, scope=scope) is None
    assert (await repo.get_run(db, secret))["id"] == str(secret)
    assert (await repo.get_run(db, ok, scope=scope))["id"] == str(ok)


async def test_runs_of_a_deleted_card_follow_the_type_it_had(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    gone_secret = await _run(db, rule["id"], subject_id=uuid.uuid4(), subject_type="Secret")
    gone_open = await _run(db, rule["id"], subject_id=uuid.uuid4(), subject_type="Application")
    scope = _hiding("Secret")
    assert _ids(await repo.list_runs(db, scope=scope)) == [str(gone_open)]
    assert await repo.get_run(db, gone_secret, scope=scope) is None
    assert (await repo.get_run(db, gone_open, scope=scope))["id"] == str(gone_open)
    assert await repo.run_counts(db, scope=scope) == {"executions": 1, "failed": 0}
    assert await repo.run_counts(db) == {"executions": 2, "failed": 0}


async def test_a_deleted_card_with_no_recorded_type_is_hidden(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    row = AutomationRun(
        rule_id=uuid.UUID(rule["id"]),
        execution_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        subject_type=None,
        subject_name="Former name",
        trigger_kind="card_created",
        state="done",
    )
    db.add(row)
    await db.flush()
    scope = _hiding("Secret")
    assert await repo.list_runs(db, scope=scope) == []
    assert await repo.get_run(db, row.id, scope=scope) is None
    assert await repo.run_counts(db, scope=scope) == {"executions": 0, "failed": 0}
    assert len(await repo.list_runs(db)) == 1


@pytest.mark.parametrize("missing", [None, ""])
async def test_open_run_refuses_a_subject_without_a_type(db, missing):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    with pytest.raises(ValueError, match="subject_type"):
        await repo.open_run(
            db,
            rule_id=rule["id"],
            execution_id=uuid.uuid4(),
            subject_id=uuid.uuid4(),
            subject_type=missing,
            subject_name="n",
            trigger_kind="card_created",
        )


async def test_an_existing_card_is_judged_by_its_own_type_not_the_recorded_one(db):
    await create_card_type(db, key="Secret")
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    card = await create_card(db, card_type="Secret")
    run_id = await _run(db, rule["id"], subject_id=card.id, subject_type="Application")
    scope = _hiding("Secret")
    assert await repo.list_runs(db, scope=scope) == []
    assert await repo.get_run(db, run_id, scope=scope) is None
    assert await repo.run_counts(db, scope=scope) == {"executions": 0, "failed": 0}


async def test_a_card_read_through_a_stakeholder_grant_keeps_its_runs(db):
    await create_card_type(db, key="Secret")
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    granted = await create_card(db, card_type="Secret", name="granted")
    other = await create_card(db, card_type="Secret", name="other")
    kept = await _run(db, rule["id"], subject_id=granted.id, subject_type="Secret")
    await _run(db, rule["id"], subject_id=other.id, subject_type="Secret")
    scope = replace(_hiding("Secret"), stakeholder_card_ids=frozenset({granted.id}))
    assert _ids(await repo.list_runs(db, scope=scope)) == [str(kept)]
    assert await repo.run_counts(db, scope=scope) == {"executions": 1, "failed": 0}


async def test_run_counts_count_distinct_executions(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    now = datetime.now(UTC)
    shared, solo, boom = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await _run(db, rule["id"], execution_id=shared)
    await _run(db, rule["id"], execution_id=shared)
    await _run(db, rule["id"], execution_id=solo)
    await _run(db, rule["id"], execution_id=boom)
    await _run(db, rule["id"], execution_id=boom, state="failed")
    await _run(db, rule["id"], at=now - timedelta(days=31))
    assert await repo.run_counts(db) == {"executions": 3, "failed": 1}
    assert await repo.run_counts(db, days=60) == {"executions": 4, "failed": 1}


async def test_run_counts_ignore_unreadable_cards(db):
    await create_card_type(db, key="Secret")
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    seen = await create_card(db)
    hidden = await create_card(db, card_type="Secret")
    await _run(db, rule["id"], subject_id=seen.id)
    await _run(db, rule["id"])
    await _run(db, rule["id"], subject_id=hidden.id, subject_type="Secret", state="failed")
    assert await repo.run_counts(db, scope=_hiding("Secret")) == {"executions": 1, "failed": 0}
    assert await repo.run_counts(db) == {"executions": 3, "failed": 1}


async def test_record_hold_is_an_upsert(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    card = await create_card(db)
    assert await repo.get_hold(db, rule["id"], card.id) is None
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f1", episode="e1", run_id=None)
    first = await repo.get_hold(db, rule["id"], card.id)
    assert set(first) == {"fingerprint", "episode", "run_id", "fired_at", "survey_pending"}
    run_id = await _run(db, rule["id"], subject_id=card.id)
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f2", episode="e2", run_id=run_id)
    again = await repo.get_hold(db, rule["id"], card.id)
    assert again["fingerprint"] == "f2" and again["episode"] == "e1"
    assert again["run_id"] == str(run_id)
    assert len((await db.execute(select(AutomationHold))).scalars().all()) == 1


async def test_release_clear_and_lookup_of_holds(db):
    r1 = await repo.insert_rule(db, data=_data("1"), user_id=None)
    r2 = await repo.insert_rule(db, data=_data("2"), user_id=None)
    c1 = await create_card(db, name="c1")
    c2 = await create_card(db, name="c2")
    for rule, card in ((r1, c1), (r1, c2), (r2, c1)):
        await repo.record_hold(db, rule["id"], card.id, fingerprint="f", episode="e", run_id=None)
    assert await repo.held_subject_ids(db, r1["id"]) == {str(c1.id), str(c2.id)}
    assert await repo.holding_rule_ids(db, c1.id) == {r1["id"], r2["id"]}
    assert await repo.release_hold(db, r1["id"], c1.id) is True
    assert await repo.release_hold(db, r1["id"], c1.id) is False
    assert await repo.held_subject_ids(db, r1["id"]) == {str(c2.id)}
    assert await repo.clear_holds(db, r1["id"]) == 1
    assert await repo.held_subject_ids(db, r1["id"]) == set()
    assert await repo.holding_rule_ids(db, c1.id) == {r2["id"]}


async def test_fail_interrupted_runs_closes_the_running_ones_and_marks_their_rules(db):
    cut = await repo.insert_rule(db, data=_data("Cut"), user_id=None)
    fine = await repo.insert_rule(db, data=_data("Fine"), user_id=None)
    running = await repo.open_run(
        db,
        rule_id=cut["id"],
        execution_id=uuid.uuid4(),
        subject_id=None,
        subject_type=None,
        subject_name=None,
        trigger_kind="schedule",
    )
    done = await _run(db, fine["id"], state="done")
    assert await repo.fail_interrupted_runs(db) == 1
    closed = await repo.get_run(db, running)
    assert (closed["state"], closed["error"]) == ("failed", "unexpected_error")
    assert closed["finished_at"] is not None
    assert (await repo.get_run(db, done))["state"] == "done"
    got = await repo.get_rule(db, cut["id"])
    assert got["last_outcome"] == "failed" and got["last_run_at"] is not None
    assert (await repo.get_rule(db, fine["id"]))["last_outcome"] is None
    assert await repo.fail_interrupted_runs(db) == 0


# --- notification queue and quiet period --------------------------------------

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
WINDOW = timedelta(minutes=15)


async def _pair(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    user = await create_user(db)
    return rule["id"], str(user.id)


async def _queue(db, rule_id, user_id, card_name="Card", summary_title="Summary"):
    card = await create_card(db)  # card_name is the queue's own copy
    await repo.enqueue_notice(
        db,
        rule_id=rule_id,
        user_id=user_id,
        card_id=card.id,
        card_name=card_name,
        title="T",
        message="M",
        summary_title=summary_title,
    )
    return str(card.id)


async def _claim(db, rule_id, user_id, now):
    return await repo.claim_quiet_period(db, rule_id, user_id, now=now, sent_before=now - WINDOW)


async def test_claim_is_won_once(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    async with sessions() as setup:
        rule_id, user_id = await _pair(setup)
        await setup.commit()

    async def claim():
        async with sessions() as own:
            won = await _claim(own, rule_id, user_id, NOW)
            await own.commit()
            return won

    try:
        assert sorted(await asyncio.gather(claim(), claim())) == [False, True]
    finally:
        async with sessions() as cleanup:
            await repo.delete_rule(cleanup, rule_id)
            await cleanup.execute(delete(User).where(User.id == uuid.UUID(user_id)))
            await cleanup.commit()


async def test_claim_is_free_again_after_the_window(db):
    rule_id, user_id = await _pair(db)
    assert await repo.last_notice_sent(db, rule_id, user_id) is None
    assert await _claim(db, rule_id, user_id, NOW)
    assert not await _claim(db, rule_id, user_id, NOW + WINDOW - timedelta(seconds=1))
    assert await repo.last_notice_sent(db, rule_id, user_id) == NOW
    assert await _claim(db, rule_id, user_id, NOW + WINDOW)
    assert await repo.last_notice_sent(db, rule_id, user_id) == NOW + WINDOW


async def test_stamp_always_writes(db):
    rule_id, user_id = await _pair(db)
    await repo.stamp_notice_sent(db, rule_id, user_id, now=NOW)
    assert await repo.last_notice_sent(db, rule_id, user_id) == NOW
    await repo.stamp_notice_sent(db, rule_id, user_id, now=NOW - WINDOW)
    assert await repo.last_notice_sent(db, rule_id, user_id) == NOW - WINDOW


async def test_lock_queued_returns_the_pairs_rows_oldest_first_and_delete_removes_them(db):
    rule_id, user_id = await _pair(db)
    other_rule, other_user = await _pair(db)
    first = await _queue(db, rule_id, user_id, "x" * 600, summary_title=None)
    second = await _queue(db, rule_id, user_id, "Second")
    await _queue(db, other_rule, other_user)
    await db.execute(
        update(AutomationNotifyQueue)
        .where(AutomationNotifyQueue.card_id == uuid.UUID(second))
        .values(created_at=NOW - timedelta(days=1))
    )
    rows = await repo.lock_queued(db, rule_id, user_id)
    assert [r["card_id"] for r in rows] == [second, first]
    assert rows[1]["card_name"] == "x" * 500 and rows[1]["summary_title"] is None
    assert rows[0]["title"] == "T" and rows[0]["message"] == "M"
    await repo.delete_queued(db, [r["id"] for r in rows])
    assert await repo.lock_queued(db, rule_id, user_id) == []
    assert len(await repo.lock_queued(db, other_rule, other_user)) == 1
    await repo.delete_queued(db, [])


async def test_queued_pairs_skips_a_pair_in_its_quiet_period(db):
    quiet, due, never = [await _pair(db) for _ in range(3)]
    for pair in (quiet, due, never, never):
        await _queue(db, *pair)
    await _claim(db, *quiet, NOW - timedelta(minutes=1))
    await _claim(db, *due, NOW - WINDOW)
    await db.execute(
        update(AutomationNotifyQueue)
        .where(AutomationNotifyQueue.rule_id == uuid.UUID(never[0]))
        .values(created_at=NOW - timedelta(days=1))
    )
    assert await repo.queued_pairs(db, sent_before=NOW - WINDOW) == [never, due]


async def test_deleting_a_rule_deletes_its_queue_and_state(db):
    rule_id, user_id = await _pair(db)
    await _queue(db, rule_id, user_id)
    await _claim(db, rule_id, user_id, NOW)
    assert await repo.delete_rule(db, rule_id)
    assert (await db.execute(select(AutomationNotifyQueue.id))).all() == []
    assert (await db.execute(select(AutomationNotifyState.rule_id))).all() == []


async def test_purge_runs_keeps_day_89_and_running_rows(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    subject = uuid.uuid4()
    await repo.record_hold(db, rule["id"], subject, fingerprint="f", episode="e", run_id=None)
    old = NOW - timedelta(days=91)
    await _run(db, rule["id"], at=old)
    await _run(db, rule["id"], state="failed", at=old)
    kept = await _run(db, rule["id"], at=NOW - timedelta(days=89))
    running = await _run(db, rule["id"], state="running", at=old)
    assert repo.RUN_RETENTION_DAYS == 90
    assert await repo.purge_runs(db, now=NOW) == 2
    left = (await db.execute(select(AutomationRun.id))).scalars().all()
    assert set(left) == {kept, running}
    assert await repo.get_hold(db, rule["id"], subject) is not None


async def test_record_summary_run_writes_a_closed_row(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    execution = uuid.uuid4()
    await repo.record_summary_run(db, rule_id=rule["id"], execution_id=execution, people=2, cards=5)
    [run] = await repo.list_runs(db, rule_id=rule["id"])
    assert run["execution_id"] == str(execution)
    assert (run["subject_id"], run["subject_type"], run["subject_name"]) == (None, None, None)
    assert (run["trigger_kind"], run["state"], run["error"]) == ("summary", "done", None)
    assert run["summary"] == {"code": "summary_sent", "people": 2, "cards": 5}
    assert run["batch_id"] is None and run["finished_at"] is not None


async def _summary(db, rule_id):
    await repo.record_summary_run(db, rule_id=rule_id, execution_id=uuid.uuid4(), people=2, cards=3)


async def test_run_counts_ignore_summary_rows(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    await _run(db, rule["id"])
    await _summary(db, rule["id"])
    assert await repo.run_counts(db) == {"executions": 1, "failed": 0}


async def test_a_restricted_reader_sees_no_summary_row(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    await _summary(db, rule["id"])
    assert await repo.list_runs(db, scope=_hiding("Secret")) == []
    (row,) = await repo.list_runs(db, scope=CardReadScope.everything())
    assert row["trigger_kind"] == "summary" and row["subject_id"] is None


# --- holds waiting for a survey -----------------------------------------------


async def test_a_hold_keeps_its_episode_when_it_becomes_final(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    card, other = await create_card(db), await create_card(db)
    for subject in (card, other):
        await repo.record_hold(
            db,
            rule["id"],
            subject.id,
            fingerprint="f",
            episode="e1",
            run_id=None,
            survey_pending=True,
        )
    assert (await repo.get_hold(db, rule["id"], card.id))["survey_pending"] is True
    await repo.settle_holds(db, rule["id"], [str(card.id)])
    settled = await repo.get_hold(db, rule["id"], card.id)
    assert (settled["survey_pending"], settled["episode"]) == (False, "e1")
    assert (await repo.get_hold(db, rule["id"], other.id))["survey_pending"] is True
    # A later write of the hold writes the flag too, both ways.
    for flag in (True, False):
        await repo.record_hold(
            db,
            rule["id"],
            card.id,
            fingerprint="f",
            episode="e2",
            run_id=None,
            survey_pending=flag,
        )
        assert (await repo.get_hold(db, rule["id"], card.id))["survey_pending"] is flag


# --- survey reminders ---------------------------------------------------------

DAY = timedelta(days=1)


async def _survey(db, name="Survey", *, status="active", sent_at=NOW - 10 * DAY):
    survey = Survey(name=name, target_type_key="Application", status=status, sent_at=sent_at)
    db.add(survey)
    await db.flush()
    return survey


async def _request(db, survey, *, user=None, card=None, status="pending"):
    user = user or await create_user(db, email=f"{uuid.uuid4().hex}@example.com")
    card = card or await create_card(db)
    response = SurveyResponse(survey_id=survey.id, card_id=card.id, user_id=user.id, status=status)
    db.add(response)
    await db.flush()
    return response


async def _counted(db, survey, user, *, reminders, last_sent_at=NOW - 10 * DAY):
    db.add(
        AutomationSurveyReminder(
            survey_id=survey.id,
            user_id=user.id,
            reminders=reminders,
            last_sent_at=last_sent_at,
        )
    )
    await db.flush()


async def _due(db, surveys, *, after=None, limit=50):
    return await repo.due_survey_requests(
        db,
        [str(s.id) for s in surveys],
        before=NOW - DAY,
        now=NOW,
        max_reminders=2,
        after=after,
        limit=limit,
    )


async def _claim_reminders(db, user_id, survey_ids, *, now=NOW, max_reminders=2):
    return await repo.claim_reminders(
        db, user_id, survey_ids, now=now, before=now - DAY, max_reminders=max_reminders
    )


async def _reminders(db, survey_id, user_id):
    return (
        await db.execute(
            select(AutomationSurveyReminder.reminders).where(
                AutomationSurveyReminder.survey_id == uuid.UUID(str(survey_id)),
                AutomationSurveyReminder.user_id == uuid.UUID(str(user_id)),
            )
        )
    ).scalar_one_or_none()


async def _committed_surveys(sessions, count):
    async with sessions() as setup:
        user = await create_user(setup)
        ids = sorted([str((await _survey(setup)).id) for _ in range(count)])
        await setup.commit()
        return str(user.id), ids


async def _remove(sessions, user_id, survey_ids):
    async with sessions() as cleanup:
        await cleanup.execute(
            delete(Survey).where(Survey.id.in_([uuid.UUID(i) for i in survey_ids]))
        )
        await cleanup.execute(delete(User).where(User.id == uuid.UUID(user_id)))
        await cleanup.commit()


async def test_a_reminder_is_claimed_once(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    user_id, ids = await _committed_surveys(sessions, 1)

    async def claim():
        async with sessions() as own:
            won = await _claim_reminders(own, user_id, ids)
            await own.commit()
            return won

    try:
        assert sorted(await asyncio.gather(claim(), claim()), key=len) == [set(), set(ids)]
        async with sessions() as check:
            assert await _reminders(check, ids[0], user_id) == 1
    finally:
        await _remove(sessions, user_id, ids)


async def test_two_claims_in_opposite_order_do_not_deadlock(test_engine):
    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    user_id, (a, b) = await _committed_surveys(sessions, 2)

    async def reversed_claim():
        async with sessions() as own:
            won = await _claim_reminders(own, user_id, [b, a])
            await own.commit()
            return won

    try:
        async with sessions() as first:
            assert await _claim_reminders(first, user_id, [a]) == {a}
            second = asyncio.create_task(reversed_claim())
            await asyncio.sleep(0.5)  # the second caller is now waiting on the first one's row
            # Deadlocks if the second caller locked b before it got stuck on a.
            assert await asyncio.wait_for(_claim_reminders(first, user_id, [b]), 5) == {b}
            await first.commit()
        assert await asyncio.wait_for(second, 5) == set()
    finally:
        await _remove(sessions, user_id, [a, b])


async def test_a_claim_waits_for_the_quiet_period(db):
    survey, user = await _survey(db), await create_user(db)
    sid = str(survey.id)
    assert await _claim_reminders(db, user.id, [sid, sid]) == {sid}
    assert await _claim_reminders(db, user.id, [sid], now=NOW + DAY) == set()
    later = NOW + DAY + timedelta(seconds=1)
    assert await _claim_reminders(db, user.id, [sid], now=later) == {sid}
    assert await _reminders(db, sid, user.id) == 2
    sent = await db.execute(select(AutomationSurveyReminder.last_sent_at))
    assert sent.scalar_one() == later


async def test_a_claim_stops_at_the_limit(db):
    survey, user = await _survey(db), await create_user(db)
    sid = str(survey.id)
    for n in (1, 2):
        assert await _claim_reminders(db, user.id, [sid], now=NOW + 2 * n * DAY) == {sid}
    assert await _claim_reminders(db, user.id, [sid], now=NOW + 6 * DAY) == set()
    assert await _reminders(db, sid, user.id) == 2
    assert await _claim_reminders(db, user.id, []) == set()


async def test_due_requests_leave_out_answered_archived_closed_and_exhausted(db):
    survey = await _survey(db, "Due")
    due = await _request(db, survey)
    await _request(db, survey, status="completed")
    await _request(db, survey, card=await create_card(db, status="ARCHIVED"))
    closed = await _survey(db, status="closed")
    await _request(db, closed)
    fresh = await _survey(db, sent_at=NOW - DAY)  # sent on the boundary: not old enough
    await _request(db, fresh)
    exhausted = await create_user(db, email="exhausted@example.com")
    await _request(db, survey, user=exhausted)
    await _counted(db, survey, exhausted, reminders=2)
    recent = await create_user(db, email="recent@example.com")
    await _request(db, survey, user=recent)
    await _counted(db, survey, recent, reminders=1, last_sent_at=NOW - DAY)
    other = await _survey(db)  # due, but not asked for
    await _request(db, other)

    assert await _due(db, [survey, closed, fresh]) == [
        {
            "response_id": str(due.id),
            "sent_at": survey.sent_at,
            "survey_id": str(survey.id),
            "survey_name": "Due",
            "card_id": str(due.card_id),
            "user_id": str(due.user_id),
        }
    ]

    reminded = await create_user(db, email="reminded@example.com")
    again = await _request(db, survey, user=reminded)
    await _counted(db, survey, reminded, reminders=1)
    assert {r["response_id"] for r in await _due(db, [survey])} == {str(due.id), str(again.id)}


async def test_people_at_their_limit_do_not_use_up_the_limit(db):
    older = await _survey(db, sent_at=NOW - 20 * DAY)
    for n in range(2):
        user = await create_user(db, email=f"done{n}@example.com")
        await _request(db, older, user=user)
        await _counted(db, older, user, reminders=2)
    survey = await _survey(db)
    due = await _request(db, survey)
    assert [r["response_id"] for r in await _due(db, [older, survey], limit=1)] == [str(due.id)]


async def test_inactive_and_expired_people_do_not_use_up_the_limit(db):
    older = await _survey(db, sent_at=NOW - 20 * DAY)
    inactive = await create_user(db, email="inactive@example.com")
    inactive.is_active = False
    expired = await create_user(db, email="expired@example.com")
    expired.access_expires_at = NOW - timedelta(seconds=1)
    for user in (inactive, expired):
        await _request(db, older, user=user)
    survey = await _survey(db)
    later = await create_user(db, email="later@example.com")
    later.access_expires_at = NOW + DAY
    due = await _request(db, survey, user=later)
    assert [r["response_id"] for r in await _due(db, [older, survey], limit=1)] == [str(due.id)]


async def test_due_requests_page_without_gaps_or_repeats(db):
    survey = await _survey(db)
    made = [str((await _request(db, survey)).id) for _ in range(3)]
    first = await _due(db, [survey], limit=2)
    last = first[-1]
    second = await _due(db, [survey], after=(last["sent_at"], last["response_id"]), limit=2)
    assert [r["response_id"] for r in first + second] == sorted(made)


@pytest.mark.parametrize("gone", ["survey", "person"])
async def test_deleting_a_survey_or_a_person_deletes_the_counts(db, gone):
    survey, user = await _survey(db), await create_user(db)
    await _counted(db, survey, user, reminders=1)
    model, row_id = (Survey, survey.id) if gone == "survey" else (User, user.id)
    await db.execute(delete(model).where(model.id == row_id))
    assert await _reminders(db, survey.id, user.id) is None


# --- delivery rows ------------------------------------------------------------


@pytest.mark.parametrize("kind", ["summary", "survey", "survey_reminder"])
async def test_a_failed_delivery_counts_as_a_failure_and_a_good_one_does_not_count(db, kind):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)

    async def deliver(state, **extra):
        await repo.record_delivery_run(
            db,
            rule_id=rule["id"],
            execution_id=uuid.uuid4(),
            trigger_kind=kind,
            state=state,
            summary={"code": "c"},
            **extra,
        )

    await deliver("done")
    assert await repo.run_counts(db) == {"executions": 0, "failed": 0}
    batch = str(uuid.uuid4())
    await deliver("failed", subject_type="__surveys__", error="e" * 5000, batch_id=batch)
    assert await repo.run_counts(db, surveys=True) == {"executions": 1, "failed": 1}
    failed = (await repo.list_runs(db, state="failed", surveys=True))[0]
    assert (failed["trigger_kind"], failed["subject_type"]) == (kind, "__surveys__")
    assert (failed["subject_id"], failed["subject_name"]) == (None, None)
    assert (failed["error"], failed["batch_id"]) == ("e" * 4000, batch)
    assert failed["summary"] == {"code": "c"} and failed["finished_at"] is not None


async def test_survey_rows_are_shown_only_when_asked_for_and_to_an_unrestricted_reader(db):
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
    about_one = await repo.open_run(
        db,
        rule_id=rule["id"],
        execution_id=uuid.uuid4(),
        subject_id=uuid.uuid4(),
        subject_type="__surveys__",
        subject_name="Q4",
        trigger_kind="schedule",
    )
    await repo.record_delivery_run(
        db,
        rule_id=rule["id"],
        execution_id=uuid.uuid4(),
        trigger_kind="survey_reminder",
        state="failed",
        summary={},
        subject_type="__surveys__",
    )
    everything = CardReadScope.everything()
    for kwargs in ({}, {"scope": everything}, {"scope": _hiding("Secret"), "surveys": True}):
        assert await repo.list_runs(db, **kwargs) == []
        assert await repo.get_run(db, about_one, **kwargs) is None
        assert await repo.run_counts(db, **kwargs) == {"executions": 0, "failed": 0}
    for kwargs in ({"surveys": True}, {"surveys": True, "scope": everything}):
        assert len(await repo.list_runs(db, **kwargs)) == 2
        assert (await repo.get_run(db, about_one, **kwargs))["subject_name"] == "Q4"
        assert await repo.run_counts(db, **kwargs) == {"executions": 2, "failed": 1}


async def test_a_webhook_delivery_row_counts_only_when_it_failed(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    for state in ("done", "failed"):
        await repo.record_delivery_run(
            db,
            rule_id=rule["id"],
            execution_id=uuid.uuid4(),
            trigger_kind="webhook",
            state=state,
            summary={},
        )
    assert await repo.run_counts(db) == {"executions": 1, "failed": 1}
