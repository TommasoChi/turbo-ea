"""Shared setup of the survey routes that carry cost-item or license proposals."""

from sqlalchemy import select

from app.models.card_type import CardType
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


ATTR_FIELD = {"key": "notes", "section": "", "label": "Notes", "type": "text", "action": "maintain"}


async def with_attribute(db, survey):
    """Add a text attribute ``notes`` to the survey and to the Application type's schema."""
    card_type = await db.scalar(select(CardType).where(CardType.key == "Application"))
    card_type.fields_schema = [
        {"section": "G", "fields": [{"key": "notes", "label": "Notes", "type": "text"}]}
    ]
    survey.fields = [*survey.fields, ATTR_FIELD]
    await db.flush()


async def add_card_response(db, survey, env, name, *, who="viewer"):
    """A second Application card with a response row of ``who`` on ``survey``."""
    card = await create_card(db, card_type="Application", name=name, user_id=env["admin"].id)
    db.add(SurveyResponse(survey_id=survey.id, card_id=card.id, user_id=env[who].id))
    await db.flush()
    return card


async def submit_many(client, env, survey, responses, *, who="viewer", card=None):
    card = card or env["card"]
    return await client.post(
        f"/api/v1/surveys/{survey.id}/respond/{card.id}",
        json={"responses": responses},
        headers=auth_headers(env[who]),
    )


async def apply(client, user, survey, response_ids):
    r = await client.post(
        f"/api/v1/surveys/{survey.id}/apply",
        json={"response_ids": [str(i) for i in response_ids]},
        headers=auth_headers(user),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def response_of(db, survey, card):
    row = (
        await db.execute(
            select(SurveyResponse).where(
                SurveyResponse.survey_id == survey.id, SurveyResponse.card_id == card.id
            )
        )
    ).scalar_one()
    await db.refresh(row)
    return row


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
