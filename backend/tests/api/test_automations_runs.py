"""Automations activity: the run log and the overview, seen through the reader's card read scope."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import update

from app.models.automation_run import AutomationRun
from app.services.automations import repository as repo
from tests.api.automations_support import (  # noqa: F401 - fixtures
    automation_rule_sessions,
    automation_world,
    hide_secret_from,
)
from tests.conftest import create_card

URL = "/api/v1/automations"
DEFINITION = {"trigger": {"kind": "card.created"}, "conditions": None, "actions": [], "options": {}}


async def make_rule(db, name="R") -> dict:
    return await repo.insert_rule(
        db,
        data={
            "name": name,
            "description": "",
            "subject_type": "Application",
            "enabled": True,
            "definition": DEFINITION,
        },
        user_id=None,
    )


async def make_run(db, rule, card=None, *, state="done", summary=None, execution=None) -> str:
    run_id = await repo.open_run(
        db,
        rule_id=rule["id"],
        execution_id=execution or uuid.uuid4(),
        subject_id=card.id if card else None,
        subject_type=card.type if card else None,
        subject_name=card.name if card else None,
        trigger_kind="card.created",
    )
    await repo.close_run(
        db,
        run_id,
        state=state,
        summary=summary or {"actions": [], "counters": {}},
        error=None,
        batch_id=None,
    )
    return str(run_id)


def ref(card) -> dict:
    return {"id": str(card.id), "name": card.name, "type": card.type}


async def test_runs_are_listed_newest_first_with_the_rule_name(client, world, db):
    rule = await make_rule(db, "Tagger")
    card = await create_card(db, card_type="Application", name="Billing")
    first = await make_run(db, rule, card)
    second = await make_run(db, rule, card, state="failed")
    resp = await client.get(f"{URL}/runs", headers=world.headers["viewer"])
    assert resp.status_code == 200
    rows = resp.json()
    assert {r["id"] for r in rows} == {first, second}
    assert rows[0]["rule_name"] == "Tagger" and rows[0]["subject_name"] == "Billing"
    assert set(rows[0]) >= {"state", "trigger_kind", "summary", "started_at", "execution_id"}


async def test_runs_filter_by_rule_subject_and_state(client, world, db):
    one, two = await make_rule(db, "One"), await make_rule(db, "Two")
    a = await create_card(db, card_type="Application", name="A")
    b = await create_card(db, card_type="Application", name="B")
    keep = await make_run(db, one, a, state="failed")
    await make_run(db, one, b)
    await make_run(db, two, a)
    headers = world.headers["admin"]

    async def ids(**params):
        resp = await client.get(f"{URL}/runs", params=params, headers=headers)
        assert resp.status_code == 200, resp.text
        return {r["id"] for r in resp.json()}

    assert await ids(rule_id=one["id"], subject_id=str(a.id), state="failed") == {keep}
    assert len(await ids(rule_id=one["id"])) == 2
    assert len(await ids(subject_id=str(a.id))) == 2
    assert len(await ids(limit=1)) == 1


async def test_runs_reject_a_bad_filter(client, world):
    headers = world.headers["admin"]
    assert (
        await client.get(f"{URL}/runs", params={"limit": 501}, headers=headers)
    ).status_code == 422
    assert (
        await client.get(f"{URL}/runs", params={"limit": 0}, headers=headers)
    ).status_code == 422
    assert (
        await client.get(f"{URL}/runs", params={"state": "weird"}, headers=headers)
    ).status_code == 422
    assert (
        await client.get(f"{URL}/runs", params={"subject_id": "x"}, headers=headers)
    ).status_code == 422


async def test_runs_need_the_view_permission(client, world, db):
    rule = await make_rule(db)
    run = await make_run(db, rule)
    assert (await client.get(f"{URL}/runs", headers=world.headers["nobody"])).status_code == 403
    assert (
        await client.get(f"{URL}/runs/{run}", headers=world.headers["nobody"])
    ).status_code == 403
    assert (await client.get(f"{URL}/overview", headers=world.headers["nobody"])).status_code == 403


async def test_a_run_is_read_by_its_id(client, world, db):
    rule = await make_rule(db)
    card = await create_card(db, card_type="Application", name="Billing")
    run = await make_run(db, rule, card)
    resp = await client.get(f"{URL}/runs/{run}", headers=world.headers["viewer"])
    assert resp.status_code == 200 and resp.json()["id"] == run
    assert (
        await client.get(f"{URL}/runs/{uuid.uuid4()}", headers=world.headers["viewer"])
    ).status_code == 404


async def test_runs_hide_unreadable_cards(client, world, db):
    rule = await make_rule(db)
    open_card = await create_card(db, card_type="Application", name="Billing")
    secret = await create_card(db, card_type="Secret", name="Vault")
    seen = await make_run(db, rule, open_card)
    hidden = await make_run(db, rule, secret, state="failed")
    await hide_secret_from(db, "manager")
    headers = world.headers["manager"]

    listing = await client.get(f"{URL}/runs", headers=headers)
    assert [r["id"] for r in listing.json()] == [seen]
    assert "Vault" not in listing.text and str(secret.id) not in listing.text
    assert (await client.get(f"{URL}/runs/{seen}", headers=headers)).status_code == 200
    assert (await client.get(f"{URL}/runs/{hidden}", headers=headers)).status_code == 404
    by_card = await client.get(
        f"{URL}/runs", params={"subject_id": str(secret.id)}, headers=headers
    )
    assert by_card.json() == []

    overview = await client.get(f"{URL}/overview", headers=headers)
    assert overview.json() == {"rules": 1, "enabled": 1, "executions_30d": 1, "failed_30d": 0}
    admin = await client.get(f"{URL}/overview", headers=world.headers["admin"])
    assert admin.json() == {"rules": 1, "enabled": 1, "executions_30d": 2, "failed_30d": 1}
    assert (
        await client.get(f"{URL}/runs/{hidden}", headers=world.headers["admin"])
    ).status_code == 200


async def test_a_run_of_a_deleted_card_of_a_hidden_type_is_404(client, world, db):
    rule = await make_rule(db)
    secret = await create_card(db, card_type="Secret", name="Vault")
    run = await make_run(db, rule, secret)
    await db.delete(secret)
    await db.flush()
    await hide_secret_from(db, "manager")
    assert (
        await client.get(f"{URL}/runs/{run}", headers=world.headers["manager"])
    ).status_code == 404


async def test_run_summary_drops_unreadable_references(client, world, db):
    rule = await make_rule(db)
    open_card = await create_card(db, card_type="Application", name="Billing")
    secret = await create_card(db, card_type="Secret", name="Vault")
    summary = {
        "actions": [
            {
                "kind": "link_relation",
                "status": "done",
                "code": "relation_linked",
                "refs": [ref(secret), ref(open_card)],
                "params": {},
            },
            {"kind": "stop", "status": "done", "code": "stopped", "refs": [], "params": {}},
        ],
        "counters": {"relations_created": 1},
    }
    run = await make_run(db, rule, open_card, summary=summary)
    await hide_secret_from(db, "manager")
    for url in (f"{URL}/runs", f"{URL}/runs/{run}"):
        resp = await client.get(url, headers=world.headers["manager"])
        assert resp.status_code == 200
        assert "Vault" not in resp.text and str(secret.id) not in resp.text
        assert str(open_card.id) in resp.text
    detail = (await client.get(f"{URL}/runs/{run}", headers=world.headers["manager"])).json()
    assert detail["summary"]["actions"][0]["refs"] == [ref(open_card)]
    assert detail["summary"]["counters"] == {"relations_created": 1}
    admin = await client.get(f"{URL}/runs/{run}", headers=world.headers["admin"])
    assert str(secret.id) in admin.text


async def test_the_overview_counts_rules_and_thirty_days_of_runs(client, world, db):
    rule = await make_rule(db)
    await repo.set_enabled(db, (await make_rule(db, "Off"))["id"], False, None)
    execution = uuid.uuid4()
    card = await create_card(db, card_type="Application", name="A")
    await make_run(db, rule, card, execution=execution)
    await make_run(db, rule, card, state="failed", execution=execution)
    await make_run(db, rule, card)
    resp = await client.get(f"{URL}/overview", headers=world.headers["viewer"])
    assert resp.json() == {"rules": 2, "enabled": 1, "executions_30d": 2, "failed_30d": 1}


async def test_an_old_run_is_not_counted(client, world, db):
    rule = await make_rule(db)
    run = await make_run(db, rule)
    await db.execute(
        update(AutomationRun)
        .where(AutomationRun.id == uuid.UUID(run))
        .values(started_at=AutomationRun.started_at - timedelta(days=40))
    )
    resp = await client.get(f"{URL}/overview", headers=world.headers["viewer"])
    assert resp.json()["executions_30d"] == 0


# --- the runs of one card -------------------------------------------------------------


async def card_runs(client, headers, card_id):
    return await client.get(f"{URL}/cards/{card_id}/runs", headers=headers)


async def age_run(db, run_id, days) -> None:
    await db.execute(
        update(AutomationRun)
        .where(AutomationRun.id == uuid.UUID(run_id))
        .values(started_at=AutomationRun.started_at - timedelta(days=days))
    )


async def test_a_card_without_runs_counts_none(client, world, db):
    card = await create_card(db, card_type="Application", name="One")
    resp = await card_runs(client, world.headers["viewer"], card.id)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "count": 0,
        "last_state": None,
        "last_rule_name": None,
        "last_started_at": None,
    }


async def test_a_card_counts_its_runs_and_shows_the_last_one(client, world, db):
    card = await create_card(db, card_type="Application", name="One")
    other = await create_card(db, card_type="Application", name="Two")
    first, last = await make_rule(db, "First"), await make_rule(db, "Last")
    await age_run(db, await make_run(db, first, card), 2)
    await age_run(db, await make_run(db, first, card), 1)
    newest = await make_run(db, last, card, state="failed")
    await age_run(db, await make_run(db, first, card), 91)  # past retention, not yet purged
    await make_run(db, first, other)
    body = (await card_runs(client, world.headers["viewer"], card.id)).json()
    assert (body["count"], body["last_state"], body["last_rule_name"]) == (3, "failed", "Last")
    run = await repo.get_run(db, newest)
    assert body["last_started_at"] == run["started_at"]


async def test_the_runs_of_a_card_need_the_view_permission(client, world, db):
    card = await create_card(db, card_type="Application", name="One")
    assert (await card_runs(client, world.headers["nobody"], card.id)).status_code == 403


async def test_a_hidden_card_answers_like_an_unknown_one(client, world, db):
    secret = await create_card(db, card_type="Secret", name="Hush")
    await make_run(db, await make_rule(db), secret)
    await hide_secret_from(db, "viewer_only")
    hidden = await card_runs(client, world.headers["viewer"], secret.id)
    unknown = await card_runs(client, world.headers["viewer"], uuid.uuid4())
    assert (hidden.status_code, unknown.status_code) == (404, 404)
    assert hidden.json() == unknown.json()
