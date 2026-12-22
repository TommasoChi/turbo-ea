"""The Automations demo seeder: five paused rules, example runs, once by marker."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.models.automation_hold import AutomationHold
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.models.relation_type import RelationType
from app.models.survey import Survey
from app.schemas.automations import RunOut
from app.services import seed
from app.services.automations import (
    gateway,
    jobs,
    model,
    repository,
    rule_service,
    run_scope,
    templates,
)
from app.services.automations.templates import BY_KEY
from app.services.card_read_scope import CardReadScope
from app.services.event_bus import event_bus
from app.services.seed_demo_automations import (
    RULES,
    SEEDER_KEY,
    TEMPLATE_KEYS,
    TEMPLATES_SEEDER_KEY,
    _metamodel,
    seed_demo_automation_surveys,
    seed_demo_automation_templates,
    seed_demo_automations,
)
from app.services.seed_markers import demo_seed_completed
from tests.conftest import create_card, create_user

APPS = (
    "SAP S/4HANA",
    "SAP Ariba",
    "SAP SuccessFactors",
    "Siemens Teamcenter",
    "Siemens NX",
    "ServiceNow",
)


async def _seed_mm(db) -> None:
    await seed.seed_metamodel(db)


async def _demo_apps(db, names=APPS) -> None:
    await _seed_mm(db)
    for name in names:
        await create_card(db, card_type="Application", name=name, attributes={})


async def _rules(db) -> list[AutomationRule]:
    return list((await db.execute(select(AutomationRule))).scalars())


async def test_seeds_five_paused_rules(db):
    await _demo_apps(db)
    result = await seed_demo_automations(db)
    assert result["skipped"] is False
    assert result["rules"] == 5
    assert result["invalid"] == []
    rules = await _rules(db)
    assert len(rules) == 5
    assert all(r.enabled is False for r in rules)
    assert all(r.subject_type == "Application" for r in rules)
    assert len({r.name for r in rules}) == 5


async def test_all_seeded_rules_validate_against_the_demo_metamodel(db):
    await _demo_apps(db)
    result = await seed_demo_automations(db)
    mm = await _metamodel(db)
    rows = await _rules(db)
    assert len(rows) == 5 and result["invalid"] == []
    for row in rows:
        rule = {"name": row.name, "subject_type": row.subject_type, **row.definition}
        assert model.structure_problems(rule) == []
        problems = model.validate_rule(
            rule,
            mm,
            available_actions=frozenset(model.action_kinds_available(can_grant_roles=True)),
            available_triggers=model.RELEASED_TRIGGERS,
        )
        assert problems == [], (row.name, problems)


async def test_second_call_is_a_no_op_even_after_rules_were_deleted(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    assert await demo_seed_completed(db, SEEDER_KEY)
    for rule in await _rules(db):
        await db.delete(rule)
    await db.flush()
    second = await seed_demo_automations(db)
    assert second["skipped"] is True
    assert await _rules(db) == []


async def test_example_runs_point_at_existing_cards(db):
    await _demo_apps(db)
    result = await seed_demo_automations(db)
    runs = list((await db.execute(select(AutomationRun))).scalars())
    assert len(runs) == 8 == result["runs"]
    assert sorted(r.state for r in runs) == ["done"] * 6 + ["failed"] * 2
    assert len({r.rule_id for r in runs}) == 3
    assert len({r.subject_id for r in runs}) == 5
    assert len({r.execution_id for r in runs}) == 6  # a sweep of one rule is one execution
    assert await repository.run_counts(db) == {"executions": 6, "failed": 2}
    card_ids = set((await db.execute(select(Card.id).where(Card.type == "Application"))).scalars())
    now = datetime.now(UTC)
    for run in runs:
        assert run.subject_id in card_ids
        assert run.subject_type == "Application"
        assert now - timedelta(days=30) <= run.started_at < run.finished_at < now


async def test_run_summaries_and_errors_are_what_the_engine_writes(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    user = await create_user(db)
    scope = await CardReadScope.load(db, user)
    rows = await repository.list_runs(db)
    assert len(rows) == 8
    shown = await run_scope.scrub(db, scope, *(r["summary"] for r in rows))
    for row, summary in zip(rows, shown, strict=True):
        assert summary == row["summary"]
        out = RunOut(**{**row, "summary": summary})
        assert out.summary == row["summary"] and out.error == row["error"]
        assert set(summary) == {"actions", "counters"}
        (action,) = summary["actions"]
        assert set(action) == {"kind", "code", "refs", "params", "status"}
        assert action["status"] == row["state"]
        if row["state"] == "failed":
            assert row["error"] == action["code"] == "unexpected_error"
            assert summary["counters"] == {}
        else:
            assert row["error"] is None
            assert sum(summary["counters"].values()) == 1


async def test_rules_with_runs_show_their_latest_run(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    latest = {}
    for run in await repository.list_runs(db):
        latest.setdefault(run["rule_id"], run)  # newest first
    assert len(latest) == 3
    for rule in await _rules(db):
        run = latest.get(str(rule.id))
        if run is None:
            assert rule.last_run_at is None and rule.last_outcome is None
        else:
            assert rule.last_outcome == run["state"]
            assert rule.last_run_at.isoformat() == run["finished_at"]
    assert {r.name: r.last_outcome for r in await _rules(db)}[
        "Application without a technical owner"
    ] == "failed"


async def test_a_hidden_relation_type_skips_the_rule_that_needs_it_and_names_it(db):
    await _demo_apps(db)
    await db.execute(
        update(RelationType).where(RelationType.key == "relAppToInterface").values(is_hidden=True)
    )
    result = await seed_demo_automations(db)
    assert result["rules"] == 4
    assert result["invalid"] == ["Interface added to an approved application"]


async def test_a_stored_definition_is_what_a_save_stores(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    stored = {r.name: r for r in await _rules(db)}
    for spec in RULES:
        payload = {"name": spec["name"], "subject_type": spec["subject_type"], **spec["definition"]}
        expected = rule_service.stored_form(payload, enabled=False)
        row = stored[spec["name"]]
        assert row.definition == expected["definition"]
        assert row.description == expected["description"]
    assert stored["End of life within 180 days"].definition["options"] == {
        "once_per_subject": True,
        "reconcile": True,
    }


def _templates(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.endswith("template") and isinstance(value, str):
                yield value
            else:
                yield from _templates(value)
    elif isinstance(node, list):
        for item in node:
            yield from _templates(item)


async def test_no_demo_template_names_a_cost_field(db):
    await _demo_apps(db)
    types = {t["key"]: t for t in await gateway.card_types_in(db)}
    cost_fields = set(types["Application"]["cost_fields"])
    assert "costTotalAnnual" in cost_fields  # the check below is not vacuous
    texts = [t for spec in RULES for t in _templates(spec["definition"])]
    assert texts
    for text in texts:
        for token in re.findall(r"\{\{\s*([^}]+?)\s*\}\}", text):
            assert token.split(".")[-1] not in cost_fields, text


async def test_runs_leave_no_hold_behind(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    assert (await db.execute(select(func.count()).select_from(AutomationHold))).scalar_one() == 0


async def test_without_demo_cards_it_inserts_rules_no_runs_and_marks(db):
    await _seed_mm(db)
    result = await seed_demo_automations(db)
    assert result["rules"] == 5
    assert result["runs"] == 0
    assert await demo_seed_completed(db, SEEDER_KEY)
    assert (await db.execute(select(func.count()).select_from(AutomationRun))).scalar_one() == 0


async def test_fewer_than_five_demo_apps_seeds_the_runs_it_can(db):
    await _demo_apps(db, APPS[:2])
    result = await seed_demo_automations(db)
    runs = list((await db.execute(select(AutomationRun))).scalars())
    assert 0 < len(runs) == result["runs"] <= 8
    assert len({r.subject_id for r in runs}) == 2


async def test_a_rule_that_does_not_validate_is_skipped_and_named(db, monkeypatch):
    from app.services import seed_demo_automations as module

    bad = {
        "name": "Broken demo rule",
        "description": "",
        "subject_type": "Application",
        "template_key": None,
        "definition": {
            "trigger": {"kind": "card.created"},
            "conditions": {
                "mode": "all",
                "members": [{"field": "attributes.noSuchField", "op": "is_empty"}],
            },
            "actions": [{"kind": "stop"}],
            "options": {},
        },
    }
    await _demo_apps(db)
    monkeypatch.setattr(module, "RULES", [*module.RULES, bad])
    result = await seed_demo_automations(db)
    assert result["rules"] == 5
    assert result["invalid"] == ["Broken demo rule"]
    assert "Broken demo rule" not in {r.name for r in await _rules(db)}


async def test_a_rule_only_the_structure_check_refuses_is_skipped_and_named(db, monkeypatch):
    from app.services import seed_demo_automations as module

    definition = {
        # A cron that is no text is a fault of shape: the metamodel check lets it through.
        "trigger": {"kind": "card.created", "cron": ["x"]},
        "conditions": {"mode": "all", "members": []},
        "actions": [{"kind": "stop"}],
        "options": {},
    }
    bad = {
        "name": "Malformed demo rule",
        "description": "",
        "subject_type": "Application",
        "template_key": None,
        "definition": definition,
    }
    payload = {"name": bad["name"], "subject_type": "Application", **definition}
    await _demo_apps(db)
    mm = await _metamodel(db)
    available = frozenset(model.action_kinds_available(can_grant_roles=True))
    assert model.structure_problems(payload)
    assert not model.validate_rule(
        payload, mm, available_actions=available, available_triggers=model.RELEASED_TRIGGERS
    )
    monkeypatch.setattr(module, "RULES", [*module.RULES, bad])
    result = await seed_demo_automations(db)
    assert result["rules"] == 5
    assert result["invalid"] == ["Malformed demo rule"]


async def test_no_seeded_rule_is_enabled_and_nothing_runs(db, monkeypatch):
    async def boom(*args, **kwargs):
        raise AssertionError("the seeder must not publish an event")

    def no_job(*args, **kwargs):
        raise AssertionError("the seeder must not open a job")

    monkeypatch.setattr(event_bus, "publish", boom)
    monkeypatch.setattr(jobs.registry, "start", no_job)
    await _demo_apps(db)
    await seed_demo_automations(db)
    rules = await _rules(db)
    assert rules and not any(r.enabled for r in rules)


async def test_template_rules_are_seeded_once_and_paused(db, monkeypatch):
    async def boom(*args, **kwargs):
        raise AssertionError("the seeder must not publish an event")

    def no_job(*args, **kwargs):
        raise AssertionError("the seeder must not open a job")

    monkeypatch.setattr(event_bus, "publish", boom)
    monkeypatch.setattr(jobs.registry, "start", no_job)
    await _seed_mm(db)

    result = await seed_demo_automation_templates(db)

    assert result == {"skipped": False, "rules": 4, "invalid": []}
    assert await demo_seed_completed(db, TEMPLATES_SEEDER_KEY)
    rules = await _rules(db)
    assert {r.template_key for r in rules} == set(TEMPLATE_KEYS)
    for rule in rules:
        template = BY_KEY[rule.template_key]
        payload = templates.build(
            template, name=template.name, description=template.description, texts={}
        )
        expected = rule_service.stored_form(payload, enabled=False)
        assert rule.enabled is False
        assert (rule.name, rule.description) == (template.name, template.description)
        assert rule.definition == expected["definition"]
    (run,) = (await db.execute(select(AutomationRun))).scalars()
    assert (run.trigger_kind, run.state) == ("summary", "done")
    assert run.summary == {"code": "summary_sent", "people": 2, "cards": 5}
    notifying = {r.id for r in rules if any(a["kind"] == "notify" for a in r.definition["actions"])}
    assert run.rule_id in notifying

    for rule in rules:
        await db.delete(rule)
    await db.flush()
    assert (await seed_demo_automation_templates(db))["skipped"] is True
    assert await _rules(db) == []


async def test_a_stack_seeded_by_pr1_gets_the_new_rules(db):
    await _demo_apps(db)
    await seed_demo_automations(db)

    result = await seed_demo_automation_templates(db)

    assert result["skipped"] is False and result["rules"] == 4
    assert len(await _rules(db)) == 9


async def test_no_two_demo_rules_share_a_name(db):
    await _demo_apps(db)
    taken = BY_KEY["initiative-kickoff"].name
    db.add(AutomationRule(name=taken, subject_type="Initiative", definition={}))
    await db.flush()
    await seed_demo_automations(db)

    result = await seed_demo_automation_templates(db)

    assert result["rules"] == 3
    names = [r.name for r in await _rules(db)]
    assert len(names) == len(set(names)) == 9


async def test_every_template_rule_validates_against_the_demo_metamodel(db):
    await _seed_mm(db)
    await seed_demo_automation_templates(db)
    mm = await _metamodel(db)
    rows = await _rules(db)
    assert len(rows) == 4
    for row in rows:
        rule = {"name": row.name, "subject_type": row.subject_type, **row.definition}
        assert model.structure_problems(rule) == []
        problems = model.validate_rule(
            rule,
            mm,
            available_actions=frozenset(model.action_kinds_available(can_grant_roles=True)),
            available_triggers=model.RELEASED_TRIGGERS,
        )
        assert problems == [], (row.name, problems)


async def test_without_a_notifying_rule_there_is_no_delivery_row(db, monkeypatch):
    from app.services import seed_demo_automations as module

    await _seed_mm(db)
    monkeypatch.setattr(module, "TEMPLATE_KEYS", ("low-data-quality",))
    assert (await seed_demo_automation_templates(db))["rules"] == 1
    assert (await db.execute(select(func.count()).select_from(AutomationRun))).scalar_one() == 0


SURVEY_RULE_NAME = "Mission-critical application below the data-quality target"


async def test_the_survey_rule_is_seeded_once_and_paused(db):
    await _demo_apps(db)
    result = await seed_demo_automation_surveys(db)
    assert result == {"skipped": False, "rules": 1, "invalid": []}
    (rule,) = await _rules(db)
    assert (rule.name, rule.enabled) == (SURVEY_RULE_NAME, False)
    (action,) = rule.definition["actions"]
    assert (action["kind"], action["roles"]) == ("send_survey", ["technicalApplicationOwner"])
    assert rule.definition["options"]["once_per_subject"] is True
    assert await demo_seed_completed(db, "automations_surveys")
    await db.delete(rule)
    await db.flush()
    assert (await seed_demo_automation_surveys(db))["skipped"] is True
    assert await _rules(db) == []


async def test_a_stack_seeded_by_pr2_gets_the_survey_rule(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    await seed_demo_automation_templates(db)
    await seed_demo_automation_surveys(db)
    names = [r.name for r in await _rules(db)]
    assert len(names) == len(set(names)) == 10 and SURVEY_RULE_NAME in names


async def test_seeding_sends_no_survey(db):
    await _demo_apps(db)
    await seed_demo_automation_surveys(db)
    for model_ in (Survey, AutomationRun):
        assert await db.scalar(select(func.count()).select_from(model_)) == 0
