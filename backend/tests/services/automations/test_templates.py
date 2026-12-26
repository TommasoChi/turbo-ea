"""The rule templates: data that must stay valid against the seeded metamodel."""

from __future__ import annotations

import re

import pytest

from app.services import seed
from app.services.automations import model, templates
from app.services.seed_demo_automations import _metamodel

KEYS = {
    "unowned-cost-centre": "governance",
    "eol-within-180-days": "lifecycle",
    "new-app-without-capability": "data_quality",
    "low-data-quality": "data_quality",
    "phase-out-entered": "lifecycle",
    "initiative-kickoff": "delivery",
    "critical-without-technical-owner": "governance",
    "component-end-of-life": "lifecycle",
    "quarterly-data-refresh": "data_quality",
    "survey-reminder": "data_quality",
    "new-provider-webhook": "governance",
}


def _all_texts(t: templates.Template) -> list[str]:
    return [t.name, t.description, *templates.slots(t).values()]


def _built(t: templates.Template) -> dict:
    return templates.build(t, name=t.name, description=t.description, texts={})


def test_the_templates_and_their_categories():
    assert {t.key: t.category for t in templates.TEMPLATES} == KEYS


async def test_every_template_is_valid_on_the_seeded_metamodel(db):
    await seed.seed_metamodel(db)
    mm = await _metamodel(db)
    for t in templates.TEMPLATES:
        rule = _built(t)
        assert model.structure_problems(rule) == [], t.key
        problems = model.validate_rule(
            rule,
            mm,
            available_actions=frozenset(model.action_kinds_available(can_grant_roles=False)),
            available_triggers=model.RELEASED_TRIGGERS,
        )
        assert problems == [], (t.key, problems)


async def test_no_template_text_prints_a_cost_field(db):
    await seed.seed_metamodel(db)
    mm = await _metamodel(db)
    costs = {key for info in mm.card_types.values() for key in info.get("cost_fields", ())}
    assert "costTotalAnnual" in costs
    for t in templates.TEMPLATES:
        for text in _all_texts(t):
            assert not [k for k in costs if k in text], (t.key, text)
            # nor the figure its cost condition compares with
            assert not re.search(r"100[,.\s]?000", text), (t.key, text)


def test_no_template_uses_an_unreleased_action():
    for t in templates.TEMPLATES:
        kinds = {a["kind"] for a in _built(t)["actions"]}
        assert kinds <= model.RELEASED_ACTIONS - model.ROLE_ACTIONS, t.key


def test_build_replaces_only_known_slots():
    t = next(t for t in templates.TEMPLATES if t.key == "unowned-cost-centre")
    english = templates.slots(t)
    assert set(english) == {
        "actions.0.title_template",
        "actions.0.description_template",
        "actions.1.title_template",
        "actions.1.message_template",
        "actions.1.summary_title_template",
    }
    rule = templates.build(
        t, name="N", description="D", texts={"actions.1.title_template": "{{card.name}}!"}
    )
    assert (rule["name"], rule["description"], rule["subject_type"]) == ("N", "D", "Application")
    assert rule["actions"][1]["title_template"] == "{{card.name}}!"
    assert rule["actions"][1]["message_template"] == english["actions.1.message_template"]
    # the template itself is untouched
    assert templates.slots(t) == english


@pytest.mark.parametrize(
    "slot", ["actions.0.category", "actions.9.title_template", "name", "actions.0.owner"]
)
def test_build_refuses_an_unknown_slot(slot):
    with pytest.raises(templates.UnknownSlotError) as refused:
        templates.build(templates.TEMPLATES[0], name="N", description="", texts={slot: "x"})
    assert isinstance(refused.value, ValueError) and refused.value.slot == slot


def test_the_quarterly_template_asks_again_every_quarter():
    rule = _built(templates.BY_KEY["quarterly-data-refresh"])
    # With a hold, a card that stays below 100 would only be asked in the first quarter.
    assert rule["options"] == {"once_per_subject": False, "reconcile": False}
    assert rule["trigger"] == {"kind": "schedule", "cron": "0 7 1 1,4,7,10 *"}


def test_no_survey_template_asks_for_a_cost_field():
    surveys = [a for t in templates.TEMPLATES for a in _built(t)["actions"] if "fields" in a]
    assert [f["key"] for a in surveys for f in a["fields"]] == [
        "businessCriticality",
        "hostingType",
    ]


def test_the_reminder_template_chases_week_old_requests():
    rule = _built(templates.BY_KEY["survey-reminder"])
    assert rule["subject_type"] == "__surveys__"
    assert rule["options"] == {"once_per_subject": False, "reconcile": False}
    (action,) = rule["actions"]
    assert (action["kind"], action["after_days"], action["max_reminders"]) == (
        "remind_survey",
        7,
        3,
    )


def test_a_template_rule_holds_and_reconciles_unless_told_otherwise():
    # Called directly: TEMPLATES is built once, at import.
    default = templates._rule("Application", {"kind": "card.updated"}, [], [])
    assert default["options"] == {"once_per_subject": True, "reconcile": True}
    off = {"once_per_subject": False, "reconcile": False}
    told = templates._rule("Application", {"kind": "card.updated"}, [], [], off)
    assert told["options"] == off


def test_the_provider_template_does_not_call_for_existing_providers():
    t = templates.BY_KEY["new-provider-webhook"]
    rule = _built(t)
    assert (t.name, rule["subject_type"], rule["trigger"]) == (
        "New provider, tell another system",
        "Provider",
        {"kind": "card.created"},
    )
    assert rule["options"] == {"once_per_subject": True, "reconcile": False}
    assert rule["conditions"]["members"] == []
    assert rule["actions"] == [
        {"kind": "webhook", "url": "https://hooks.example.invalid/new-provider"}
    ]
