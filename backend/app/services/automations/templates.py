"""The rule templates a person starts from: data, and the two functions that read it.

``key`` is what the client translates a template's name, description and texts by, so it never
changes. The texts here are the English source.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

SUMMARY_TITLE = "{{rule.name}}: {{count}} cards"


class UnknownSlotError(ValueError):
    def __init__(self, slot: str) -> None:
        super().__init__(f"unknown text slot: {slot}")
        self.slot = slot


@dataclass(frozen=True)
class Template:
    key: str
    category: str
    name: str
    description: str
    #: A rule payload without its name and description.
    rule: dict[str, Any]


def slots(t: Template) -> dict[str, str]:
    """Slot (``actions.<i>.<param>``) to English text: every text parameter of every action."""
    return {
        f"actions.{i}.{param}": value
        for i, action in enumerate(t.rule["actions"])
        for param, value in action.items()
        if param.endswith("_template")
    }


def build(t: Template, *, name: str, description: str, texts: dict[str, str]) -> dict[str, Any]:
    """The rule payload with the given texts; a slot left out keeps the English one."""
    known = slots(t)
    rule = copy.deepcopy(t.rule)
    for slot, text in texts.items():
        if slot not in known:
            raise UnknownSlotError(slot)
        _, i, param = slot.split(".")
        rule["actions"][int(i)][param] = text
    return {"name": name, "description": description, **rule}


def _role(role: str) -> dict[str, str]:
    return {"kind": "role_holder", "role": role}


def _in_days(days: int) -> dict[str, Any]:
    return {"kind": "today_plus", "days": days}


def _rule(
    subject_type: str,
    trigger: dict[str, Any],
    members: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    options: dict[str, bool] | None = None,
) -> dict[str, Any]:
    return {
        "subject_type": subject_type,
        "trigger": trigger,
        "conditions": {"mode": "all", "members": members},
        "actions": actions,
        "options": options or {"once_per_subject": True, "reconcile": True},
    }


_BUSINESS_OWNER = "businessApplicationOwner"
_TECHNICAL_OWNER = "technicalApplicationOwner"
_UPDATED = {"kind": "card.updated"}
# Every run acts again: with a hold, a card would only be asked about the first time.
_EVERY_RUN = {"once_per_subject": False, "reconcile": False}


def _schedule(cron: str) -> dict[str, str]:
    return {"kind": "schedule", "cron": cron}


TEMPLATES: tuple[Template, ...] = (
    Template(
        key="unowned-cost-centre",
        category="governance",
        name="Costly application without an owner",
        description=(
            "When an application with a high annual cost is updated and nobody holds "
            "the Business Application Owner role, raise a financial risk owned by the technical "
            "owner and notify the technical owner."
        ),
        rule=_rule(
            "Application",
            _UPDATED,
            [
                {"field": "attributes.costTotalAnnual", "op": "gt", "value": 100000},
                {"field": f"stakeholders.{_BUSINESS_OWNER}", "op": "has_nobody"},
            ],
            [
                {
                    "kind": "create_risk",
                    "title_template": "{{card.name}} is costly and has no business owner",
                    "description_template": (
                        "Raised automatically: high annual cost with no Business Application "
                        "Owner assigned."
                    ),
                    "category": "financial",
                    "probability": "high",
                    "impact": "high",
                    "owner": _role(_TECHNICAL_OWNER),
                    "target": _in_days(30),
                },
                {
                    "kind": "notify",
                    "recipients": [_role(_TECHNICAL_OWNER)],
                    "title_template": "{{card.name}} needs a business owner",
                    "message_template": (
                        "A risk was raised because the application is costly and nobody owns it."
                    ),
                    "summary_title_template": SUMMARY_TITLE,
                },
            ],
        ),
    ),
    Template(
        key="eol-within-180-days",
        category="lifecycle",
        name="End of life within 180 days",
        description=(
            "Every night, for applications whose end-of-life date is within the next 180 days, "
            "create a to-do for the technical owner to plan the successor."
        ),
        rule=_rule(
            "Application",
            _schedule("30 3 * * *"),
            [{"field": "lifecycle.endOfLife", "op": "within_next_days", "value": 180}],
            [
                {
                    "kind": "create_todo",
                    "description_template": (
                        "Plan the successor of {{card.name}} "
                        "(end of life {{card.lifecycle.endOfLife}})"
                    ),
                    "assignee": _role(_TECHNICAL_OWNER),
                    "due": _in_days(30),
                }
            ],
        ),
    ),
    Template(
        key="new-app-without-capability",
        category="data_quality",
        name="New application without a business capability",
        description=(
            "When an application is created without a link to any business capability, ask the "
            "person who created it to map it."
        ),
        rule=_rule(
            "Application",
            {"kind": "card.created"},
            [{"field": "relations.relAppToBC", "op": "has_none"}],
            [
                {
                    "kind": "create_todo",
                    "description_template": "Map {{card.name}} to a business capability",
                    "assignee": {"kind": "actor"},
                    "due": _in_days(14),
                }
            ],
        ),
    ),
    Template(
        key="low-data-quality",
        category="data_quality",
        name="Low data quality for a month",
        description=(
            "Every Monday, for applications whose data quality is below 60 and that were last "
            "changed more than 30 days ago, create a to-do for the technical owner."
        ),
        rule=_rule(
            "Application",
            _schedule("0 6 * * 1"),
            [
                {"field": "data_quality", "op": "lt", "value": 60},
                {"field": "updated_at", "op": "more_than_days_ago", "value": 30},
            ],
            [
                {
                    "kind": "create_todo",
                    "description_template": (
                        "Complete the data of {{card.name}} (quality {{card.data_quality}}%)"
                    ),
                    "assignee": _role(_TECHNICAL_OWNER),
                    "due": _in_days(14),
                }
            ],
        ),
    ),
    Template(
        key="phase-out-entered",
        category="lifecycle",
        name="Application entered phase-out",
        description=(
            "When an application's lifecycle enters phase-out, notify its business and technical "
            "owners and file a draft decision to record the retirement."
        ),
        rule=_rule(
            "Application",
            _UPDATED,
            [{"field": "change.lifecycle.phase", "op": "entered_phase", "value": "phaseOut"}],
            [
                {
                    "kind": "notify",
                    "recipients": [_role(_BUSINESS_OWNER), _role(_TECHNICAL_OWNER)],
                    "title_template": "{{card.name}} is being phased out",
                    "message_template": "The lifecycle of {{card.name}} entered phase-out today.",
                    "summary_title_template": SUMMARY_TITLE,
                },
                {
                    "kind": "create_decision",
                    "title_template": "Retire {{card.name}}",
                    "context_template": (
                        "{{card.name}} entered its phase-out on {{today}}. This record captures "
                        "the retirement decision and its consequences."
                    ),
                },
            ],
        ),
    ),
    Template(
        key="initiative-kickoff",
        category="delivery",
        name="Initiative became active",
        description=(
            "When an initiative enters its active phase, file a draft decision for the kick-off "
            "and notify the responsible person."
        ),
        rule=_rule(
            "Initiative",
            _UPDATED,
            [{"field": "change.lifecycle.phase", "op": "entered_phase", "value": "active"}],
            [
                {
                    "kind": "create_decision",
                    "title_template": "Kick-off of {{card.name}}",
                    "context_template": "{{card.name}} became active on {{today}}.",
                },
                {
                    "kind": "notify",
                    "recipients": [_role("responsible")],
                    "title_template": "{{card.name}} is now active",
                    "message_template": "A draft decision record for the kick-off was filed.",
                    "summary_title_template": SUMMARY_TITLE,
                },
            ],
        ),
    ),
    Template(
        key="critical-without-technical-owner",
        category="governance",
        name="Live application without a technical owner",
        description=(
            "Every night, for applications that are active or being phased in and have no "
            "Technical Application Owner, raise a technology risk owned by the business owner."
        ),
        rule=_rule(
            "Application",
            _schedule("15 3 * * *"),
            [
                {"field": f"stakeholders.{_TECHNICAL_OWNER}", "op": "has_nobody"},
                {"field": "lifecycle.phase", "op": "is_one_of", "value": ["active", "phaseIn"]},
            ],
            [
                {
                    "kind": "create_risk",
                    "title_template": "{{card.name}} has no technical owner",
                    "category": "technology",
                    "probability": "medium",
                    "impact": "high",
                    "owner": _role(_BUSINESS_OWNER),
                    "target": _in_days(60),
                }
            ],
        ),
    ),
    Template(
        key="component-end-of-life",
        category="lifecycle",
        name="IT component at end of life",
        description=(
            "Every Monday, for IT components at or approaching end of life, raise a technology "
            "risk and create a to-do for the responsible person to plan the replacement."
        ),
        rule=_rule(
            "ITComponent",
            _schedule("15 4 * * 1"),
            [{"field": "eol.status", "op": "is_one_of", "value": ["eol", "approaching"]}],
            [
                {
                    "kind": "create_risk",
                    "title_template": "{{card.name}} is at end of life ({{card.eol.status}})",
                    "description_template": (
                        "{{card.name}} reaches end of life on {{card.eol.date}} "
                        "({{card.eol.source}} source). Unsupported components carry unpatched "
                        "vulnerabilities and no vendor recourse."
                    ),
                    "category": "technology",
                    "probability": "high",
                    "impact": "high",
                    "owner": _role("responsible"),
                },
                {
                    "kind": "create_todo",
                    "description_template": (
                        "Plan the replacement of {{card.name}} (end of life {{card.eol.date}})"
                    ),
                    "assignee": _role("responsible"),
                    "due": _in_days(30),
                },
            ],
        ),
    ),
    Template(
        key="quarterly-data-refresh",
        category="data_quality",
        name="Quarterly data refresh",
        description=(
            "On the first day of every quarter, send one survey about the applications that are "
            "not fully documented, asking their owners to confirm the criticality and update the "
            "hosting type."
        ),
        rule=_rule(
            "Application",
            _schedule("0 7 1 1,4,7,10 *"),
            [{"field": "data_quality", "op": "lt", "value": 100}],
            [
                {
                    "kind": "send_survey",
                    "name_template": "Quarterly data refresh, {{today}}",
                    "message_template": (
                        "It is time for the quarterly refresh: please confirm the criticality of "
                        "your applications and update their hosting type."
                    ),
                    "roles": ["responsible", _TECHNICAL_OWNER],
                    "fields": [
                        {"key": "businessCriticality", "action": "confirm"},
                        {"key": "hostingType", "action": "maintain"},
                    ],
                }
            ],
            _EVERY_RUN,
        ),
    ),
    Template(
        key="survey-reminder",
        category="data_quality",
        name="Weekly survey reminder",
        description=(
            "Every Monday, for surveys sent at least a week ago and not fully answered, remind "
            "each person who still owes an answer, at most three times per survey."
        ),
        rule=_rule(
            "__surveys__",
            _schedule("0 8 * * 1"),
            [
                {"field": "completion", "op": "lt", "value": 100},
                {"field": "sent_days_ago", "op": "gte", "value": 7},
            ],
            [
                {
                    "kind": "remind_survey",
                    "after_days": 7,
                    "max_reminders": 3,
                    "title_template": "Reminder: {{count}} survey requests waiting for you",
                    "message_template": (
                        "You still have unanswered survey requests in: {{surveys}}. "
                        "It only takes a minute."
                    ),
                }
            ],
            _EVERY_RUN,
        ),
    ),
    Template(
        key="new-provider-webhook",
        category="governance",
        name="New provider, tell another system",
        description=(
            "When a provider is created, send its card to another system, such as a purchasing "
            "tool. Set the address before you turn the rule on."
        ),
        rule=_rule(
            "Provider",
            {"kind": "card.created"},
            [],
            # A name that can never exist: a rule switched on by mistake sends nothing.
            [{"kind": "webhook", "url": "https://hooks.example.invalid/new-provider"}],
            # No catch-up: the first night would call once for every provider already there.
            {"once_per_subject": True, "reconcile": False},
        ),
    ),
)

BY_KEY = {t.key: t for t in TEMPLATES}
