"""Shared setup of the survey routes that carry cost-item or license proposals."""

from sqlalchemy import select

from app.models.survey import Survey, SurveyResponse
from tests.conftest import auth_headers, create_card, create_card_type, create_role, create_user

RESPOND = {"surveys.respond": True, "inventory.view": True}
COST_FIELD = {
    "key": "costs:items",
    "section": "",
    "label": "Costs",
    "type": "cost_items",
    "kind": "cost_items",
    "action": "maintain",
}
LICENSE_FIELD = {
    "key": "licenses:items",
    "section": "",
    "label": "Licensing",
    "type": "licenses",
    "kind": "licenses",
    "action": "maintain",
}


async def create_survey_env(db, *, view_permission: str, tag: str) -> dict:
    """Roles admin / viewer (respond + ``view_permission``) / nocap (respond only), one user
    each, an Application type, a Process type and an Application card ``ERP``."""
    await create_role(db, key="admin", permissions={"*": True})
    await create_role(
        db, key="viewer", label="Viewer", permissions={**RESPOND, view_permission: True}
    )
    await create_role(db, key="nocap", label="NoCap", permissions=RESPOND)
    env = {
        who: await create_user(db, email=f"{who[0]}@{tag}.com", role=role)
        for who, role in (("admin", "admin"), ("viewer", "viewer"), ("nocap", "nocap"))
    }
    await create_card_type(db, key="Application")
    await create_card_type(db, key="Process", label="Process")
    env["card"] = await create_card(
        db, card_type="Application", name="ERP", user_id=env["admin"].id
    )
    return env


async def make_survey(db, env, field, *, status="active", responders=("viewer",), card=None):
    """A survey holding ``field`` (None: no such field) with a response row per responder."""
    card = card or env["card"]
    survey = Survey(
        name="S",
        target_type_key="Application",
        status=status,
        fields=[field] if field else [],
        created_by=env["admin"].id,
    )
    db.add(survey)
    await db.flush()
    for who in responders:
        db.add(SurveyResponse(survey_id=survey.id, card_id=card.id, user_id=env[who].id))
    await db.flush()
    return survey


async def preview(client, env, survey, kind, ops, *, who="viewer", card=None):
    """POST a draft to ``.../respond/{card}/{kind}/preview`` (kind: costs or licenses)."""
    card = card or env["card"]
    return await client.post(
        f"/api/v1/surveys/{survey.id}/respond/{card.id}/{kind}/preview",
        json={"ops": ops},
        headers=auth_headers(env[who]),
    )


def proposal(ops):
    return {"new_value": {"ops": ops}, "confirmed": False}


async def submit(client, env, survey, key, entry, *, who="viewer"):
    """POST a response holding one ``entry`` under ``key``."""
    return await client.post(
        f"/api/v1/surveys/{survey.id}/respond/{env['card'].id}",
        json={"responses": {key: entry}},
        headers=auth_headers(env[who]),
    )


async def form(client, env, survey, *, who="viewer"):
    r = await client.get(
        f"/api/v1/surveys/{survey.id}/respond/{env['card'].id}", headers=auth_headers(env[who])
    )
    assert r.status_code == 200
    return r.json()


async def stored(db, survey):
    row = (
        await db.execute(select(SurveyResponse).where(SurveyResponse.survey_id == survey.id))
    ).scalar_one()
    await db.refresh(row)
    return row
