import pytest
from sqlalchemy import update

from app.models.card_type import CardType
from app.models.survey import Survey, SurveyResponse
from app.services import license_types
from app.services.fiscal_year import current_fiscal_year
from app.services.permission_service import PermissionService
from tests.conftest import (
    auth_headers,
    create_card,
    create_card_type,
    create_license_type,
    create_role,
    create_user,
)

CUR = current_fiscal_year(1)
FORECAST = CUR + 1
FIELD = {
    "key": "licenses:items",
    "section": "",
    "label": "Licensing",
    "type": "licenses",
    "kind": "licenses",
    "action": "maintain",
}
RESPOND = {"surveys.respond": True, "inventory.view": True}


@pytest.fixture
async def env(db):
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(
        db, key="viewer", label="Viewer", permissions={**RESPOND, "licenses.view": True}
    )
    await create_role(db, key="nolic", label="NoLic", permissions=RESPOND)
    admin = await create_user(db, email="a@sv-lic.com", role="admin")
    viewer = await create_user(db, email="v@sv-lic.com", role="viewer")
    nolic = await create_user(db, email="n@sv-lic.com", role="nolic")
    await create_card_type(db, key="Application")
    await create_license_type(db, "admin", "Admin")
    await create_license_type(db, "old", "Old")
    await license_types.update_item(db, "users", "old", archived=True)
    card = await create_card(db, card_type="Application", name="ERP", user_id=admin.id)
    return {"admin": admin, "viewer": viewer, "nolic": nolic, "card": card}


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


async def preview(client, env, survey, ops, who="viewer"):
    return await client.post(
        f"/api/v1/surveys/{survey.id}/respond/{env['card'].id}/licenses/preview",
        json={"ops": ops},
        headers=auth_headers(env[who]),
    )


def set_op(metric="users", key="admin", licensed=10, actual=8, year=CUR):
    return {
        "op": "set",
        "year": year,
        "metric": metric,
        "key": key,
        "licensed": licensed,
        "actual": actual,
    }


async def card_licenses_json(client, env, who="admin"):
    r = await client.get(f"/api/v1/cards/{env['card'].id}/licenses", headers=auth_headers(env[who]))
    assert r.status_code == 200
    return r.json()


async def test_empty_ops_equals_the_card_route(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [])
    assert r.status_code == 200
    expected = await card_licenses_json(client, env, "viewer")
    assert expected["can_edit"] is False
    assert r.json() == {**expected, "can_edit": True}


async def test_ops_return_the_draft_and_write_nothing(client, db, env):
    survey = await make_survey(db, env)
    before = await card_licenses_json(client, env)
    r = await preview(client, env, survey, [set_op(licensed=25, actual=5)])
    assert r.status_code == 200
    year = next(y for y in r.json()["years"] if y["fiscal_year"] == CUR)
    cells = [(t["key"], t["licensed"], t["actual"]) for m in year["metrics"] for t in m["types"]]
    assert cells == [("admin", 25, 5)]
    assert await card_licenses_json(client, env) == before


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


async def test_no_license_view_is_403(client, db, env):
    survey = await make_survey(db, env, responders=("nolic",))
    assert (await preview(client, env, survey, [set_op()], who="nolic")).status_code == 403


async def test_view_without_edit_may_preview(client, db, env):
    survey = await make_survey(db, env)
    assert (await card_licenses_json(client, env, "viewer"))["can_edit"] is False
    r = await preview(client, env, survey, [set_op()])
    assert r.status_code == 200 and r.json()["can_edit"] is True


async def test_201_ops_is_422(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [{"op": "confirm", "year": CUR}] * 201)
    assert r.status_code == 422


async def test_archived_type_is_409_with_code(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [set_op(key="old")])
    assert r.status_code == 409
    assert r.json()["detail"] == "archived_type"


async def test_forecast_actual_is_422_with_code(client, db, env):
    survey = await make_survey(db, env)
    r = await preview(client, env, survey, [set_op(year=FORECAST, actual=3)])
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)
