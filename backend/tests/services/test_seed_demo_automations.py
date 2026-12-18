"""The Automations demo seeder: five paused rules, example runs, once by marker."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models.automation_hold import AutomationHold
from app.models.automation_rule import AutomationRule
from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.services import seed
from app.services.automations import jobs, model
from app.services.automations.subjects import build_metamodel
from app.services.event_bus import event_bus
from app.services.seed_demo_automations import SEEDER_KEY, seed_demo_automations
from app.services.seed_markers import demo_seed_completed
from tests.conftest import create_card

APPS = (
    "SAP S/4HANA",
    "SAP Ariba",
    "SAP SuccessFactors",
    "Siemens Teamcenter",
    "Siemens NX",
    "ServiceNow",
)


async def _metamodel(db) -> None:
    await seed.seed_metamodel(db)


async def _demo_apps(db, names=APPS) -> None:
    await _metamodel(db)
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
    await seed_demo_automations(db)
    from app.models.card_type import CardType
    from app.models.relation_type import RelationType
    from app.services import stakeholder_service

    types = (await db.execute(select(CardType))).scalars().all()
    roles = await stakeholder_service.roles_by_type(db)
    mm = build_metamodel(
        [
            {
                "key": c.key,
                "subtypes": list(c.subtypes or []),
                "fields_schema": list(c.fields_schema or []),
                "has_hierarchy": c.has_hierarchy,
                "stakeholder_roles": [{"key": r["key"]} for r in roles.get(c.key, [])],
            }
            for c in types
        ],
        [
            {
                "key": r.key,
                "source_type_key": r.source_type_key,
                "target_type_key": r.target_type_key,
            }
            for r in (await db.execute(select(RelationType))).scalars()
        ],
        [],
    )
    for row in await _rules(db):
        rule = {"name": row.name, "subject_type": row.subject_type, **row.definition}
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
    card_ids = set((await db.execute(select(Card.id).where(Card.type == "Application"))).scalars())
    now = datetime.now(UTC)
    for run in runs:
        assert run.subject_id in card_ids
        assert run.subject_type == "Application"
        assert now - timedelta(days=30) <= run.started_at < run.finished_at < now
    assert all(r.error for r in runs if r.state == "failed")


async def test_runs_leave_no_hold_behind(db):
    await _demo_apps(db)
    await seed_demo_automations(db)
    assert (await db.execute(select(func.count()).select_from(AutomationHold))).scalar_one() == 0


async def test_without_demo_cards_it_inserts_rules_no_runs_and_marks(db):
    await _metamodel(db)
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
    assert all(r.last_run_at is None for r in rules)


@pytest.mark.parametrize("key", ["relAppToInterface", "technicalApplicationOwner"])
def test_the_keys_the_rules_name_are_in_the_seed_metamodel(key):
    text = repr((seed.TYPES, seed._APP_ROLES, seed.RELATIONS))
    assert key in text
