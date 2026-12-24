"""The survey send path as a service (SDK 1.14 groundwork): targeting,
activation, the per-card ``survey.sent`` events, and the field expansion a
programmatic caller uses instead of hand-writing the builder's rows.

``POST /surveys/{id}/send`` and the extension surveys bridge both call
these — one writer, so the response rows and events are identical whichever
path sent the survey (``tests/api/test_surveys_extended.py`` covers the
route end to end)."""

from __future__ import annotations

import json
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.models.event import Event
from app.models.notification import Notification
from app.models.stakeholder import Stakeholder
from app.models.survey import Survey, SurveyResponse
from app.services import survey_service
from app.services.automations import notices, survey_reminders
from tests.conftest import create_card, create_card_type, create_stakeholder_role_def, create_user

FIELDS_SCHEMA = [
    {
        "section": "General",
        "fields": [
            {"key": "costTotalAnnual", "label": "Annual Cost", "type": "cost"},
            {
                "key": "riskLevel",
                "label": "Risk Level",
                "type": "single_select",
                "options": [{"key": "low", "label": "Low"}, {"key": "high", "label": "High"}],
            },
        ],
    }
]


@pytest.fixture
async def env(db):
    await create_card_type(db, key="Application", label="Application", fields_schema=FIELDS_SCHEMA)
    await create_stakeholder_role_def(db, card_type_key="Application", key="responsible")
    owner = await create_user(db, email="owner@test.com", role="member")
    other = await create_user(db, email="other@test.com", role="member")
    a = await create_card(db, card_type="Application", name="A")
    b = await create_card(db, card_type="Application", name="B")
    orphan = await create_card(db, card_type="Application", name="Nobody")
    db.add_all(
        [
            Stakeholder(card_id=a.id, user_id=owner.id, role="responsible"),
            Stakeholder(card_id=b.id, user_id=owner.id, role="responsible"),
            Stakeholder(card_id=b.id, user_id=other.id, role="responsible"),
        ]
    )
    survey = Survey(
        name="Refresh",
        message="Please check",
        target_type_key="Application",
        target_filters={"card_ids": [str(a.id), str(b.id), str(orphan.id)]},
        target_roles=["responsible"],
        fields=[{"key": "costTotalAnnual", "action": "maintain"}],
    )
    db.add(survey)
    await db.flush()
    return {"a": a, "b": b, "orphan": orphan, "owner": owner, "other": other, "survey": survey}


class TestResolveAndActivate:
    async def test_targets_are_one_entry_per_card_and_user(self, db, env):
        targets, matched = await survey_service.resolve_targets(db, env["survey"])
        assert {c.id for c in matched} == {env["a"].id, env["b"].id, env["orphan"].id}
        assert {t["card_id"] for t in targets} == {str(env["a"].id), str(env["b"].id)}
        by_card = {t["card_id"]: t for t in targets}
        assert len(by_card[str(env["b"].id)]["users"]) == 2

    async def test_activation_writes_rows_recipients_and_events(self, db, env):
        survey = env["survey"]
        targets, _ = await survey_service.resolve_targets(db, survey)
        result = await survey_service.activate_survey(
            db, survey, targets, actor_id=None, event_extra={"ext": "rules"}
        )
        assert result.created == 3
        assert survey.status == "active" and survey.sent_at is not None
        rows = (
            (await db.execute(select(SurveyResponse).where(SurveyResponse.survey_id == survey.id)))
            .scalars()
            .all()
        )
        assert len(rows) == 3
        # One notification per person, not per card.
        assert {r["user_id"] for r in result.recipients} == {env["owner"].id, env["other"].id}
        owner_payload = next(r for r in result.recipients if r["user_id"] == env["owner"].id)
        assert owner_payload["link"] == "/todos?tab=surveys"
        assert len(owner_payload["email_items"]) == 2
        other_payload = next(r for r in result.recipients if r["user_id"] == env["other"].id)
        assert other_payload["link"] == f"/surveys/{survey.id}/respond/{env['b'].id}"
        # One survey.sent per surveyed card, carrying the survey id the
        # rollback planner dedupes on and the extension stamp.
        events = (
            (await db.execute(select(Event).where(Event.event_type == "survey.sent")))
            .scalars()
            .all()
        )
        assert {e.card_id for e in events} == {env["a"].id, env["b"].id}
        assert all(e.data["survey_id"] == str(survey.id) for e in events)
        assert all(e.data["ext"] == "rules" for e in events)
        assert events[0].data["card_count"] == 2 and events[0].data["user_count"] == 2
        assert all(e.data["name"] == "Refresh" for e in events)
        assert owner_payload["data"] == {"survey_id": str(survey.id), "card_count": 2}
        assert owner_payload["email_items_title"] == "Cards to review"
        assert survey.sent_at.tzinfo is not None
        assert sorted(result.card_ids) == sorted([env["a"].id, env["b"].id])
        assert sorted(result.user_ids) == sorted([env["owner"].id, env["other"].id])


class TestExpandFields:
    async def test_expands_from_the_metamodel(self, db, env):
        rows = await survey_service.expand_fields(
            db,
            "Application",
            [{"key": "riskLevel", "action": "confirm"}, {"key": "costTotalAnnual"}],
        )
        assert rows[0] == {
            "key": "riskLevel",
            "section": "General",
            "label": "Risk Level",
            "type": "single_select",
            "options": [{"key": "low", "label": "Low"}, {"key": "high", "label": "High"}],
            "action": "confirm",
        }
        assert rows[1]["action"] == "maintain" and "options" not in rows[1]

    async def test_the_first_field_of_a_key_wins_and_blanks_get_defaults(self, db):
        await create_card_type(
            db,
            key="Defaults",
            fields_schema=[
                {"fields": [{"key": "k"}]},
                {"section": "Later", "fields": [{"key": "k", "type": "number"}]},
            ],
        )
        assert await survey_service.expand_fields(db, "Defaults", [{"key": "k"}]) == [
            {"key": "k", "section": "", "label": "k", "type": "text", "action": "maintain"}
        ]

    @pytest.mark.parametrize(
        "item", [pytest.param({}, id="no-key"), pytest.param("riskLevel", id="not-a-dict")]
    )
    async def test_a_field_without_a_key_is_refused(self, db, env, item):
        with pytest.raises(ValueError) as error:
            await survey_service.expand_fields(db, "Application", [item])
        assert str(error.value) == "Each survey field needs a key"

    async def test_the_action_refusal_lists_the_choices(self, db, env):
        with pytest.raises(ValueError) as error:
            await survey_service.expand_fields(
                db, "Application", [{"key": "riskLevel", "action": "delete"}]
            )
        assert str(error.value) == (
            "Field 'riskLevel': action must be one of " + ", ".join(survey_service.FIELD_ACTIONS)
        )

    async def test_refuses_unknown_duplicate_and_bad_action(self, db, env):
        with pytest.raises(ValueError, match="does not exist"):
            await survey_service.expand_fields(db, "Application", [{"key": "nope"}])
        with pytest.raises(ValueError, match="twice"):
            await survey_service.expand_fields(
                db, "Application", [{"key": "riskLevel"}, {"key": "riskLevel"}]
            )
        with pytest.raises(ValueError, match="action"):
            await survey_service.expand_fields(
                db, "Application", [{"key": "riskLevel", "action": "delete"}]
            )
        with pytest.raises(ValueError, match="Unknown card type"):
            await survey_service.expand_fields(db, "Ghost", [{"key": "riskLevel"}])


async def test_deleting_a_survey_removes_its_reminders(db, env):
    survey = env["survey"]
    sid, other = str(survey.id), str(uuid.uuid4())
    user = await create_user(db, email="reminded@test.local")
    rule = {"id": "r-1", "name": "Chase"}

    def reminder(*survey_ids):
        items = [
            {"survey_id": s, "survey_name": "S", "card_id": f"c-{i}"}
            for i, s in enumerate(survey_ids)
        ]
        return survey_reminders.compose(rule, {}, items, date(2026, 12, 22))["data"]

    def notice(*survey_ids):
        owed = [notices.SurveyNotice("u", s, "S", "t", "m") for s in survey_ids]
        return notices.compose_surveys(rule, owed).data

    gone = [
        ("automation_survey_reminder", reminder(sid)),
        ("automation_survey_reminder", reminder(sid, sid)),
        ("automation_notice", notice(sid)),
    ]
    stays = [
        ("automation_survey_reminder", reminder(other)),
        ("automation_survey_reminder", reminder(sid, other)),
        ("automation_notice", notice(sid, other)),
        # another kind of notification about the same survey is not the survey's to delete
        ("comment_added", {"survey_id": sid}),
    ]
    for kind, data in gone + stays:
        db.add(Notification(user_id=user.id, type=kind, title="t", message="m", data=data))
    await db.flush()
    await survey_service.delete_survey(db, survey)
    left = (await db.execute(select(Notification.data))).scalars().all()
    by_json = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows)  # noqa: E731
    assert by_json(left) == by_json(data for _, data in stays)


@pytest.mark.parametrize(
    ("message", "count", "expected"),
    [
        pytest.param("", 1, "You have been asked to review 1 card.", id="one"),
        pytest.param(None, 2, "You have been asked to review 2 cards.", id="many"),
        pytest.param("Hi", 2, "Hi\n\nYou have been asked to review 2 cards.", id="message"),
    ],
)
def test_notification_message(message, count, expected):
    assert survey_service.notification_message(Survey(message=message), count) == expected


async def test_delete_impact_adds_up_every_status_group(db, env):
    survey = env["survey"]
    groups = [
        ("completed", True),
        ("completed", False),
        ("completed", False),
        ("pending", False),
        ("pending", True),
    ]
    for i, (status, applied) in enumerate(groups):
        user = await create_user(db, email=f"impact{i}@test.local")
        db.add(
            SurveyResponse(
                survey_id=survey.id,
                card_id=env["a"].id,
                user_id=user.id,
                status=status,
                applied=applied,
            )
        )
    await db.flush()
    assert await survey_service.delete_impact(db, survey.id) == {
        "requests": 5,
        "pending": 2,
        "answered": 3,
        "applied": 2,
    }
