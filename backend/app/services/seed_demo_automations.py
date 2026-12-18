"""Demo Automations data: five paused rules and a few example runs.

Runs after the base demo seeder. Guarded by a durable ``seed_markers`` entry, never by the rows
it created. Nothing here runs a rule, opens a job or publishes an event: the rules stay paused
and the runs are history rows only.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation_run import AutomationRun
from app.models.card import Card
from app.models.card_type import CardType
from app.models.relation_type import RelationType
from app.services import stakeholder_service
from app.services.automations import model, repository
from app.services.automations.subjects import build_metamodel
from app.services.seed_markers import demo_seed_completed, mark_demo_seed_completed

SEEDER_KEY = "automations"

_OPTIONS = {"once_per_subject": True, "reconcile": True}

RULES: list[dict[str, Any]] = [
    {
        "name": "New application without a business capability",
        "description": "Asks the creator to map a new Application to a business capability.",
        "subject_type": "Application",
        "template_key": None,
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
        "template_key": None,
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
        "template_key": None,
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
        "template_key": None,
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
        "template_key": None,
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
    """Read from the session in hand: the gateway opens sessions of its own."""
    types = (await db.execute(select(CardType))).scalars().all()
    roles = await stakeholder_service.roles_by_type(db)
    relations = (await db.execute(select(RelationType))).scalars().all()
    return build_metamodel(
        [
            {
                "key": t.key,
                "subtypes": list(t.subtypes or []),
                "fields_schema": list(t.fields_schema or []),
                "has_hierarchy": t.has_hierarchy,
                "stakeholder_roles": [{"key": r["key"]} for r in roles.get(t.key, [])],
            }
            for t in types
        ],
        [
            {
                "key": r.key,
                "source_type_key": r.source_type_key,
                "target_type_key": r.target_type_key,
            }
            for r in relations
        ],
        [],
    )


async def _add_runs(db: AsyncSession, rule_ids: dict[int, str]) -> int:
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
    count = 0
    for rule_index, app_index, state, days_ago, trigger in RUNS:
        if rule_index not in rule_ids or app_index >= len(apps):
            continue
        card = apps[app_index]
        run_id = await repository.open_run(
            db,
            rule_id=rule_ids[rule_index],
            execution_id=uuid.uuid4(),
            subject_id=card.id,
            subject_type=card.type,
            subject_name=card.name,
            trigger_kind=trigger,
        )
        failed = state == "failed"
        await repository.close_run(
            db,
            run_id,
            state=state,
            summary={} if failed else {"actions": 1},
            error="The assignee could not be resolved." if failed else None,
            batch_id=None,
        )
        started = now - timedelta(days=days_ago, hours=count)
        await db.execute(
            update(AutomationRun)
            .where(AutomationRun.id == run_id)
            .values(started_at=started, finished_at=started + timedelta(seconds=2))
            .execution_options(synchronize_session=False)
        )
        count += 1
    return count


async def seed_demo_automations(db: AsyncSession) -> dict:
    if await demo_seed_completed(db, SEEDER_KEY):
        return {"skipped": True, "reason": "already seeded"}

    mm = await _metamodel(db)
    actions = frozenset(model.action_kinds_available(can_grant_roles=True))
    invalid: list[str] = []
    rule_ids: dict[int, str] = {}
    for index, spec in enumerate(RULES):
        rule = {"name": spec["name"], "subject_type": spec["subject_type"], **spec["definition"]}
        problems = model.validate_rule(
            rule, mm, available_actions=actions, available_triggers=model.RELEASED_TRIGGERS
        )
        if problems:
            invalid.append(spec["name"])
            continue
        row = await repository.insert_rule(db, data={**spec, "enabled": False}, user_id=None)
        rule_ids[index] = row["id"]

    runs = await _add_runs(db, rule_ids)
    await mark_demo_seed_completed(db, SEEDER_KEY)
    await db.flush()
    return {"skipped": False, "rules": len(rule_ids), "runs": runs, "invalid": invalid}
