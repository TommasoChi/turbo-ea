import pytest
from sqlalchemy import update

from app.models.card_type import CardType
from app.models.survey import Survey, SurveyResponse
from app.services import cost_item_types
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

CUR = current_fiscal_year(1)
FIELD = {
    "key": "costs:items",
    "section": "",
    "label": "Costs",
    "type": "cost_items",
    "kind": "cost_items",
    "action": "maintain",
}
RESPOND = {"surveys.respond": True, "inventory.view": True}


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(db, key="viewer", label="Viewer", permissions={**RESPOND, "costs.view": True})
    await create_role(db, key="nocost", label="NoCost", permissions=RESPOND)
    admin = await create_user(db, email="a@sv-costs.com", role="admin")
    viewer = await create_user(db, email="v@sv-costs.com", role="viewer")
    nocost = await create_user(db, email="n@sv-costs.com", role="nocost")
    await create_card_type(db, key="Application")
    await cost_item_types.create_item(db, "lic", "Licences")
    await cost_item_types.create_item(db, "old", "Old")
    await cost_item_types.update_item(db, "old", archived=True)
    card = await create_card(db, card_type="Application", name="ERP", user_id=admin.id)
    return {"admin": admin, "viewer": viewer, "nocost": nocost, "card": card}


async def make_survey(db, env, *, fields=(FIELD,), status="active", responders=("viewer",)):
    survey = Survey(
        name="S",
        target_type_key="Application",
        status=status,
        fields=list(fields),
        created_by=env["admin"].id,
    )
    db.add(survey)
    await db.flush()
    for who in responders:
        db.add(SurveyResponse(survey_id=survey.id, card_id=env["card"].id, user_id=env[who].id))
    await db.flush()
    return survey


def preview_url(survey, card):
    return f"/api/v1/surveys/{survey.id}/respond/{card.id}/costs/preview"


async def preview(client, env, survey, ops, who="viewer"):
    return await client.post(
        preview_url(survey, env["card"]), json={"ops": ops}, headers=auth_headers(env[who])
    )


def set_op(key="lic", amount=100, year=CUR):
    return {"op": "set", "year": year, "key": key, "amount": amount}


async def card_costs_json(client, env, who="admin"):
    r = await client.get(f"/api/v1/cards/{env['card'].id}/costs", headers=auth_headers(env[who]))
    assert r.status_code == 200
    return r.json()


async def test_empty_ops_equals_the_card_route(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [])
    assert r.status_code == 200
    expected = await card_costs_json(client, env, "viewer")
    assert expected["can_edit"] is False
    assert r.json() == {**expected, "can_edit": True}


async def test_ops_return_the_draft_and_write_nothing(client, db, env):
    survey = await make_survey(db, env)
    before = await card_costs_json(client, env)
    r = await preview(client, env, survey, [set_op(amount=250)])
    assert r.status_code == 200
    year = next(y for y in r.json()["years"] if y["fiscal_year"] == CUR)
    assert [(i["key"], i["amount"]) for i in year["items"]] == [("lic", 250)]
    assert await card_costs_json(client, env) == before


async def test_no_response_row_is_404(client, db, env):
    survey = await make_survey(db, env, responders=())
    assert (await preview(client, env, survey, [])).status_code == 404


async def test_survey_without_the_field_is_404(client, db, env):
    survey = await make_survey(db, env, fields=())
    assert (await preview(client, env, survey, [])).status_code == 404


async def test_inactive_survey_is_400(client, db, env):
    survey = await make_survey(db, env, status="closed")
    assert (await preview(client, env, survey, [])).status_code == 400


async def test_hidden_card_is_404(client, db, env):
    survey = await make_survey(db, env)
    await db.execute(
        update(CardType)
        .where(CardType.key == "Application")
        .values(role_permissions={"viewer": {"inventory.view": False}})
    )
    await db.flush()
    PermissionService.invalidate_type_permission_cache()
    assert (await preview(client, env, survey, [])).status_code == 404


async def test_no_cost_view_is_403(client, db, env):
    survey = await make_survey(db, env, responders=("nocost",))
    r = await preview(client, env, survey, [set_op(amount=777)], who="nocost")
    assert r.status_code == 403
    assert "777" not in r.text


async def test_without_respond_permission_is_403(client, db, env):
    await create_role(db, key="blind", permissions={"inventory.view": True, "costs.view": True})
    env["blind"] = await create_user(db, email="b@sv-costs.com", role="blind")
    survey = await make_survey(db, env, responders=("viewer", "blind"))
    assert (await preview(client, env, survey, [], who="blind")).status_code == 403


async def test_view_without_edit_may_preview(client, db, env):
    survey = await make_survey(db, env)
    assert (await card_costs_json(client, env, "viewer"))["can_edit"] is False
    r = await preview(client, env, survey, [set_op()])
    assert r.status_code == 200 and r.json()["can_edit"] is True


async def test_201_ops_is_422(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [{"op": "confirm", "year": CUR}] * 201)
    assert r.status_code == 422


async def test_amount_over_cap_is_422(client, db, env):
    survey = await make_survey(db, env)
    assert (await preview(client, env, survey, [set_op(amount=1e16)])).status_code == 422


async def test_archived_item_is_409_with_code(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [set_op(key="old")])
    assert r.status_code == 409
    assert r.json()["detail"] == "archived_item"


async def test_unknown_item_is_422_with_code(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [set_op(key="nope")])
    assert r.status_code == 422
