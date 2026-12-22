"""The scheduler: which rules a minute makes due, and a tick that scans them."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest

from app.services.automations import engine, jobs, notices, scan_jobs, schedule
from app.services.automations import repository as repo
from app.services.automations import settings as automation_settings

AT_NOON = datetime(2026, 12, 18, 12, 30, tzinfo=UTC)
AT_THREE = datetime(2026, 12, 18, 3, 0, tzinfo=UTC)


def _rule(rule_id, kind, *, cron=None, reconcile=None, enabled=True):
    trigger = {"kind": kind, **({"cron": cron} if cron else {})}
    options = {} if reconcile is None else {"reconcile": reconcile}
    return {
        "id": rule_id,
        "name": f"Rule {rule_id}",
        "enabled": enabled,
        "definition": {"trigger": trigger, "options": options},
    }


@pytest.fixture(autouse=True)
def _clean_fired():
    schedule._last_fired.clear()
    schedule._deferred.clear()
    schedule._last_checked = None
    jobs.registry._jobs.clear()
    yield
    schedule._last_fired.clear()
    schedule._deferred.clear()
    schedule._last_checked = None
    jobs.registry._jobs.clear()


def _ids(rules):
    return sorted(r["id"] for r in rules)


def test_due_rules_cron_minute():
    rules = [
        _rule("a", "schedule", cron="30 12 * * *"),
        _rule("b", "schedule", cron="31 12 * * *"),
        _rule("c", "schedule", cron="*/15 * * * *"),
    ]
    assert _ids(schedule.due_rules(rules, AT_NOON)) == ["a", "c"]


def test_due_rules_skips_an_invalid_cron(caplog):
    rules = [_rule("a", "schedule", cron="not a cron"), _rule("b", "schedule", cron="* * * * *")]
    assert _ids(schedule.due_rules(rules, AT_NOON)) == ["b"]
    assert "invalid cron" in caplog.text


def test_due_rules_nightly_reconcile():
    rules = [
        _rule("created", "card.created", reconcile=True),
        _rule("updated", "card.updated"),  # reconcile defaults on
        _rule("opted_out", "card.updated", reconcile=False),
    ]
    assert _ids(schedule.due_rules(rules, AT_THREE)) == ["created", "updated"]
    assert schedule.due_rules(rules, AT_NOON) == []


def test_due_rules_never_reconciles_relation_rules():
    rules = [
        _rule("rel", "relation.created", reconcile=True),
        _rule("todo", "todo.completed", reconcile=True),
        _rule("archived", "card.archived", reconcile=True),
    ]
    assert schedule.due_rules(rules, AT_THREE) == []


def test_due_rules_once_a_minute():
    rules = [_rule("a", "schedule", cron="* * * * *")]
    fired = {"a": "2026-12-18T12:30"}
    assert schedule.due_rules(rules, AT_NOON, fired) == []
    assert _ids(schedule.due_rules(rules, AT_NOON.replace(minute=31), fired)) == ["a"]


def test_seconds_until_next_minute():
    at = AT_NOON.replace(second=45, microsecond=500_000)
    assert schedule.seconds_until_next_minute(at) == pytest.approx(14.5 + 0.5)


@pytest.fixture
def rules_in_db(monkeypatch, db):
    @asynccontextmanager
    async def fake_session():
        yield db

    monkeypatch.setattr(schedule, "async_session", fake_session)
    monkeypatch.setattr(notices, "async_session", fake_session)
    monkeypatch.setattr(automation_settings, "async_session", fake_session)


async def _insert(db, name, kind, **trigger):
    return await repo.insert_rule(
        db,
        data={
            "name": name,
            "description": "",
            "subject_type": "Application",
            "enabled": True,
            "definition": {
                "trigger": {"kind": kind, **trigger},
                "conditions": {"mode": "all", "members": []},
                "actions": [],
                "options": {"once_per_subject": True, "reconcile": True},
            },
        },
        user_id=None,
    )


async def test_tick_isolates_a_failing_rule(db, rules_in_db, monkeypatch, caplog):
    first = await _insert(db, "A fails", "schedule", cron="* * * * *")
    second = await _insert(db, "B works", "schedule", cron="* * * * *")
    scanned: list[tuple[str, dict]] = []

    async def fake_scan(rule, **kwargs):
        if rule["id"] == first["id"]:
            raise RuntimeError("scan blew up")
        scanned.append((rule["id"], kwargs))
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    assert [rule_id for rule_id, _ in scanned] == [second["id"]]
    assert "scan blew up" in caplog.text
    # A scheduled scan acts for no person and leaves the cap to the engine.
    assert scanned[0][1] == {"trigger_kind": "schedule"}


async def test_tick_reconciles_event_rules_at_three(db, rules_in_db, monkeypatch):
    rule = await _insert(db, "Nightly", "card.updated")
    seen: list[tuple[str, str]] = []

    async def fake_scan(rule, *, trigger_kind):
        seen.append((rule["id"], trigger_kind))
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_THREE)
    assert seen == [(rule["id"], "reconcile")]


async def test_tick_scans_a_rule_once_a_minute(db, rules_in_db, monkeypatch):
    await _insert(db, "Every minute", "schedule", cron="* * * * *")
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    await schedule.tick(AT_NOON.replace(second=30))
    assert len(calls) == 1
    await schedule.tick(AT_NOON.replace(minute=31))
    assert len(calls) == 2


async def test_tick_ignores_a_disabled_rule(db, rules_in_db, monkeypatch):
    rule = await _insert(db, "Off", "schedule", cron="* * * * *")
    await repo.update_rule(db, rule["id"], data={"enabled": False}, user_id=None)
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    assert calls == []


async def test_tick_catches_up_the_minutes_a_long_tick_skipped(db, rules_in_db, monkeypatch):
    nightly = await _insert(db, "Nightly", "card.updated")
    daily = await _insert(db, "Daily", "schedule", cron="5 3 * * *")
    seen: list[tuple[str, str]] = []

    async def fake_scan(rule, *, trigger_kind):
        seen.append((rule["id"], trigger_kind))
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_THREE.replace(hour=2, minute=58))
    assert seen == []
    await schedule.tick(AT_THREE.replace(minute=7))  # the tick in between ran long
    assert sorted(seen) == sorted([(nightly["id"], "reconcile"), (daily["id"], "schedule")])


async def test_tick_scans_a_rule_once_however_many_minutes_it_was_due(db, rules_in_db, monkeypatch):
    await _insert(db, "Every minute", "schedule", cron="* * * * *")
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    await schedule.tick(AT_NOON.replace(minute=40))
    assert len(calls) == 2


async def test_tick_forgets_rules_that_are_gone(db, rules_in_db, monkeypatch):
    schedule._last_fired["gone"] = "2026-12-18T12:00"
    await schedule.tick(AT_NOON)
    assert "gone" not in schedule._last_fired


def test_minutes_to_check_start_at_the_next_one_and_are_capped_at_a_day():
    assert schedule.minutes_to_check(None, AT_NOON.replace(second=20)) == [AT_NOON]
    assert schedule.minutes_to_check(AT_NOON, AT_NOON.replace(second=50)) == []
    assert schedule.minutes_to_check(AT_NOON, AT_NOON.replace(minute=32)) == [
        AT_NOON.replace(minute=31),
        AT_NOON.replace(minute=32),
    ]
    week = schedule.minutes_to_check(AT_NOON.replace(day=11), AT_NOON)
    assert len(week) == 1440
    assert week[-1] == AT_NOON


async def test_a_scheduled_scan_holds_the_rules_job_slot_while_it_runs(
    db, rules_in_db, monkeypatch
):
    rule = await _insert(db, "Every minute", "schedule", cron="* * * * *")
    during: list[jobs.Job] = []

    async def fake_scan(rule, *, trigger_kind):
        during.extend(jobs.registry.running())
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    assert [(j.slot, j.kind, j.owner) for j in during] == [(str(rule["id"]), "run", None)]
    assert jobs.registry.running() == []
    (job,) = jobs.registry._jobs.values()
    assert job.state == "done"


async def test_a_scheduled_scan_that_raises_frees_the_slot(db, rules_in_db, monkeypatch):
    await _insert(db, "Every minute", "schedule", cron="* * * * *")

    async def fake_scan(rule, *, trigger_kind):
        raise RuntimeError("scan blew up")

    monkeypatch.setattr(engine, "scan", fake_scan)
    await schedule.tick(AT_NOON)
    assert jobs.registry.running() == []
    (job,) = jobs.registry._jobs.values()
    assert (job.state, job.error) == ("failed", "scan_failed")


async def test_a_tick_skips_a_rule_that_is_being_scanned_and_scans_it_when_the_slot_frees(
    db, rules_in_db, monkeypatch
):
    rule = await _insert(db, "Daily", "schedule", cron="30 12 * * *")
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    held = scan_jobs.reserve(rule, kind=scan_jobs.KIND_RUN, slot=str(rule["id"]), owner="a-person")
    await schedule.tick(AT_NOON)
    assert calls == []  # the slot was taken: nothing runs beside the other scan
    await schedule.tick(AT_NOON.replace(minute=31))
    assert calls == []  # still taken
    jobs.registry.finish(held.id, {})
    await schedule.tick(AT_NOON.replace(minute=32))  # not due again today, but it was skipped
    assert calls == [rule["id"]]
    await schedule.tick(AT_NOON.replace(minute=33))
    assert calls == [rule["id"]]  # and only once


async def test_a_deleted_rule_is_not_scanned_after_it_was_deferred(db, rules_in_db, monkeypatch):
    rule = await _insert(db, "Daily", "schedule", cron="30 12 * * *")
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", fake_scan)
    held = scan_jobs.reserve(rule, kind=scan_jobs.KIND_RUN, slot=str(rule["id"]), owner="p")
    await schedule.tick(AT_NOON)
    jobs.registry.finish(held.id, {})
    await repo.delete_rule(db, rule["id"])
    await schedule.tick(AT_NOON.replace(minute=31))
    assert calls == [] and schedule._deferred == set()


async def test_a_failing_flush_does_not_stop_the_scans(db, rules_in_db, monkeypatch, caplog):
    rule = await _insert(db, "Every minute", "schedule", cron="* * * * *")
    calls: list[str] = []

    async def fake_scan(rule, *, trigger_kind):
        calls.append(rule["id"])
        return engine.ScanResult(execution_id="x")

    async def boom(now):
        raise RuntimeError("flush blew up")

    monkeypatch.setattr(engine, "scan", fake_scan)
    monkeypatch.setattr(notices, "flush_queue", boom)
    await schedule.tick(AT_NOON)
    assert calls == [rule["id"]] and "flush blew up" in caplog.text


async def test_the_tick_writes_one_summary_row_per_flushed_rule(db, rules_in_db, monkeypatch):
    first = await _insert(db, "First", "card.created")
    second = await _insert(db, "Second", "card.created")
    at: list[datetime] = []

    async def flushed(now):
        at.append(now)
        return [notices.Flushed(first["id"], 2, 3), notices.Flushed(second["id"], 1, 1)]

    monkeypatch.setattr(notices, "flush_queue", flushed)
    await schedule.tick(AT_NOON)
    assert at == [AT_NOON]
    rows = {r["rule_id"]: r for r in await repo.list_runs(db)}
    assert rows[first["id"]]["summary"] == {"code": "summary_sent", "people": 2, "cards": 3}
    assert rows[second["id"]]["summary"] == {"code": "summary_sent", "people": 1, "cards": 1}
    assert rows[first["id"]]["execution_id"] != rows[second["id"]]["execution_id"]


async def test_a_summary_row_that_cannot_be_written_does_not_lose_the_others(
    db, rules_in_db, monkeypatch, caplog
):
    """A rule deleted between the flush and its row fails that insert alone."""
    gone, kept = str(uuid.uuid4()), await _insert(db, "Kept", "card.created")
    real = repo.record_summary_run

    async def flushed(now):
        return [notices.Flushed(gone, 1, 1), notices.Flushed(kept["id"], 2, 3)]

    async def record(session, *, rule_id, **kwargs):
        if rule_id == gone:
            raise RuntimeError("foreign key")
        await real(session, rule_id=rule_id, **kwargs)

    monkeypatch.setattr(notices, "flush_queue", flushed)
    monkeypatch.setattr(repo, "record_summary_run", record)
    await schedule.tick(AT_NOON)
    assert [r["rule_id"] for r in await repo.list_runs(db)] == [kept["id"]]
    assert gone in caplog.text
