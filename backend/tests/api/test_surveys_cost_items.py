import pytest
from sqlalchemy import delete, select, update

from app.models.card_cost import CardCost
from app.models.role import Role
from app.models.stakeholder import Stakeholder
from app.services import cost_item_types
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.api.survey_yearly_support import (
    COST_FIELD,
    create_survey_env,
    form,
    make_survey,
    proposal,
    stored,
    submit,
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


async def test_form_existing_response_keeps_own_ops_when_view_is_lost(client, db, env):
    survey = await make_survey(db, env, COST_FIELD)
    await submit(client, env, survey, KEY, proposal([op()]))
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
    assert entry["new_value"] is not None
    assert "withheld" not in entry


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
