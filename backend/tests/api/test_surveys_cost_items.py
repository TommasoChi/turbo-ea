from unittest.mock import patch

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card_cost import CardCost
from app.models.card_type import CardType
from app.models.event import Event
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.services import cost_item_types
from app.services.event_bus import event_bus
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.api.survey_yearly_support import (
    COST_FIELD,
    add_card_response,
    apply,
    create_survey_env,
    form,
    make_survey,
    proposal,
    response_of,
    stored,
    submit,
    submit_many,
    with_attribute,
)
from tests.conftest import auth_headers, create_role, create_stakeholder_role_def, create_user

CUR = current_fiscal_year(1)
KEY = "costs:items"


@pytest.fixture
async def env(db):
    env = await create_survey_env(db, view_permission="costs.view", tag="sv-ci")
    await create_role(
        db,
        key="mgr",
        label="Mgr",
        permissions={"surveys.manage": True, "inventory.view": True, "costs.view": True},
    )
    await create_role(
        db,
        key="mgr_nocost",
        label="M2",
        permissions={"surveys.manage": True, "inventory.view": True},
    )
    await create_role(
        db,
        key="applier",
        label="Applier",
        permissions={
            "surveys.manage": True,
            "inventory.view": True,
            "inventory.edit": True,
            "costs.view": True,
            "costs.edit": True,
        },
    )
    env["applier"] = await create_user(db, email="ap@sv-ci.com", role="applier")
    env["mgr"] = await create_user(db, email="m@sv-ci.com", role="mgr")
    env["mgr_nocost"] = await create_user(db, email="m2@sv-ci.com", role="mgr_nocost")
    await cost_item_types.create_item(db, "lic", "Licences")
    await cost_item_types.create_item(db, "old", "Old")
    await cost_item_types.update_item(db, "old", archived=True)
    return env


def op(key="lic", amount=100, year=CUR):
    return {"op": "set", "year": year, "key": key, "amount": amount}


async def test_form_omits_the_field_without_view(client, db, env):
    survey = await make_survey(db, env, COST_FIELD, responders=("nocap",))
    assert (await form(client, env, survey, who="nocap"))["fields"] == []


async def test_form_lists_the_field_with_view_and_no_current_value(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    fields = (await form(client, env, survey))["fields"]
    assert [(f["key"], f["current_value"]) for f in fields] == [(KEY, None)]


async def test_submit_without_view_discards_the_ops(client, db, env):
    survey = await make_survey(db, env, COST_FIELD, responders=("nocap",))
    r = await submit(client, env, survey, KEY, proposal([op()]), who="nocap")
    assert r.status_code == 200
    assert (await stored(db, survey)).responses[KEY] == {
        "current_value": None,
        "new_value": None,
        "confirmed": False,
    }


async def test_submit_stores_ops_with_old(client, db, env):
    db.add(
        CardCost(
            card_id=env["card"].id,
            fiscal_year=CUR,
            items={"lic": {"amount": 1200, "renewal_date": None}},
        )
    )
    await db.flush()
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, proposal([op(amount=1500)]))
    assert r.status_code == 200
    assert (await stored(db, survey)).responses[KEY] == {
        "current_value": None,
        "new_value": {
            "ops": [
                {
                    "op": "set",
                    "year": CUR,
                    "key": "lic",
                    "amount": 1500.0,
                    "renewal_date": None,
                    "old": {"amount": 1200.0, "renewal_date": None},
                }
            ]
        },
        "confirmed": False,
    }


async def test_submit_writes_nothing_to_the_card(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    assert (await submit(client, env, survey, KEY, proposal([op()]))).status_code == 200
    rows = (await db.execute(select(CardCost).where(CardCost.card_id == env["card"].id))).all()
    assert rows == []


async def test_submit_empty_ops_stores_null(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    assert (await submit(client, env, survey, KEY, proposal([]))).status_code == 200
    assert (await stored(db, survey)).responses[KEY]["new_value"] is None


async def test_submit_null_new_value_stores_null(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, {"new_value": None})
    assert r.status_code == 200
    assert (await stored(db, survey)).responses[KEY]["new_value"] is None


async def test_submit_refused_op_is_422_with_index(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, proposal([op(), op(key="old")]))
    assert r.status_code == 422
    assert r.json()["detail"] == {"code": "archived_item", "index": 1}
    row = await stored(db, survey)
    assert row.status == "pending" and not row.responses


async def test_submit_malformed_ops_is_422(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, proposal([{"op": "nope"}]))
    assert r.status_code == 422
    assert (await stored(db, survey)).status == "pending"


async def test_submit_non_dict_new_value_is_422(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, {"new_value": [1]})
    assert r.status_code == 422


async def test_view_lost_before_submit_discards(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    assert [f["key"] for f in (await form(client, env, survey))["fields"]] == [KEY]
    await db.execute(
        update(Role)
        .where(Role.key == "viewer")
        .values(permissions={"surveys.respond": True, "inventory.view": True})
    )
    await db.flush()
    PermissionService.invalidate_role_cache()
    r = await submit(client, env, survey, KEY, proposal([op()]))
    assert r.status_code == 200
    assert (await stored(db, survey)).responses[KEY]["new_value"] is None


async def test_submit_on_a_card_that_became_hidden_discards_the_ops(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await db.execute(
        update(CardType)
        .where(CardType.key == "Application")
        .values(role_permissions={"viewer": {"inventory.view": False}})
    )
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    r = await submit(client, env, survey, KEY, proposal([op()]))
    assert r.status_code == 200, r.text
    assert (await stored(db, survey)).responses[KEY]["new_value"] is None


async def test_responses_list_withholds_from_manager_without_view(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    r = await client.get(
        f"/api/v1/surveys/{survey.id}/responses", headers=auth_headers(env["mgr_nocost"])
    )
    assert r.json()[0]["responses"][KEY] == {
        "current_value": None,
        "new_value": None,
        "confirmed": False,
        "withheld": True,
    }


async def test_responses_list_does_not_withhold_an_empty_proposal(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([]))
    r = await client.get(
        f"/api/v1/surveys/{survey.id}/responses", headers=auth_headers(env["mgr_nocost"])
    )
    entry = r.json()[0]["responses"][KEY]
    assert "withheld" not in entry
    assert entry["new_value"] is None


async def test_responses_list_shows_ops_to_manager_with_view(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    r = await client.get(f"/api/v1/surveys/{survey.id}/responses", headers=auth_headers(env["mgr"]))
    entry = r.json()[0]["responses"][KEY]
    assert "withheld" not in entry
    assert [o["key"] for o in entry["new_value"]["ops"]] == ["lic"]


async def test_form_existing_response_keeps_own_ops_without_withheld_flag(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    entry = (await form(client, env, survey))["existing_responses"][KEY]
    assert "withheld" not in entry
    assert [o["key"] for o in entry["new_value"]["ops"]] == ["lic"]


async def _seed_cost_and_answer(client, db, env):
    db.add(
        CardCost(
            card_id=env["card"].id,
            fiscal_year=CUR,
            items={"lic": {"amount": 1200, "renewal_date": None}},
        )
    )
    await db.flush()
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op(amount=1500)]))
    return survey


async def test_form_existing_response_keeps_own_ops_when_view_is_lost(client, db, env):
    survey = await _seed_cost_and_answer(client, db, env)
    await db.execute(
        update(Role)
        .where(Role.key == "viewer")
        .values(permissions={"surveys.respond": True, "inventory.view": True})
    )
    await db.flush()
    PermissionService.invalidate_role_cache()
    data = await form(client, env, survey)
    assert data["fields"] == []
    entry = data["existing_responses"][KEY]
    assert entry["current_value"] is None
    ops = entry["new_value"]["ops"]
    assert [(o["op"], o["key"], o["amount"]) for o in ops] == [("set", "lic", 1500.0)]
    assert "withheld" not in entry
    assert "old" not in ops[0]
    assert "1200" not in str(entry)


async def test_form_existing_response_keeps_old_while_view_is_held(client, db, env):
    survey = await _seed_cost_and_answer(client, db, env)
    entry = (await form(client, env, survey))["existing_responses"][KEY]
    assert entry["new_value"]["ops"][0]["old"] == {"amount": 1200.0, "renewal_date": None}


@pytest.mark.parametrize("bad", [[], "", 0, [1]])
async def test_submit_falsy_or_non_dict_new_value_is_422(client, db, env, bad):
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(client, env, survey, KEY, {"new_value": bad})
    assert r.status_code == 422
    assert (await stored(db, survey)).status == "pending"


async def test_view_through_a_stakeholder_role_lost_before_submit_discards(client, db, env):
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="finance",
        label="Finance",
        permissions={"card.view_costs": True},
    )
    db.add(Stakeholder(card_id=env["card"].id, user_id=env["nocap"].id, role="finance"))
    await db.flush()
    PermissionService.invalidate_srd_cache()
    survey = await make_survey(db, env, COST_FIELD, responders=("nocap",))
    assert [f["key"] for f in (await form(client, env, survey, who="nocap"))["fields"]] == [KEY]
    await db.execute(delete(Stakeholder).where(Stakeholder.user_id == env["nocap"].id))
    await db.flush()
    PermissionService.invalidate_srd_cache()
    r = await submit(client, env, survey, KEY, proposal([op()]), who="nocap")
    assert r.status_code == 200
    assert (await stored(db, survey)).responses[KEY]["new_value"] is None


# ── Applying a proposal ─────────────────────────────────────────────────────


async def _rows(db, card):
    rows = (await db.execute(select(CardCost).where(CardCost.card_id == card.id))).scalars().all()
    return {r.fiscal_year: r.items for r in rows}


async def _cost_events(db, card):
    return (
        (
            await db.execute(
                select(Event).where(
                    Event.card_id == card.id, Event.event_type == "card.costs_updated"
                )
            )
        )
        .scalars()
        .all()
    )


async def test_apply_writes_the_proposal(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op(amount=250)]))
    rid = (await stored(db, survey)).id
    result = await apply(client, env["applier"], survey, [rid])
    assert result == {"applied": 1, "errors": [], "skipped": []}
    assert (await _rows(db, env["card"]))[CUR]["lic"]["amount"] == 250
    assert len(await _cost_events(db, env["card"])) == 1
    await db.refresh(env["card"])
    assert KEY not in (env["card"].attributes or {})
    assert (await stored(db, survey)).applied is True


async def test_apply_stamps_the_survey_provenance_on_the_cost_event(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op(amount=250)]))
    resp = await stored(db, survey)
    await apply(client, env["applier"], survey, [resp.id])
    (event,) = await _cost_events(db, env["card"])
    assert event.data["survey_id"] == str(survey.id)
    assert event.data["respondent_id"] == str(env["viewer"].id)
    assert event.data["response_id"] == str(resp.id)
    assert event.data["source"] == "card_costs"
    assert event.user_id == env["applier"].id


async def test_apply_without_edit_right_skips_and_applies_the_rest(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await with_attribute(db, survey)
    r = await submit_many(
        client,
        env,
        survey,
        {KEY: proposal([op()]), "notes": {"new_value": "hello", "confirmed": False}},
    )
    assert r.status_code == 200, r.text
    resp = await stored(db, survey)
    result = await apply(client, env["mgr"], survey, [resp.id])
    assert result["applied"] == 1 and result["errors"] == []
    assert result["skipped"] == [
        {
            "response_id": str(resp.id),
            "card_id": str(env["card"].id),
            "phases": [],
            "fields": [KEY],
        }
    ]
    await db.refresh(env["card"])
    assert env["card"].attributes["notes"] == "hello"
    assert KEY not in env["card"].attributes
    assert await _rows(db, env["card"]) == {}
    assert (await stored(db, survey)).applied is True


async def test_apply_skips_the_costs_of_a_card_the_applier_cannot_read(client, db, env):
    await create_role(
        db,
        key="stk_applier",
        label="Stk applier",
        permissions={"surveys.manage": True, "inventory.view": True},
    )
    applier = await create_user(db, email="sk@sv-x.com", role="stk_applier")
    await create_stakeholder_role_def(
        db,
        card_type_key="Application",
        key="finance",
        label="Finance",
        permissions={"card.view_costs": True, "card.edit_costs": True},
    )
    db.add(Stakeholder(card_id=env["card"].id, user_id=applier.id, role="finance"))
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    resp = await stored(db, survey)
    ct = (await db.execute(select(CardType).where(CardType.key == "Application"))).scalar_one()
    ct.role_permissions = {"stk_applier": {"inventory.view": False}}
    await db.flush()
    PermissionService.invalidate_srd_cache()
    PermissionService.invalidate_type_permission_cache()
    result = await apply(client, applier, survey, [resp.id])
    assert result["errors"] == []
    assert result["skipped"] == [
        {
            "response_id": str(resp.id),
            "card_id": str(env["card"].id),
            "phases": [],
            "fields": [KEY],
        }
    ]
    assert await _rows(db, env["card"]) == {}


async def test_apply_proposal_only_counts_as_applied(client, db, env):
    from app.services import survey_apply

    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    resp = await stored(db, survey)
    changed = await survey_apply.apply_response(
        db, survey, resp, env["card"], env["admin"], can_edit_costs=True, deferred_messages=[]
    )
    assert changed is True


async def test_apply_card_changed_meanwhile_fails_only_that_response(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await with_attribute(db, survey)
    other = await add_card_response(db, survey, env, "CRM")
    await cost_item_types.create_item(db, "fresh", "Fresh")
    await submit_many(
        client,
        env,
        survey,
        {KEY: proposal([op()]), "notes": {"new_value": "a", "confirmed": False}},
    )
    await submit_many(
        client,
        env,
        survey,
        {KEY: proposal([op("fresh")]), "notes": {"new_value": "b", "confirmed": False}},
        card=other,
    )
    await cost_item_types.update_item(db, "lic", archived=True)
    first, second = await response_of(db, survey, env["card"]), await response_of(db, survey, other)
    result = await apply(client, env["applier"], survey, [first.id, second.id])
    assert result["applied"] == 1
    assert [e["response_id"] for e in result["errors"]] == [str(first.id)]
    assert result["errors"][0]["error"] == "Cost item 'lic' is archived"
    await db.refresh(first)
    assert first.applied is False
    await db.refresh(env["card"])
    assert "notes" not in env["card"].attributes
    assert await _rows(db, env["card"]) == {}
    await db.refresh(other)
    assert other.attributes["notes"] == "b"
    assert (await _rows(db, other))[CUR]["fresh"]["amount"] == 100


async def test_apply_year_out_of_window_fails_the_response(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    resp = await stored(db, survey)
    old = {"op": "set", "year": CUR - 6, "key": "lic", "amount": 5, "old": None}
    resp.responses = {KEY: {"current_value": None, "new_value": {"ops": [old]}, "confirmed": False}}
    await db.flush()
    result = await apply(client, env["applier"], survey, [resp.id])
    assert result["applied"] == 0
    assert [e["response_id"] for e in result["errors"]] == [str(resp.id)]
    assert await _rows(db, env["card"]) == {}
    await db.refresh(resp)
    assert resp.applied is False


async def test_rolled_back_response_sends_no_cost_message(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    other = await add_card_response(db, survey, env, "CRM")
    await cost_item_types.create_item(db, "fresh", "Fresh")
    await submit(client, env, survey, KEY, proposal([op()]))
    await submit_many(client, env, survey, {KEY: proposal([op("fresh")])}, card=other)
    # fails at apply: its stored year has left the window
    first, second = await response_of(db, survey, env["card"]), await response_of(db, survey, other)
    bad = {"op": "set", "year": CUR - 6, "key": "lic", "amount": 5}
    first.responses = {
        KEY: {"current_value": None, "new_value": {"ops": [bad]}, "confirmed": False}
    }
    await db.flush()
    log = []
    real_commit = AsyncSession.commit

    async def spy_commit(self):
        log.append(("commit", None))
        return await real_commit(self)

    with (
        patch.object(AsyncSession, "commit", spy_commit),
        patch.object(event_bus, "fanout", side_effect=lambda m: log.append(("fanout", m))),
    ):
        result = await apply(client, env["applier"], survey, [first.id, second.id])
    assert result["applied"] == 1
    sent = [m for kind, m in log if kind == "fanout"]
    last_commit = max(i for i, (kind, _) in enumerate(log) if kind == "commit")
    assert all(i > last_commit for i, (kind, _) in enumerate(log) if kind == "fanout")
    costs = [m["card_id"] for m in sent if m["event"] == "card.costs_updated"]
    assert costs == [str(other.id)]


async def test_apply_source_removed_meanwhile_fails_the_response(client, db, env):
    db.add(
        CardCost(
            card_id=env["card"].id,
            fiscal_year=CUR - 1,
            items={"lic": {"amount": 10, "renewal_date": None}},
        )
    )
    await db.flush()
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(
        client,
        env,
        survey,
        KEY,
        proposal([{"op": "copy_to_forecast", "year": CUR - 1, "key": "lic"}]),
    )
    assert r.status_code == 200, r.text
    await db.execute(delete(CardCost))
    resp = await stored(db, survey)
    result = await apply(client, env["applier"], survey, [resp.id])
    assert result["applied"] == 0
    assert result["errors"] == [
        {"response_id": str(resp.id), "error": f"'lic' has no amount in FY{CUR - 1}"}
    ]
    await db.refresh(resp)
    assert resp.applied is False


async def test_apply_remove_of_a_row_gone_meanwhile_is_a_harmless_no_op(client, db, env):
    db.add(
        CardCost(
            card_id=env["card"].id,
            fiscal_year=CUR,
            items={"lic": {"amount": 10, "renewal_date": None}},
        )
    )
    await db.flush()
    survey = await make_survey(db, env, COST_FIELD)
    r = await submit(
        client, env, survey, KEY, proposal([{"op": "remove", "year": CUR, "key": "lic"}])
    )
    assert r.status_code == 200, r.text
    await db.execute(delete(CardCost))
    resp = await stored(db, survey)
    result = await apply(client, env["applier"], survey, [resp.id])
    assert result == {"applied": 1, "errors": [], "skipped": []}
    assert await _rows(db, env["card"]) == {}


async def test_apply_stored_malformed_proposal_fails_the_response(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    resp = await stored(db, survey)
    resp.responses = {KEY: {**resp.responses[KEY], "new_value": {"ops": [{"op": "nope"}]}}}
    await db.flush()
    result = await apply(client, env["applier"], survey, [resp.id])
    assert result["applied"] == 0
    assert result["errors"] == [{"response_id": str(resp.id), "error": "Malformed proposal"}]
    await db.refresh(resp)
    assert resp.applied is False


async def test_apply_response_refuses_a_proposal_without_a_message_sink(client, db, env):
    from app.services import survey_apply

    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
    resp = await stored(db, survey)
    with pytest.raises(ValueError, match="deferred_messages"):
        await survey_apply.apply_response(
            db, survey, resp, env["card"], env["admin"], can_edit_costs=True, can_edit_licenses=True
        )
    assert await _rows(db, env["card"]) == {}
