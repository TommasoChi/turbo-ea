"""The Automations repository: rules, runs and holds, one function each, on the real database."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models.automation_hold import AutomationHold
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun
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


async def test_delete_run_drops_the_row(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    run_id = await _run(db, rule["id"])
    await repo.delete_run(db, run_id)
    assert await repo.get_run(db, run_id) is None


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
    assert set(_ids(await repo.list_runs(db, scope=scope))) == {str(ok), str(no_subject)}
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
    assert await repo.run_counts(db, scope=_hiding("Secret")) == {"executions": 2, "failed": 0}
    assert await repo.run_counts(db) == {"executions": 3, "failed": 1}


async def test_record_hold_is_an_upsert(db):
    rule = await repo.insert_rule(db, data=_data(), user_id=None)
    card = await create_card(db)
    assert await repo.get_hold(db, rule["id"], card.id) is None
    await repo.record_hold(db, rule["id"], card.id, fingerprint="f1", episode="e1", run_id=None)
    first = await repo.get_hold(db, rule["id"], card.id)
    assert set(first) == {"fingerprint", "episode", "run_id", "fired_at"}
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
