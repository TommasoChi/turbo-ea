"""What the Automations routes decide: validating and saving a rule, showing it to a reader and
the words the Security & admin log uses for it.

A route handler calls these and shapes the answer; nothing here knows about HTTP.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.models.relation_type import RelationType
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.models.tag import Tag
from app.models.user import User
from app.services.card_read_scope import CardReadScope

from . import hidden_refs, model, repository
from .subjects import metamodel

DEFINITION_KEYS = ("trigger", "conditions", "actions", "options")


class RuleNotFound(Exception):  # noqa: N818 - named for what the route answers
    pass


class RolePermissionRequired(Exception):  # noqa: N818
    """The rule hands out a stakeholder role and its author may not grant roles."""


class RuleInvalid(Exception):  # noqa: N818
    def __init__(self, problems: list[model.Problem]) -> None:
        super().__init__("the rule has problems")
        self.problems = problems


def as_rule(row: dict) -> dict:
    """A stored rule as the validator reads it: its columns and its definition together."""
    return {"name": row["name"], "subject_type": row["subject_type"], **(row["definition"] or {})}


async def check(
    rule: dict, *, can_grant_roles: bool
) -> tuple[list[model.Problem], list[model.Problem]]:
    """``(problems, warnings)`` of a rule, judged against the metamodel as it is now."""
    mm = await metamodel()
    problems = model.validate_rule(
        rule,
        mm,
        available_actions=frozenset(model.action_kinds_available(can_grant_roles=can_grant_roles)),
        available_triggers=model.RELEASED_TRIGGERS,
    )
    return problems, model.rule_warnings(rule, mm)


def _definition(rule: dict) -> dict:
    return {key: rule[key] for key in DEFINITION_KEYS}


def _stored_form(payload: dict, *, enabled: bool) -> dict:
    """The columns a rule is saved as, defaults filled in."""
    rule = model.normalise_rule({**payload, "enabled": enabled})
    return {
        "name": rule["name"],
        "description": rule["description"],
        "subject_type": rule["subject_type"],
        "enabled": rule["enabled"],
        "definition": _definition(rule),
    }


async def save(
    db: AsyncSession,
    *,
    payload: dict,
    rule_id: uuid.UUID | None,
    user_id: uuid.UUID,
    can_grant_roles: bool,
) -> tuple[dict, dict | None]:
    """Create (``rule_id`` None) or replace a rule; returns ``(saved row, the row it replaced)``.

    A rule that hands out roles needs ``can_grant_roles``; a hidden-card token must stand for a card
    the rule already names; a rule with problems is saved only while it stays off.
    """
    if model.rule_assigns_roles(payload) and not can_grant_roles:
        raise RolePermissionRequired
    stored = None
    if rule_id is not None:
        stored = await repository.get_rule(db, rule_id)
        if stored is None:
            raise RuleNotFound
    restored, token_problems = hidden_refs.unmask(
        _definition(model.normalise_rule(payload)),
        str(rule_id) if rule_id else None,
        stored["definition"] if stored else None,
    )
    if token_problems:
        raise RuleInvalid(token_problems)
    rule = {**payload, **restored}
    problems, _ = await check(rule, can_grant_roles=can_grant_roles)
    if payload["enabled"] and problems:
        raise RuleInvalid(problems)
    data = _stored_form(rule, enabled=payload["enabled"])
    if rule_id is None:
        return await repository.insert_rule(db, data=data, user_id=user_id), None
    saved = await repository.update_rule(db, rule_id, data=data, user_id=user_id)
    if saved is None:
        raise RuleNotFound
    return saved, stored


async def set_enabled(
    db: AsyncSession,
    rule_id: uuid.UUID,
    enabled: bool,
    *,
    user_id: uuid.UUID,
    can_grant_roles: bool,
) -> dict:
    """Switch a rule on (re-validated) or off. Switching a role-granting rule on needs the grant."""
    stored = await repository.get_rule(db, rule_id)
    if stored is None:
        raise RuleNotFound
    rule = as_rule(stored)
    if enabled:
        if model.rule_assigns_roles(rule) and not can_grant_roles:
            raise RolePermissionRequired
        problems, _ = await check(rule, can_grant_roles=can_grant_roles)
        if problems:
            raise RuleInvalid(problems)
    saved = await repository.set_enabled(db, rule_id, enabled, user_id)
    if saved is None:
        raise RuleNotFound
    return saved


async def ensure_runnable(row: dict, *, can_grant_roles: bool) -> dict:
    """``row`` itself when the stored rule has no problem; the scan reads it as it is."""
    problems, _ = await check(as_rule(row), can_grant_roles=can_grant_roles)
    if problems:
        raise RuleInvalid(problems)
    return row


async def draft_for_scan(payload: dict) -> dict:
    """An unsaved rule as the engine reads a stored one, for a test run. A hidden-card token has
    nothing to stand for in a draft, so it is refused like any unknown token."""
    restored, token_problems = hidden_refs.unmask(
        _definition(model.normalise_rule(payload)), None, None
    )
    if token_problems:
        raise RuleInvalid(token_problems)
    rule = {**payload, **restored}
    problems, _ = await check(rule, can_grant_roles=True)
    if problems:
        raise RuleInvalid(problems)
    stored = _stored_form(rule, enabled=False)
    return {"id": str(uuid.uuid4()), **stored}


# --- what a reader sees ----------------------------------------------------------


def _rule_out(
    row: dict, definition: dict, problems: list[model.Problem], warnings: list[model.Problem]
) -> dict:
    return {
        **{k: v for k, v in row.items() if k != "definition"},
        "trigger": definition.get("trigger") or {},
        "conditions": definition.get("conditions") or {"mode": "all", "members": []},
        "actions": definition.get("actions") or [],
        "options": definition.get("options") or {},
        "problems": [p.as_dict() for p in problems],
        "warnings": [p.as_dict() for p in warnings],
    }


async def present(db: AsyncSession, scope: CardReadScope, rows: list[dict]) -> list[dict]:
    """Rules as ``RuleOut`` data for the reader behind ``scope``: problems and warnings of the
    stored rule, the definition with every card the reader cannot read replaced by its token."""
    named = (
        set().union(*(hidden_refs.card_ids(r["definition"] or {}) for r in rows)) if rows else set()
    )
    visible = await hidden_refs.visible_ids(db, scope, named)
    out = []
    for row in rows:
        problems, warnings = await check(as_rule(row), can_grant_roles=True)
        masked = hidden_refs.mask(row["definition"] or {}, str(row["id"]), visible)
        out.append(_rule_out(row, masked, problems, warnings))
    return out


# --- the words of the admin log --------------------------------------------------


def _strings(node: Any) -> Iterable[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def _uuids(texts: Iterable[str]) -> list[uuid.UUID]:
    found = []
    for text in texts:
        try:
            found.append(uuid.UUID(text))
        except ValueError:
            continue
    return found


async def definition_labels(
    db: AsyncSession, subject_type: str, *definitions: dict
) -> dict[str, str]:
    """The label of every key and id the definitions hold, for the audit item builder."""
    labels: dict[str, str] = {}
    schema = await db.scalar(select(CardType.fields_schema).where(CardType.key == subject_type))
    for section in schema or []:
        for field in section.get("fields") or []:
            if field.get("key") and field.get("label"):
                labels[field["key"]] = labels[f"attributes.{field['key']}"] = field["label"]
    for key, label in (await db.execute(select(CardType.key, CardType.label))).all():
        labels[key] = label
    for key, label in (await db.execute(select(RelationType.key, RelationType.label))).all():
        labels[key] = labels[f"relations.{key}"] = label
    roles = await db.execute(
        select(StakeholderRoleDefinition.key, StakeholderRoleDefinition.label).where(
            StakeholderRoleDefinition.card_type_key == subject_type
        )
    )
    for key, label in roles.all():
        labels[key] = labels[f"stakeholders.{key}"] = label
    ids = _uuids({s for d in definitions for s in _strings(d)})
    if ids:
        for table, column in ((Tag, Tag.name), (User, User.display_name), (Card, Card.name)):
            for row_id, label in (
                await db.execute(select(table.id, column).where(table.id.in_(ids)))
            ).all():
                labels[str(row_id)] = label
    return labels
