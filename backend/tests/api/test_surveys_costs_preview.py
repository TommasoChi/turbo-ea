import pytest
from sqlalchemy import update

from app.models.card_type import CardType
from app.services import cost_item_types
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.api.survey_yearly_support import COST_FIELD, create_survey_env, make_survey, preview
from tests.conftest import auth_headers, create_card, create_role, create_user

CUR = current_fiscal_year(1)


@pytest.fixture
async def env(db):
    env = await create_survey_env(db, view_permission="costs.view", tag="sv-costs")
    await cost_item_types.create_item(db, "lic", "Licences")
    await cost_item_types.create_item(db, "old", "Old")
    await cost_item_types.update_item(db, "old", archived=True)
    return env


async def draft(client, db, env, ops, *, who="viewer", **survey_kw):
    survey = await make_survey(db, env, COST_FIELD, **survey_kw)
    return await preview(client, env, survey, "costs", ops, who=who)


def set_op(key="lic", amount=100, year=CUR):
    return {"op": "set", "year": year, "key": key, "amount": amount}


async def card_costs_json(client, env, who="admin"):
    r = await client.get(f"/api/v1/cards/{env['card'].id}/costs", headers=auth_headers(env[who]))
    assert r.status_code == 200
    return r.json()


async def test_empty_ops_equals_the_card_route(client, db, env):
    r = await draft(client, db, env, [])
    assert r.status_code == 200
    expected = await card_costs_json(client, env, "viewer")
    assert expected["can_edit"] is False
    assert r.json() == {**expected, "can_edit": True}


async def test_ops_return_the_draft_and_write_nothing(client, db, env):
    before = await card_costs_json(client, env)
    r = await draft(client, db, env, [set_op(amount=250)])
    assert r.status_code == 200
    year = next(y for y in r.json()["years"] if y["fiscal_year"] == CUR)
    assert [(i["key"], i["amount"]) for i in year["items"]] == [("lic", 250)]
    assert await card_costs_json(client, env) == before


async def test_no_response_row_is_404(client, db, env):
    assert (await draft(client, db, env, [], responders=())).status_code == 404


async def test_survey_without_the_field_is_404(client, db, env):
    survey = await make_survey(db, env, None)
    assert (await preview(client, env, survey, "costs", [])).status_code == 404


async def test_inactive_survey_is_400(client, db, env):
    assert (await draft(client, db, env, [], status="closed")).status_code == 400


async def test_hidden_card_is_404(client, db, env):
    await db.execute(
        update(CardType)
        .where(CardType.key == "Application")
        .values(role_permissions={"viewer": {"inventory.view": False}})
    )
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    assert (await draft(client, db, env, [])).status_code == 404


async def test_card_type_without_costs_is_404(client, db, env):
    other = await create_card(db, card_type="Process", name="P", user_id=env["admin"].id)
    survey = await make_survey(db, env, COST_FIELD, card=other)
    assert (await preview(client, env, survey, "costs", [], card=other)).status_code == 404


async def test_no_cost_view_is_403(client, db, env):
    r = await draft(client, db, env, [set_op(amount=777)], who="nocap", responders=("nocap",))
    assert r.status_code == 403
    assert "777" not in r.text


async def test_without_respond_permission_is_403(client, db, env):
    await create_role(db, key="blind", permissions={"inventory.view": True, "costs.view": True})
    env["blind"] = await create_user(db, email="b@sv-costs.com", role="blind")
    r = await draft(client, db, env, [], who="blind", responders=("viewer", "blind"))
    assert r.status_code == 403


async def test_view_without_edit_may_preview(client, db, env):
    assert (await card_costs_json(client, env, "viewer"))["can_edit"] is False
    r = await draft(client, db, env, [set_op()])
    assert r.status_code == 200 and r.json()["can_edit"] is True


async def test_201_ops_is_422(client, db, env):
    r = await draft(client, db, env, [{"op": "confirm", "year": CUR}] * 201)
    assert r.status_code == 422


async def test_amount_over_cap_is_422(client, db, env):
    assert (await draft(client, db, env, [set_op(amount=1e16)])).status_code == 422


async def test_archived_item_is_409_with_code(client, db, env):
    r = await draft(client, db, env, [set_op(key="old")])
    assert r.status_code == 409
    assert r.json()["detail"] == "archived_item"


async def test_unknown_item_is_422(client, db, env):
    assert (await draft(client, db, env, [set_op(key="nope")])).status_code == 422
