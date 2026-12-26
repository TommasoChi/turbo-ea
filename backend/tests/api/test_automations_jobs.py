"""Test runs and Run now: background jobs the caller polls, limited to what they may read."""

from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.audit_log import AuditLogEntry
from app.models.automation_hold import AutomationHold
from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.services import audit_labels
from app.services.automations import engine, jobs, notices, scan_jobs, schedule
from app.services.automations import repository as repo
from tests.api.automations_support import (  # noqa: F401 - fixtures
    automation_rule_sessions,
    automation_world,
    hide_secret_from,
    rule_body,
    stakeholder_actions,
)
from tests.conftest import create_card, create_user

URL = "/api/v1/automations"
SET_NOTES = [{"kind": "set_field", "field": "notes", "value": "seen"}]


async def make_rule(client, world, who="admin", **changes) -> dict:
    resp = await client.post(f"{URL}/rules", json=rule_body(**changes), headers=world.headers[who])
    assert resp.status_code == 201, resp.text
    return resp.json()


async def finished(client, headers, started) -> dict:
    """Wait for the job a 202 answered with and read it the way the page does."""
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]
    await scan_jobs.wait(job_id)
    resp = await client.get(f"{URL}/jobs/{job_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture(autouse=True)
def _clean_registry():
    jobs.registry._jobs.clear()
    yield
    jobs.registry._jobs.clear()


# --- test runs --------------------------------------------------------------------


async def test_a_test_run_reports_what_the_rule_would_do_and_writes_nothing(client, world, db):
    for name in ("One", "Two"):
        await create_card(db, card_type="Application", name=name)
    rule = await make_rule(client, world, actions=SET_NOTES, enabled=True)
    headers = world.headers["manager"]
    started = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    assert started.status_code == 202
    assert started.json()["kind"] == "simulate" and started.json()["state"] == "running"

    job = await finished(client, headers, started)
    assert job["state"] == "done" and job["error"] is None
    assert (job["result"]["scanned"], job["result"]["fired"]) == (2, 2)
    action = job["result"]["reports"][0]["actions"][0]
    assert (action["kind"], action["status"]) == ("set_field", "would")
    assert (await db.execute(select(AutomationRun))).scalars().all() == []
    assert (await db.execute(select(AutomationHold))).scalars().all() == []
    notes = (await db.execute(select(Card.attributes))).scalars().all()
    assert all("notes" not in (a or {}) for a in notes)


async def test_a_draft_is_test_run_without_being_saved(client, world, db):
    await create_card(db, card_type="Application", name="One")
    headers = world.headers["manager"]
    started = await client.post(
        f"{URL}/rules/test-run", json=rule_body(actions=SET_NOTES), headers=headers
    )
    job = await finished(client, headers, started)
    assert job["result"]["fired"] == 1
    assert await repo.list_rules(db) == []


async def test_a_test_run_report_carries_no_cost_value(client, world, db):
    await create_card(
        db, card_type="Application", name="One", attributes={"costTotalAnnual": 987654}
    )
    todo = {
        "kind": "create_todo",
        "description_template": "Cost {{card.attributes.costTotalAnnual}}",
        "assignee": {"kind": "user", "user_id": str(world.users["manager"].id)},
    }
    headers = world.headers["manager"]
    started = await client.post(
        f"{URL}/rules/test-run", json=rule_body(actions=[todo]), headers=headers
    )
    job = await finished(client, headers, started)
    assert job["result"]["fired"] == 1
    assert "987654" not in json.dumps(job)


async def test_a_draft_with_problems_is_not_test_run(client, world):
    resp = await client.post(
        f"{URL}/rules/test-run", json=rule_body(actions=[]), headers=world.headers["manager"]
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "actions_required"


async def test_a_saved_rule_with_problems_is_not_test_run(client, world):
    rule = await make_rule(client, world, actions=[])
    resp = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=world.headers["admin"])
    assert resp.status_code == 422


async def test_a_test_run_does_not_need_the_role_permission(client, world, db):
    await create_card(db, card_type="Application", name="One")
    headers = world.headers["manager"]
    started = await client.post(
        f"{URL}/rules/test-run",
        json=rule_body(actions=stakeholder_actions(world.users["manager"].id)),
        headers=headers,
    )
    assert (await finished(client, headers, started))["result"]["fired"] == 1


async def test_test_runs_need_manage_and_a_known_rule(client, world):
    rule = await make_rule(client, world)
    viewer = world.headers["viewer"]
    assert (
        await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=viewer)
    ).status_code == 403
    assert (
        await client.post(f"{URL}/rules/test-run", json=rule_body(), headers=viewer)
    ).status_code == 403
    missing = await client.post(
        f"{URL}/rules/{uuid.uuid4()}/test-run", headers=world.headers["admin"]
    )
    assert missing.status_code == 404
    assert (
        await client.post(f"{URL}/rules/test-run", json={}, headers=world.headers["admin"])
    ).status_code == 422


async def test_second_job_in_slot_is_409(client, world, db, monkeypatch):
    release = asyncio.Event()

    async def slow_scan(rule, **kwargs):
        await release.wait()
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", slow_scan)
    rule = await make_rule(client, world)
    headers = world.headers["manager"]
    first = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    assert first.status_code == 202
    again = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    assert again.status_code == 409
    assert again.json()["detail"] == {
        "error": "job_busy",
        "job_id": first.json()["job_id"],
        "job_kind": "simulate",
    }
    draft = await client.post(f"{URL}/rules/test-run", json=rule_body(), headers=headers)
    assert draft.status_code == 202  # a draft has a slot of its own
    other = await client.post(
        f"{URL}/rules/test-run", json=rule_body(), headers=world.headers["granter"]
    )
    assert other.status_code == 202  # per person
    busy_draft = await client.post(f"{URL}/rules/test-run", json=rule_body(), headers=headers)
    assert busy_draft.status_code == 409 and busy_draft.json()["detail"]["job_kind"] == "simulate"
    release.set()
    for started in (first, draft, other):
        await scan_jobs.wait(started.json()["job_id"])


async def test_a_failing_scan_fails_the_job_with_a_code(client, world, monkeypatch):
    async def broken(rule, **kwargs):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(engine, "scan", broken)
    rule = await make_rule(client, world)
    headers = world.headers["admin"]
    job = await finished(
        client, headers, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    )
    assert job["state"] == "failed" and job["error"] == "scan_failed"
    assert "secret internals" not in str(job)


async def test_a_job_runs_in_a_fresh_context_and_reports_progress(client, world, db, monkeypatch):
    from app.services.event_bus import request_origin

    seen = {}

    async def spy(rule, *, progress, **kwargs):
        seen["origin"] = request_origin.get()
        seen["kwargs"] = kwargs
        progress({"scanned": 1, "total": 3, "matched": 1, "fired": 0, "page": 1, "note": None})
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", spy)
    rule = await make_rule(client, world)
    headers = world.headers["admin"]
    request_origin.set("web")
    job = await finished(
        client, headers, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    )
    assert seen["origin"] != "web"
    assert (seen["kwargs"]["dry_run"], seen["kwargs"]["max_subjects"]) == (True, 5000)
    assert seen["kwargs"]["scope"] is not None
    assert job["progress"] == {
        "scanned": 1,
        "total": 3,
        "matched": 1,
        "fired": 0,
        "page": 1,
        "note": None,
    }


# --- who sees a job ------------------------------------------------------------------


async def test_job_of_another_user_is_404(client, world, db):
    rule = await make_rule(client, world)
    started = await client.post(
        f"{URL}/rules/{rule['id']}/test-run", headers=world.headers["manager"]
    )
    job_id = started.json()["job_id"]
    await scan_jobs.wait(job_id)
    for other in ("granter", "admin"):
        assert (
            await client.get(f"{URL}/jobs/{job_id}", headers=world.headers[other])
        ).status_code == 404
    assert (
        await client.get(f"{URL}/jobs/{job_id}", headers=world.headers["manager"])
    ).status_code == 200


async def test_jobs_need_manage_a_known_id_and_a_uuid(client, world):
    assert (
        await client.get(f"{URL}/jobs/{uuid.uuid4()}", headers=world.headers["admin"])
    ).status_code == 404
    assert (
        await client.get(f"{URL}/jobs/{uuid.uuid4()}", headers=world.headers["viewer"])
    ).status_code == 403
    assert (
        await client.get(f"{URL}/jobs/not-a-uuid", headers=world.headers["admin"])
    ).status_code == 422


# --- what a job shows ---------------------------------------------------------------------


async def test_test_run_lists_only_readable_cards(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    secret_id = str(secret.id)
    await create_card(db, card_type="Application", name="Billing")
    link = [
        {
            "kind": "link_relation",
            "relation_type": "app_to_secret",
            "target": {"kind": "card", "card_id": secret_id},
        }
    ]
    rule = await make_rule(client, world, actions=link)
    await hide_secret_from(db, "manager")

    manager = world.headers["manager"]
    job = await finished(
        client, manager, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=manager)
    )
    assert job["result"]["fired"] == 1
    assert "Vault" not in str(job) and secret_id not in str(job)
    assert job["result"]["reports"][0]["actions"][0]["refs"] == []

    admin = world.headers["admin"]
    control = await finished(
        client, admin, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=admin)
    )
    assert "Vault" in str(control)  # the scrub is what hid it from the manager


async def test_a_test_run_covers_only_the_cards_the_caller_can_read(client, world, db):
    await create_card(db, card_type="Secret", name="Vault")
    rule = await make_rule(
        client,
        world,
        subject_type="Secret",
        trigger={"kind": "card.created"},
        actions=[{"kind": "set_description", "template": "x"}],
    )
    await hide_secret_from(db, "manager")
    manager = world.headers["manager"]
    job = await finished(
        client, manager, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=manager)
    )
    assert job["result"]["scanned"] == 0 and job["result"]["reports"] == []
    admin = world.headers["admin"]
    full = await finished(
        client, admin, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=admin)
    )
    assert full["result"]["scanned"] == 1


# --- run now -------------------------------------------------------------------------------


async def test_run_now_acts_and_records_the_run(client, world, db):
    card = await create_card(db, card_type="Application", name="One")
    rule = await make_rule(client, world, actions=SET_NOTES, enabled=True)
    headers = world.headers["manager"]
    started = await client.post(f"{URL}/rules/{rule['id']}/run", json={}, headers=headers)
    assert started.status_code == 202 and started.json()["kind"] == "run"
    job = await finished(client, headers, started)
    assert job["state"] == "done" and job["result"]["fired"] == 1
    await db.refresh(card)
    assert card.attributes["notes"] == "seen"
    runs = (await client.get(f"{URL}/runs", headers=headers)).json()
    assert [r["state"] for r in runs] == ["done"]
    assert runs[0]["trigger_kind"] == "run_now"


async def test_run_now_skips_cards_it_already_acted_on_unless_asked_again(client, world, db):
    await create_card(db, card_type="Application", name="One")
    rule = await make_rule(client, world, actions=SET_NOTES, enabled=True)
    headers = world.headers["admin"]

    async def run(**body):
        return await finished(
            client,
            headers,
            await client.post(f"{URL}/rules/{rule['id']}/run", json=body, headers=headers),
        )

    assert (await run())["result"]["fired"] == 1
    assert (await run())["result"]["fired"] == 0
    assert (await run(again=True))["result"]["fired"] == 1


async def test_run_now_with_no_body_is_the_default(client, world, db):
    await create_card(db, card_type="Application", name="One")
    rule = await make_rule(client, world, actions=SET_NOTES, enabled=True)
    headers = world.headers["admin"]
    job = await finished(
        client, headers, await client.post(f"{URL}/rules/{rule['id']}/run", headers=headers)
    )
    assert job["result"]["fired"] == 1


async def test_run_paused_rule_is_409(client, world):
    rule = await make_rule(client, world)
    resp = await client.post(
        f"{URL}/rules/{rule['id']}/run", json={}, headers=world.headers["admin"]
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == {"error": "rule_paused"}


async def test_run_now_is_refused_to_a_caller_who_cannot_read_every_card(client, world, db):
    await create_card(db, card_type="Secret", name="Vault")
    rule = await make_rule(
        client,
        world,
        subject_type="Secret",
        actions=[{"kind": "set_description", "template": "x"}],
        enabled=True,
    )
    await hide_secret_from(db, "manager")
    entries = (await db.execute(select(AuditLogEntry))).scalars().all()
    resp = await client.post(
        f"{URL}/rules/{rule['id']}/run", json={}, headers=world.headers["manager"]
    )
    assert resp.status_code == 422
    assert resp.json() == {
        "detail": {"problems": [{"code": "read_scope_restricted", "path": "", "params": {}}]}
    }
    assert jobs.registry._jobs == {}
    assert (await db.execute(select(AutomationRun))).scalars().all() == []
    assert len((await db.execute(select(AuditLogEntry))).scalars().all()) == len(entries)


async def test_run_now_needs_manage_a_known_rule_and_a_boolean(client, world):
    rule = await make_rule(client, world, enabled=True)
    url = f"{URL}/rules/{rule['id']}/run"
    assert (await client.post(url, json={}, headers=world.headers["viewer"])).status_code == 403
    assert (
        await client.post(
            f"{URL}/rules/{uuid.uuid4()}/run", json={}, headers=world.headers["admin"]
        )
    ).status_code == 404
    assert (
        await client.post(url, json={"again": "perhaps"}, headers=world.headers["admin"])
    ).status_code == 422


async def test_run_now_re_validates_the_rule(client, world, db):
    rule = await make_rule(client, world, enabled=True)
    stored = await repo.get_rule(db, rule["id"])
    await repo.update_rule(
        db, rule["id"], data={"definition": {**stored["definition"], "actions": []}}, user_id=None
    )
    resp = await client.post(
        f"{URL}/rules/{rule['id']}/run", json={}, headers=world.headers["admin"]
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "actions_required"


async def test_run_now_is_recorded_but_a_test_run_is_not(client, world, db):
    rule = await make_rule(client, world, enabled=True)
    admin = world.headers["admin"]
    await finished(
        client, admin, await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=admin)
    )
    actions = (await db.execute(select(AuditLogEntry.action))).scalars().all()
    assert "admin.automation.run_started" not in actions
    await finished(
        client,
        admin,
        await client.post(f"{URL}/rules/{rule['id']}/run", json={"again": True}, headers=admin),
    )
    entry = (
        await db.execute(
            select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.run_started")
        )
    ).scalar_one()
    assert entry.target_id == rule["id"] and entry.details["context"]["again"] is True


# --- a draft names cards the caller may read, or tokens of a saved rule -------------------


def link_to(card_id: str) -> list[dict]:
    return [
        {
            "kind": "link_relation",
            "relation_type": "app_to_secret",
            "target": {"kind": "card", "card_id": card_id},
        }
    ]


async def test_a_draft_with_a_raw_id_of_a_hidden_card_is_refused_like_an_unknown_one(
    client, world, db
):
    secret = await create_card(db, card_type="Secret", name="Vault")
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]
    hidden = await client.post(
        f"{URL}/rules/test-run", json=rule_body(actions=link_to(str(secret.id))), headers=headers
    )
    unknown = await client.post(
        f"{URL}/rules/test-run", json=rule_body(actions=link_to(str(uuid.uuid4()))), headers=headers
    )
    assert hidden.status_code == unknown.status_code == 422
    assert hidden.text == unknown.text
    assert hidden.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "actions[0].target", "params": {}}
    ]


async def hidden_target_rule(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Vault")
    await create_card(db, card_type="Application", name="Billing")
    rule = await make_rule(client, world, actions=link_to(str(secret.id)))
    await hide_secret_from(db, "manager")
    detail = (
        await client.get(f"{URL}/rules/{rule['id']}", headers=world.headers["manager"])
    ).json()
    assert "hidden" in detail["actions"][0]["target"]
    return rule, detail, secret


async def test_a_draft_with_a_token_is_refused_without_its_rule(client, world, db):
    _, detail, _ = await hidden_target_rule(client, world, db)
    resp = await client.post(
        f"{URL}/rules/test-run",
        json=rule_body(actions=detail["actions"]),
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "card_ref_unknown"


async def test_a_draft_of_a_saved_rule_keeps_its_hidden_cards_through_their_tokens(
    client, world, db
):
    rule, detail, secret = await hidden_target_rule(client, world, db)
    secret_id = str(secret.id)
    headers = world.headers["manager"]
    started = await client.post(
        f"{URL}/rules/test-run",
        json={**rule_body(actions=detail["actions"]), "rule_id": rule["id"]},
        headers=headers,
    )
    assert started.status_code == 202, started.text
    assert started.json()["rule_id"] == rule["id"]
    job = await finished(client, headers, started)
    assert job["result"]["fired"] == 1
    assert secret_id not in str(job) and "Vault" not in str(job)


async def test_a_token_of_another_rule_is_refused_even_with_a_rule_id(client, world, db):
    _, detail, _ = await hidden_target_rule(client, world, db)
    other = await make_rule(client, world, name="Another")
    resp = await client.post(
        f"{URL}/rules/test-run",
        json={**rule_body(actions=detail["actions"]), "rule_id": other["id"]},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"][0]["code"] == "card_ref_unknown"


async def test_a_draft_of_an_unknown_rule_is_404(client, world):
    resp = await client.post(
        f"{URL}/rules/test-run",
        json={**rule_body(), "rule_id": str(uuid.uuid4())},
        headers=world.headers["admin"],
    )
    assert resp.status_code == 404


async def test_a_draft_of_a_saved_rule_shares_the_slot_of_that_rule(client, world, db, monkeypatch):
    release = asyncio.Event()

    async def slow_scan(rule, **kwargs):
        await release.wait()
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", slow_scan)
    rule = await make_rule(client, world)
    headers = world.headers["manager"]
    first = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    assert first.status_code == 202
    draft = await client.post(
        f"{URL}/rules/test-run", json={**rule_body(), "rule_id": rule["id"]}, headers=headers
    )
    assert draft.status_code == 409
    assert draft.json()["detail"]["job_id"] == first.json()["job_id"]
    release.set()
    await scan_jobs.wait(first.json()["job_id"])


# --- Run now: the busy answer, and no log entry for a run that did not start ---------------


async def test_run_now_while_the_rule_is_running_is_409_and_logs_one_start(
    client, world, db, monkeypatch
):
    release = asyncio.Event()

    async def slow_scan(rule, **kwargs):
        await release.wait()
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", slow_scan)
    rule = await make_rule(client, world, enabled=True)
    headers = world.headers["admin"]
    first = await client.post(f"{URL}/rules/{rule['id']}/run", json={}, headers=headers)
    assert first.status_code == 202
    second = await client.post(f"{URL}/rules/{rule['id']}/run", json={}, headers=headers)
    assert second.status_code == 409
    assert second.json()["detail"] == {
        "error": "job_busy",
        "job_id": first.json()["job_id"],
        "job_kind": "run",
    }
    started = (
        (
            await db.execute(
                select(AuditLogEntry).where(AuditLogEntry.action == "admin.automation.run_started")
            )
        )
        .scalars()
        .all()
    )
    assert len(started) == 1
    release.set()
    await scan_jobs.wait(first.json()["job_id"])


async def _busy_detail(client, world, rule, who, *, held_by):
    """The 409 body ``who`` gets from Run now while ``held_by`` (a user id, or none for the
    scheduler) holds the rule's slot."""
    job = scan_jobs.reserve(
        rule, kind=scan_jobs.KIND_RUN, slot=rule["id"], owner=held_by, rule_id=rule["id"]
    )
    resp = await client.post(f"{URL}/rules/{rule['id']}/run", json={}, headers=world.headers[who])
    jobs.registry.finish(job.id, {})
    assert resp.status_code == 409
    return job, resp.json()["detail"]


async def test_run_now_during_a_scheduled_scan_is_409_without_a_job_to_follow(client, world):
    rule = await make_rule(client, world, enabled=True)
    _, detail = await _busy_detail(client, world, rule, "admin", held_by=None)
    assert detail == {"error": "job_busy", "job_id": None, "job_kind": "run"}


async def test_run_now_names_the_callers_own_running_job(client, world):
    rule = await make_rule(client, world, enabled=True)
    job, detail = await _busy_detail(
        client, world, rule, "admin", held_by=str(world.users["admin"].id)
    )
    assert detail["job_id"] == job.id


async def test_run_now_does_not_hand_out_another_persons_job(client, world):
    rule = await make_rule(client, world, enabled=True)
    _, detail = await _busy_detail(
        client, world, rule, "admin", held_by=str(world.users["granter"].id)
    )
    assert detail["job_id"] is None


async def test_a_run_that_cannot_be_recorded_fails_its_job_and_frees_the_slot(
    client, world, db, monkeypatch
):
    rule = await make_rule(client, world, enabled=True)
    headers, url = world.headers["admin"], f"{URL}/rules/{rule['id']}/run"
    reserved = []
    real_reserve, real_label = scan_jobs.reserve, audit_labels.card_type_label

    def spy(*args, **kwargs):
        reserved.append(real_reserve(*args, **kwargs))
        return reserved[-1]

    async def log_is_down(*args, **kwargs):
        raise RuntimeError("log down")

    monkeypatch.setattr(scan_jobs, "reserve", spy)
    monkeypatch.setattr(audit_labels, "card_type_label", log_is_down)
    try:
        failed = await client.post(url, json={}, headers=headers)
        assert failed.status_code == 500
    except RuntimeError:
        pass  # the test client re-raises what the app did not catch
    assert len(reserved) == 1
    job = jobs.registry.get(reserved[0].id)
    assert job is not None and job.state == "failed" and job.error == "not_started"
    monkeypatch.setattr(audit_labels, "card_type_label", real_label)
    again = await client.post(url, json={}, headers=headers)
    assert again.status_code == 202, again.text
    await scan_jobs.wait(again.json()["job_id"])


async def test_a_draft_of_a_saved_rule_refuses_the_raw_id_of_a_hidden_card_it_holds(
    client, world, db
):
    rule, _, secret = await hidden_target_rule(client, world, db)
    resp = await client.post(
        f"{URL}/rules/test-run",
        json={**rule_body(actions=link_to(str(secret.id))), "rule_id": rule["id"]},
        headers=world.headers["manager"],
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["problems"] == [
        {"code": "card_ref_unknown", "path": "actions[0].target", "params": {}}
    ]


# --- a test run has a slot of its own ----------------------------------------------


@pytest.fixture
def held_test_runs(monkeypatch):
    """Test runs that stay running until released; every other scan ends at once."""
    release = asyncio.Event()
    scanned: list[str] = []

    async def scan(rule, *, trigger_kind, **kwargs):
        if trigger_kind == "test_run":
            await release.wait()
        else:
            scanned.append(trigger_kind)
        return engine.ScanResult(execution_id="x")

    monkeypatch.setattr(engine, "scan", scan)
    return release, scanned


async def _release(release, *started) -> None:
    release.set()
    for resp in started:
        await scan_jobs.wait(resp.json()["job_id"])


async def test_run_now_starts_while_a_test_run_is_going(client, world, held_test_runs):
    release, _ = held_test_runs
    rule = await make_rule(client, world, enabled=True)
    headers = world.headers["admin"]
    test = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    run = await client.post(f"{URL}/rules/{rule['id']}/run", headers=headers)
    assert run.status_code == 202, run.text
    await _release(release, test, run)


async def test_a_scheduled_scan_runs_while_a_test_run_is_going(
    client, world, db, held_test_runs, monkeypatch
):
    release, scanned = held_test_runs

    @asynccontextmanager
    async def session():
        yield db

    async def nothing_queued(now):
        return []

    monkeypatch.setattr(schedule, "async_session", session)
    monkeypatch.setattr(notices, "flush_queue", nothing_queued)
    monkeypatch.setattr(schedule, "_last_checked", None)
    monkeypatch.setattr(schedule, "_last_fired", {})
    monkeypatch.setattr(schedule, "_deferred", set())
    rule = await make_rule(
        client, world, enabled=True, trigger={"kind": "schedule", "cron": "* * * * *"}
    )
    test = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=world.headers["admin"])
    await schedule.tick(datetime(2026, 12, 22, 12, 0, tzinfo=UTC))
    assert scanned == ["schedule"]
    await _release(release, test)


async def test_a_second_test_run_of_the_same_rule_by_the_same_person_answers_409(
    client, world, held_test_runs
):
    release, _ = held_test_runs
    rule = await make_rule(client, world)
    headers = world.headers["manager"]
    first = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    saved = await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
    edited = await client.post(
        f"{URL}/rules/test-run", json=rule_body(rule_id=rule["id"]), headers=headers
    )
    for again in (saved, edited):
        assert again.status_code == 409
        assert again.json()["detail"]["job_id"] == first.json()["job_id"]
    await _release(release, first)


async def test_one_person_can_test_two_rules_at_once(client, world, held_test_runs):
    release, _ = held_test_runs
    headers = world.headers["manager"]
    started = [
        await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=headers)
        for rule in (await make_rule(client, world), await make_rule(client, world, name="B"))
    ]
    assert [s.status_code for s in started] == [202, 202]
    await _release(release, *started)


async def test_two_people_can_test_the_same_rule(client, world, held_test_runs):
    release, _ = held_test_runs
    rule = await make_rule(client, world)
    started = [
        await client.post(f"{URL}/rules/{rule['id']}/test-run", headers=world.headers[who])
        for who in ("manager", "granter")
    ]
    assert [s.status_code for s in started] == [202, 202]
    await _release(release, *started)


async def test_a_running_rule_with_a_deleted_person_fails_as_before_and_shows_why(
    client, world, db
):
    await create_card(db, card_type="Application", name="One")
    user = await create_user(db, role="admin")
    todo = {
        "kind": "create_todo",
        "description_template": "look",
        "assignee": {"kind": "user", "user_id": str(user.id)},
    }
    rule = await make_rule(client, world, actions=[todo], enabled=True)
    await db.delete(user)
    await db.flush()
    headers = world.headers["admin"]
    started = await client.post(f"{URL}/rules/{rule['id']}/run", json={}, headers=headers)
    assert started.status_code == 202, started.text
    await finished(client, headers, started)
    (run,) = (await client.get(f"{URL}/runs", headers=headers)).json()
    assert run["state"] == "failed"
    assert [a["code"] for a in run["summary"]["actions"]] == ["not_found"]
    shown = (await client.get(f"{URL}/rules/{rule['id']}", headers=headers)).json()
    assert [(p["code"], p["path"]) for p in shown["problems"]] == [
        ("person_ref_unknown", "actions[0].assignee")
    ]
