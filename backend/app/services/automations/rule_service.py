"""What the Automations routes decide: validating and saving a rule, showing it to a reader and
the words the Security & admin log uses for it.

A route handler calls these and shapes the answer; nothing here knows about HTTP.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import NamedTuple

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models.card_type import CardType
from app.models.relation_type import RelationType
from app.models.stakeholder_role_definition import StakeholderRoleDefinition
from app.services.card_read_scope import CardReadScope

from . import gateway, hidden_refs, model, repository, settings, webhook_secrets, webhook_url
from .subjects import metamodel

DEFINITION_KEYS = ("trigger", "conditions", "actions", "options")


class RuleNotFound(Exception):  # noqa: N818 - named for what the route answers
    pass


class RuleInvalid(Exception):  # noqa: N818
    def __init__(self, problems: list[model.Problem]) -> None:
        super().__init__("the rule has problems")
        self.problems = problems


def as_rule(row: dict) -> dict:
    """A stored rule as the validator reads it: its columns and its definition together."""
    return {"name": row["name"], "subject_type": row["subject_type"], **(row["definition"] or {})}


class WebhookSetup(NamedTuple):
    """The instance's allowed hosts and the names of its signing secrets."""

    hosts: frozenset[str]
    secrets: frozenset[str]


async def webhook_setup(db: AsyncSession) -> WebhookSetup:
    hosts = (await settings.load(db)).webhook_allow_hosts
    return WebhookSetup(frozenset(hosts), frozenset(await webhook_secrets.names(db)))


def _calls_out(rule: dict) -> bool:
    actions = rule.get("actions")
    return isinstance(actions, list) and any(
        isinstance(a, dict) and a.get("kind") == "webhook" for a in actions
    )


async def _setup_for(db: AsyncSession, rules: list[dict]) -> WebhookSetup | None:
    """The setup, read once for all of ``rules`` and only when one of them calls out."""
    return await webhook_setup(db) if any(map(_calls_out, rules)) else None


async def check(
    rule: dict, *, can_grant_roles: bool, webhooks: WebhookSetup | None = None
) -> tuple[list[model.Problem], list[model.Problem]]:
    """``(problems, warnings)`` of a rule, judged against the metamodel as it is now."""
    mm = await metamodel()
    problems = model.validate_rule(
        rule,
        mm,
        available_actions=frozenset(model.action_kinds_available(can_grant_roles=can_grant_roles)),
        available_triggers=model.RELEASED_TRIGGERS,
    )
    if _calls_out(rule):
        if webhooks is None:
            async with async_session() as db:
                webhooks = await webhook_setup(db)
        problems += model.webhook_setup_problems(rule, *webhooks)
    return problems, model.rule_warnings(rule, mm)


async def reference_problems(db: AsyncSession, rules: Sequence[dict]) -> list[list[model.Problem]]:
    """For each rule, the cards and people it names by id that do not exist. It tells a deleted card
    from a hidden one, so only a caller who reads every card may see the answer."""
    named = [(hidden_refs.raw_refs(rule), model.user_refs(rule)) for rule in rules]
    cards, users = await gateway.existing_ids(
        db,
        cards={i for refs, _ in named for i, _ in refs},
        users={i for _, refs in named for i, _ in refs},
    )
    return [
        [
            model.unknown_card_ref(path)
            for i, path in card_refs
            if hidden_refs.canonical_id(i) not in cards
        ]
        + [
            model.unknown_person_ref(path)
            for i, path in user_refs
            if model.canonical_user_id(i) not in users
        ]
        for card_refs, user_refs in named
    ]


def _definition(rule: dict) -> dict:
    return {key: rule[key] for key in DEFINITION_KEYS}


def stored_form(payload: dict, *, enabled: bool) -> dict:
    """The columns a rule is saved as, defaults filled in."""
    rule = model.normalise_rule({**payload, "enabled": enabled})
    return {
        "name": rule["name"],
        "description": rule["description"],
        "subject_type": rule["subject_type"],
        "enabled": rule["enabled"],
        "definition": _definition(rule),
    }


def require_role_grant(rule: dict, *, can_grant_roles: bool) -> None:
    """Refuse (``role_permission_required`` at each role action) a rule that hands out stakeholder
    roles to a caller without ``automations.grant_roles``: the one gate for saving, switching on,
    running and clearing the holds of such a rule."""
    if can_grant_roles:
        return
    if problems := model.role_permission_problems(rule):
        raise RuleInvalid(problems)


class CostAccess(NamedTuple):
    """The caller's GLOBAL ``costs.view`` and ``costs.edit``: a rule runs on every card of its
    type, so the per-card stakeholder grants do not count."""

    view: bool
    edit: bool


async def require_cost_access(rule: dict, costs: CostAccess) -> None:
    """Refuse (``cost_view_required`` / ``cost_edit_required``, at the condition member or action)
    a rule that reads or writes a cost field of its card type for a caller without the cost
    permissions: the one gate for saving, switching on and both kinds of test run, and Run now."""
    if costs.view and costs.edit:
        return
    subject_type = rule.get("subject_type")
    info = (
        (await metamodel()).card_types.get(subject_type, {})
        if isinstance(subject_type, str)
        else {}
    )
    if problems := model.cost_use_problems(
        rule, info.get("cost_fields", ()), can_view=costs.view, can_edit=costs.edit
    ):
        raise RuleInvalid(problems)


def require_full_read_scope(scope: CardReadScope) -> None:
    """Refuse (``read_scope_restricted``) a caller who cannot read every card: a rule's unattended
    runs read every card of its type, so such a caller may neither save a rule nor switch one on."""
    if not scope.is_unrestricted(mode="module"):
        raise RuleInvalid([model.read_scope_restricted_problem()])


def _survey_permission_paths(rule: dict) -> list[str]:
    """What in the rule needs ``surveys.manage``."""
    paths = ["subject_type"] if rule.get("subject_type") == model.SURVEY_SUBJECT else []
    return paths + [
        f"actions[{i}].kind"
        for i, action in enumerate(rule.get("actions") or [])
        if action.get("kind") == "send_survey"
    ]


def require_survey_access(rule: dict, *, can_manage: bool, scope: CardReadScope) -> None:
    """The one gate for survey rights: saving, switching on, both kinds of test run, Run now and
    clearing the holds. A rule about surveys also needs a read scope over every card."""
    if (paths := _survey_permission_paths(rule)) and not can_manage:
        raise RuleInvalid([model.survey_permission_problem(p) for p in paths])
    if rule.get("subject_type") == model.SURVEY_SUBJECT:
        require_full_read_scope(scope)


async def _raw_ref_problems(
    db: AsyncSession, scope: CardReadScope, definition: dict
) -> list[model.Problem]:
    """A ``card_ref_unknown`` for every card named by its id that the caller cannot read. A card
    that does not exist gets the same answer, so the answer says nothing about either."""
    refs = hidden_refs.raw_refs(definition)
    if not refs:
        return []
    readable = {
        hidden_refs.canonical_id(i)
        for i in await hidden_refs.visible_ids(db, scope, {i for i, _ in refs})
    }
    return [
        model.unknown_card_ref(path)
        for i, path in refs
        if hidden_refs.canonical_id(i) not in readable
    ]


async def _restore(
    db: AsyncSession,
    scope: CardReadScope,
    payload: dict,
    stored: dict | None,
) -> dict:
    """The payload's definition with each token turned back into the card the stored rule holds.
    A card named by its id must be one the caller can read, even when the rule already holds it:
    the way to keep a card the caller cannot read is its token."""
    if problems := [*model.identity_problems(payload), *model.structure_problems(payload)]:
        raise RuleInvalid(problems)
    definition = _definition(model.normalise_rule(payload))
    raw_problems = await _raw_ref_problems(db, scope, definition)
    rule_id = str(stored["id"]) if stored else None
    restored, token_problems = hidden_refs.unmask(
        definition, rule_id, stored["definition"] if stored else None
    )
    if raw_problems or token_problems:
        raise RuleInvalid([*raw_problems, *token_problems])
    return {**payload, **hidden_refs.canonicalise(restored)}


async def save(
    db: AsyncSession,
    *,
    payload: dict,
    rule_id: uuid.UUID | None,
    user_id: uuid.UUID,
    can_grant_roles: bool,
    scope: CardReadScope,
    costs: CostAccess,
    can_manage_surveys: bool,
    template_key: str | None = None,
) -> tuple[dict, dict | None]:
    """Create (``rule_id`` None) or replace a rule; returns ``(saved row, the row it replaced)``.

    A caller whose read scope misses a card cannot save; a rule that hands out roles needs
    ``can_grant_roles``; a rule that uses a cost field needs ``costs``; a rule of the wrong shape
    or size is never stored; a card must be one the caller can read, or the token of one the rule
    holds; a rule with other problems is saved only while it stays off.
    """
    require_full_read_scope(scope)
    require_role_grant(payload, can_grant_roles=can_grant_roles)
    await require_cost_access(payload, costs)
    require_survey_access(payload, can_manage=can_manage_surveys, scope=scope)
    stored = None
    if rule_id is not None:
        stored = await repository.get_rule(db, rule_id)
        if stored is None:
            raise RuleNotFound
    rule = await _restore(db, scope, payload, stored)
    webhooks = await _setup_for(db, [rule])
    problems, _ = await check(rule, can_grant_roles=can_grant_roles, webhooks=webhooks)
    if payload["enabled"]:
        problems += (await reference_problems(db, [rule]))[0]
        if problems:
            raise RuleInvalid(problems)
    data = stored_form(rule, enabled=payload["enabled"])
    if rule_id is None:
        # Set once, at creation: an edit writes no template_key, so the stored one stays.
        if template_key:
            data["template_key"] = template_key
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
    scope: CardReadScope,
    costs: CostAccess,
    can_manage_surveys: bool,
) -> dict:
    """Switch a rule on (re-validated) or off. Switching on needs a read scope over every card,
    the grant when the rule hands out roles and the cost permissions its cost fields need."""
    stored = await repository.get_rule(db, rule_id)
    if stored is None:
        raise RuleNotFound
    rule = as_rule(stored)
    if enabled:
        require_full_read_scope(scope)
        require_role_grant(rule, can_grant_roles=can_grant_roles)
        await require_cost_access(rule, costs)
        require_survey_access(rule, can_manage=can_manage_surveys, scope=scope)
        webhooks = await _setup_for(db, [rule])
        problems, _ = await check(rule, can_grant_roles=can_grant_roles, webhooks=webhooks)
        problems += (await reference_problems(db, [rule]))[0]
        if problems:
            raise RuleInvalid(problems)
    saved = await repository.set_enabled(db, rule_id, enabled, user_id)
    if saved is None:
        raise RuleNotFound
    return saved


async def ensure_runnable(
    row: dict,
    *,
    can_grant_roles: bool,
    costs: CostAccess,
    can_manage_surveys: bool,
    scope: CardReadScope,
) -> dict:
    """``row`` itself when the stored rule may be run by the caller and has no problem; the scan
    reads it as it is. A test run passes ``can_grant_roles=True``: it writes nothing. ``costs``
    applies to every run, a test run included: its outcome is an oracle on a cost."""
    rule = as_rule(row)
    require_role_grant(rule, can_grant_roles=can_grant_roles)
    await require_cost_access(rule, costs)
    require_survey_access(rule, can_manage=can_manage_surveys, scope=scope)
    problems, _ = await check(rule, can_grant_roles=can_grant_roles)
    if problems:
        raise RuleInvalid(problems)
    return row


async def draft_for_scan(
    db: AsyncSession,
    payload: dict,
    *,
    scope: CardReadScope,
    costs: CostAccess,
    can_manage_surveys: bool,
    stored: dict | None = None,
) -> dict:
    """An unsaved rule as the engine reads a stored one, for a test run. A hidden-card token is
    turned back into a card only against ``stored``, the saved rule the draft edits; with none, it
    stands for nothing and is refused like any unknown token. A cost field needs ``costs``."""
    await require_cost_access(payload, costs)
    require_survey_access(payload, can_manage=can_manage_surveys, scope=scope)
    rule = await _restore(db, scope, payload, stored)
    webhooks = await _setup_for(db, [rule])
    problems, _ = await check(rule, can_grant_roles=True, webhooks=webhooks)
    if problems:
        raise RuleInvalid(problems)
    row_id = str(stored["id"]) if stored else str(uuid.uuid4())
    return {"id": row_id, **stored_form(rule, enabled=False)}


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


def _masked_url(url: object) -> str:
    host = webhook_url.host_of(url) if isinstance(url, str) else None
    return f"https://{host}/…" if host else ""


def _masked_urls(definition: dict) -> dict:
    """An address often holds a token: the host only. Every action with one, whatever its kind
    says, so a misspelt kind hides nothing."""
    actions = definition.get("actions")
    if not isinstance(actions, list):
        return definition
    return {
        **definition,
        "actions": [
            {**a, "url": _masked_url(a["url"])} if isinstance(a, dict) and "url" in a else a
            for a in actions
        ],
    }


async def present(
    db: AsyncSession, scope: CardReadScope, rows: list[dict], *, full_urls: bool
) -> list[dict]:
    """Rules as ``RuleOut`` data for the reader behind ``scope``: problems and warnings of the
    stored rule, the definition with every card the reader cannot read replaced by its token and,
    without ``full_urls``, every webhook address cut to its host."""
    named = (
        set().union(*(hidden_refs.card_ids(r["definition"] or {}) for r in rows)) if rows else set()
    )
    visible = await hidden_refs.visible_ids(db, scope, named)
    rules = [as_rule(r) for r in rows]
    webhooks = await _setup_for(db, rules)
    gone = (
        await reference_problems(db, rules)
        if scope.is_unrestricted(mode="module")
        else [[] for _ in rows]
    )
    out = []
    for row, rule, missing in zip(rows, rules, gone, strict=True):
        problems, warnings = await check(rule, can_grant_roles=True, webhooks=webhooks)
        problems += missing
        masked = hidden_refs.mask(row["definition"] or {}, str(row["id"]), visible)
        if not full_urls:
            masked = _masked_urls(masked)
        out.append(_rule_out(row, masked, problems, warnings))
    return out


# --- the words of the admin log --------------------------------------------------


async def definition_labels(db: AsyncSession, subject_type: str) -> dict[str, str]:
    """Path to label of what a condition on the subject type can name and an admin labelled (its
    fields, stakeholder roles and relation types), for the audit item builder. Nothing else: no
    card, person, tag or id reaches the log."""
    labels: dict[str, str] = {}
    sections = (
        await db.execute(select(CardType.fields_schema).where(CardType.key == subject_type))
    ).scalar_one_or_none()
    for section in sections or []:
        for field in section.get("fields") or []:
            if field.get("key") and field.get("label"):
                labels[f"attributes.{field['key']}"] = field["label"]
    roles = await db.execute(
        select(StakeholderRoleDefinition.key, StakeholderRoleDefinition.label).where(
            StakeholderRoleDefinition.card_type_key == subject_type
        )
    )
    labels.update({f"stakeholders.{key}": label for key, label in roles.all()})
    relations = await db.execute(
        select(RelationType.key, RelationType.label).where(
            or_(
                RelationType.source_type_key == subject_type,
                RelationType.target_type_key == subject_type,
            )
        )
    )
    labels.update({f"relations.{key}": label for key, label in relations.all()})
    return labels
