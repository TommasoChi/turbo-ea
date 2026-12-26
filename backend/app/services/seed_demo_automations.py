"""Demo Automations data: paused example rules and a few example runs.

Runs after the base demo seeder, in three steps, each guarded by its own durable ``seed_markers``
entry, never by the rows it created. Nothing here runs a rule, opens a job, sends a notification
or publishes an event: the rules stay paused and the runs are history rows only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.services.automations import (
    actions,
    engine,
    gateway,
    model,
    repository,
    rule_service,
    templates,
)
from app.services.automations.subjects import build_metamodel
from app.services.seed_markers import demo_seed_completed, mark_demo_seed_completed

SEEDER_KEY = "automations"
# Its own marker, so a stack the step above already seeded gets these rules too.
TEMPLATES_SEEDER_KEY = "automations_templates"
# The templates the rules below do not already cover.
TEMPLATE_KEYS = (
    "unowned-cost-centre",
    "low-data-quality",
    "initiative-kickoff",
    "component-end-of-life",
)

# Its own marker too, for a stack both steps above already seeded.
SURVEYS_SEEDER_KEY = "automations_surveys"

_OPTIONS = {"once_per_subject": True, "reconcile": True}

SURVEY_RULE: dict[str, Any] = {
    "name": "Mission-critical application below the data-quality target",
    "description": "Every Monday, surveys the technical owner of such an Application, once.",
    "subject_type": "Application",
    "trigger": {"kind": "schedule", "cron": "0 7 * * 1"},
    "conditions": {
        "mode": "all",
        "members": [
            {"field": "attributes.businessCriticality", "op": "is", "value": "missionCritical"},
            {"field": "data_quality", "op": "lt", "value": 90},
        ],
    },
    "actions": [
        {
            "kind": "send_survey",
            "name_template": "Mission-critical data check, {{today}}",
            "roles": ["technicalApplicationOwner"],
            "fields": [
                {"key": "businessCriticality", "action": "confirm"},
                {"key": "hostingType", "action": "maintain"},
            ],
        }
    ],
    "options": _OPTIONS,
}

RULES: list[dict[str, Any]] = [
    {
        "name": "New application without a business capability",
        "description": "Asks the creator to map a new Application to a business capability.",
        "subject_type": "Application",
        "definition": {
            "trigger": {"kind": "card.created"},
            "conditions": {
                "mode": "all",
                "members": [{"field": "relations.relAppToBC", "op": "has_none"}],
            },
            "actions": [
                {
                    "kind": "create_todo",
                    "description_template": "Map {{card.name}} to a business capability",
                    "assignee": {"kind": "actor"},
                    "due": {"kind": "today_plus", "days": 14},
                }
            ],
            "options": _OPTIONS,
        },
    },
    {
        "name": "End of life within 180 days",
        "description": "Every week, asks the technical owner to plan the successor.",
        "subject_type": "Application",
        "definition": {
            "trigger": {"kind": "schedule", "cron": "30 3 * * 1"},
            "conditions": {
                "mode": "all",
                "members": [
                    {"field": "lifecycle.endOfLife", "op": "within_next_days", "value": 180}
                ],
            },
            "actions": [
                {
                    "kind": "create_todo",
                    "description_template": (
                        "Plan the successor of {{card.name}} (end of life "
                        "{{card.lifecycle.endOfLife}})"
                    ),
                    "assignee": {"kind": "role_holder", "role": "technicalApplicationOwner"},
                    "due": {"kind": "today_plus", "days": 30},
                }
            ],
            "options": {"once_per_subject": True},
        },
    },
    {
        "name": "Application without a technical owner",
        "description": "Every night, raises a risk for a live Application with no technical owner.",
        "subject_type": "Application",
        "definition": {
            "trigger": {"kind": "schedule", "cron": "15 3 * * *"},
            "conditions": {
                "mode": "all",
                "members": [
                    {"field": "stakeholders.technicalApplicationOwner", "op": "has_nobody"},
                    {
                        "field": "lifecycle.phase",
                        "op": "is_one_of",
                        "value": ["active", "phaseIn"],
                    },
                ],
            },
            "actions": [
                {
                    "kind": "create_risk",
                    "title_template": "{{card.name}} has no technical owner",
                    "category": "technology",
                    "probability": "medium",
                    "impact": "high",
                    "owner": {"kind": "role_holder", "role": "businessApplicationOwner"},
                    "target": {"kind": "today_plus", "days": 60},
                }
            ],
            "options": {"once_per_subject": True},
        },
    },
    {
        "name": "Application entered phase-out",
        "description": "Files a draft decision to record the retirement.",
        "subject_type": "Application",
        "definition": {
            "trigger": {"kind": "card.updated"},
            "conditions": {
                "mode": "all",
                "members": [
                    {"field": "change.lifecycle.phase", "op": "entered_phase", "value": "phaseOut"}
                ],
            },
            "actions": [
                {
                    "kind": "create_decision",
                    "title_template": "Retire {{card.name}}",
                    "context_template": (
                        "{{card.name}} entered its phase-out on {{today}}. This record captures "
                        "the retirement decision and its consequences."
                    ),
                }
            ],
            "options": {"once_per_subject": True},
        },
    },
    {
        "name": "Interface added to an approved application",
        "description": "Asks the business owner to review the approval of a live Application.",
        "subject_type": "Application",
        "definition": {
            "trigger": {"kind": "relation.created", "relation_type": "relAppToInterface"},
            "conditions": {
                "mode": "all",
                "members": [
                    {"field": "approval_status", "op": "is", "value": "APPROVED"},
                    {
                        "mode": "any",
                        "members": [
                            {"field": "lifecycle.phase", "op": "is", "value": "active"},
                            {"field": "lifecycle.phase", "op": "is", "value": "phaseIn"},
                        ],
                    },
                ],
            },
            "actions": [
                {
                    "kind": "create_todo",
                    "description_template": (
                        "Review the approval of {{card.name}}: a new interface was linked"
                    ),
                    "assignee": {"kind": "role_holder", "role": "businessApplicationOwner"},
                    "due": {"kind": "today_plus", "days": 14},
                }
            ],
            "options": {"once_per_subject": False, "reconcile": False},
        },
    },
]

# Application names of the base demo seed, in the order the example runs take them.
DEMO_APPS = ("SAP S/4HANA", "SAP Ariba", "SAP SuccessFactors", "Siemens Teamcenter", "Siemens NX")

# (rule index, app index, state, days ago, trigger kind): 6 done, 2 failed, 3 rules, 5 apps.
RUNS: tuple[tuple[int, int, str, int, str], ...] = (
    (0, 0, "done", 26, "card.created"),
    (0, 1, "done", 19, "card.created"),
    (0, 2, "failed", 12, "card.created"),
    (1, 1, "done", 8, "schedule"),
    (1, 3, "done", 8, "schedule"),
    (2, 3, "done", 5, "schedule"),
    (2, 4, "done", 5, "schedule"),
    (2, 0, "failed", 2, "schedule"),
)


async def _metamodel(db: AsyncSession) -> model.Metamodel:
    """The metamodel a save judges a rule against, read in the session in hand (the gateway's own
    reads open sessions of their own). Tags are left out: no demo rule names one."""
    return build_metamodel(await gateway.card_types_in(db), await gateway.relation_types_in(db), [])


def _action_dict(kind: str, state: str) -> tuple[dict[str, Any], dict[str, int]]:
    """One action's entry in a run's summary and the counters it leaves, as the engine writes them."""
    if state == "failed":
        return engine.failed_action(kind, "unexpected_error", {}), {}
    if kind == "create_risk":
        result, counters = actions.ActionResult(kind, "risk_raised"), {"risks_created": 1}
    else:
        result = actions.ActionResult(kind, "todos_created", params={"count": 1})
        counters = {"todos_created": 1}
    return {**result.as_dict(), "status": "done"}, counters


async def _add_runs(db: AsyncSession, rules: dict[int, dict]) -> int:
    cards = {
        c.name: c
        for c in (
            await db.execute(
                select(Card).where(
                    Card.type == "Application",
                    Card.status == "ACTIVE",
                    Card.name.in_(DEMO_APPS),
                )
            )
        ).scalars()
    }
    apps = [cards[n] for n in DEMO_APPS if n in cards]
    now = datetime.now(UTC)
    executions: dict[tuple[int, int], uuid.UUID] = {}  # one sweep of a rule is one execution
    latest: dict[int, tuple[datetime, str]] = {}
    count = 0
    for rule_index, app_index, state, days_ago, trigger in RUNS:
        if rule_index not in rules or app_index >= len(apps):
            continue
        card = apps[app_index]
        run_id = await repository.open_run(
            db,
            rule_id=rules[rule_index]["id"],
            execution_id=executions.setdefault((rule_index, days_ago), uuid.uuid4()),
            subject_id=card.id,
            subject_type=card.type,
            subject_name=card.name,
            trigger_kind=trigger,
        )
        kind = RULES[rule_index]["definition"]["actions"][0]["kind"]
        action, counters = _action_dict(kind, state)
        failed = state == "failed"
        await repository.close_run(
            db,
            run_id,
            state=state,
            summary={"actions": [action], "counters": counters},
            error=action["code"] if failed else None,
            batch_id=None,
        )
        started = now - timedelta(days=days_ago) + timedelta(seconds=count)
        finished = started + timedelta(seconds=2)
        await db.execute(
            update(AutomationRun)
            .where(AutomationRun.id == run_id)
            .values(started_at=started, finished_at=finished)
            .execution_options(synchronize_session=False)
        )
        if rule_index not in latest or finished > latest[rule_index][0]:
            latest[rule_index] = (finished, state)
        count += 1
    for rule_index, (finished, state) in latest.items():
        # What a real run leaves on its rule: the outcome now, at the time the run ended.
        rule_id = rules[rule_index]["id"]
        await repository.stamp_rule_outcome(db, rule_id, state, at=finished)
    return count


async def _add_rule(
    db: AsyncSession, payload: dict[str, Any], mm: model.Metamodel, template_key: str | None
) -> dict | None:
    """Save ``payload`` switched off; ``None``, and nothing saved, when it does not validate."""
    available = frozenset(model.action_kinds_available(can_grant_roles=True))
    if model.structure_problems(payload) + model.validate_rule(
        payload, mm, available_actions=available, available_triggers=model.RELEASED_TRIGGERS
    ):
        return None
    # The columns a save stores for this payload.
    data = {**rule_service.stored_form(payload, enabled=False), "template_key": template_key}
    return await repository.insert_rule(db, data=data, user_id=None)


async def seed_demo_automations(db: AsyncSession) -> dict:
    if await demo_seed_completed(db, SEEDER_KEY):
        return {"skipped": True, "reason": "already seeded"}

    mm = await _metamodel(db)
    invalid: list[str] = []
    rules: dict[int, dict] = {}
    for index, spec in enumerate(RULES):
        payload = {"name": spec["name"], "subject_type": spec["subject_type"], **spec["definition"]}
        rule = await _add_rule(db, payload, mm, None)
        if rule is None:
            invalid.append(spec["name"])
        else:
            rules[index] = rule

    runs = await _add_runs(db, rules)
    await mark_demo_seed_completed(db, SEEDER_KEY)
    await db.flush()
    return {"skipped": False, "rules": len(rules), "runs": runs, "invalid": invalid}


async def seed_demo_automation_templates(db: AsyncSession) -> dict:
    if await demo_seed_completed(db, TEMPLATES_SEEDER_KEY):
        return {"skipped": True, "reason": "already seeded"}

    mm = await _metamodel(db)
    taken = {r["name"] for r in await repository.list_rules(db)}
    invalid: list[str] = []
    rules: list[dict] = []
    for key in TEMPLATE_KEYS:
        t = templates.BY_KEY[key]
        if t.name in taken:
            continue
        payload = templates.build(t, name=t.name, description=t.description, texts={})
        rule = await _add_rule(db, payload, mm, key)
        if rule is None:
            invalid.append(t.name)
        else:
            rules.append(rule)

    # One example delivery, on a rule that notifies.
    notifying = next(
        (r for r in rules if any(a["kind"] == "notify" for a in r["definition"]["actions"])), None
    )
    if notifying:
        await repository.record_summary_run(
            db, rule_id=notifying["id"], execution_id=uuid.uuid4(), people=2, cards=5
        )
    await mark_demo_seed_completed(db, TEMPLATES_SEEDER_KEY)
    await db.flush()
    return {"skipped": False, "rules": len(rules), "invalid": invalid}


async def seed_demo_automation_surveys(db: AsyncSession) -> dict:
    if await demo_seed_completed(db, SURVEYS_SEEDER_KEY):
        return {"skipped": True, "reason": "already seeded"}

    rule = await _add_rule(db, SURVEY_RULE, await _metamodel(db), None)
    await mark_demo_seed_completed(db, SURVEYS_SEEDER_KEY)
    await db.flush()
    invalid = [] if rule else [SURVEY_RULE["name"]]
    return {"skipped": False, "rules": 1 - len(invalid), "invalid": invalid}
