"""The rule model: what the editor saves and the engine runs.

Pure stdlib: no database, no framework. The editor builds this JSON from
dropdowns and the engine evaluates it; both read the vocabulary this module
returns (:func:`vocabulary`), so the plain-language summary the admin reads
describes the same object the engine runs.

A rule::

    {
      "name": "Unowned cost centre",
      "description": "...",
      "subject_type": "Application",
      "trigger": {"kind": "card.updated"},              # or "schedule" + "cron"
      "conditions": {"mode": "all", "members": [ROW | GROUP, ...]},
      "actions": [{"kind": "create_risk", ...}, ...],
      "options": {"once_per_subject": true, "reconcile": true}
    }

A ROW is ``{"field": "attributes.costTotalAnnual", "op": "gt", "value": 100000}``;
a GROUP nests one level: ``{"mode": "any", "members": [ROW, ...]}``. Negation
is an operator, never a flag. Two levels of grouping (a group inside the
root) is the cap.

The validator reports :class:`Problem` objects: a ``code`` the client turns
into a sentence in the reader's language, the ``path`` of the offending
field (``conditions.members[1].value``, ``actions[2].assignee``) and the
``params`` the sentence needs.

Field paths are dotted and typed by :func:`field_type`. Everything the
validator needs about the instance (card types, relation types, tag groups,
stakeholder roles) is handed in as a plain :class:`Metamodel` snapshot.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from typing import Any

from . import cron, templating, webhook_url

MAX_GROUP_DEPTH = 2
MAX_MEMBERS = 50
MAX_ACTIONS = 25
MAX_NAME_LENGTH = 200
MAX_TEMPLATE_LENGTH = 4000
#: A trigger is a kind, a cron and a relation type.
MAX_TRIGGER_KEYS = 5
#: A condition (field, op, value and a few more) and an action (the largest, a risk, has eight).
MAX_MEMBER_KEYS = 8
MAX_ACTION_KEYS = 12
#: How many levels a list or object inside a condition value or an action parameter may nest.
MAX_VALUE_DEPTH = 3
MAX_SURVEY_CARDS = 500
MAX_SURVEY_FIELDS = 20
#: A survey's texts go to everybody it asks: a count would be the whole survey's.
SURVEY_TEXT_PLACEHOLDERS = frozenset({"rule.name", "today"})
REMINDER_TEXT_PLACEHOLDERS = frozenset({"rule.name", "count", "surveys", "today"})
DEFAULT_AFTER_DAYS, MAX_AFTER_DAYS = 7, 365
DEFAULT_MAX_REMINDERS, MAX_REMINDERS_CAP = 3, 20

TRIGGER_KINDS = (
    "card.created",
    "card.updated",
    "card.archived",
    "card.restored",
    "relation.created",
    "relation.deleted",
    "todo.completed",
    "schedule",
    "maintain",
)

#: What this release offers; a kind outside these sets is refused with
#: ``not_available``.
RELEASED_TRIGGERS = frozenset(TRIGGER_KINDS) - {"maintain"}

#: Which trigger kinds expose ``change.*`` fields.
CHANGE_TRIGGERS = frozenset({"card.updated"})

LIFECYCLE_PHASES = ("plan", "phaseIn", "active", "phaseOut", "endOfLife")

#: Field types the condition builder understands. Each maps to the operators
#: the editor may offer (in the order the dropdown lists them).
OPERATORS: dict[str, tuple[str, ...]] = {
    "text": ("is", "is_not", "contains", "not_contains", "starts_with", "is_empty", "is_not_empty"),
    "number": ("eq", "ne", "gt", "gte", "lt", "lte", "between", "is_empty", "is_not_empty"),
    "boolean": ("is_true", "is_false", "is_empty"),
    "date": (
        "before",
        "after",
        "on",
        "within_next_days",
        "within_past_days",
        "more_than_days_ago",
        "more_than_days_ahead",
        "is_empty",
        "is_not_empty",
    ),
    "select": ("is", "is_not", "is_one_of", "is_not_one_of", "is_empty", "is_not_empty"),
    "multiselect": ("contains_any", "contains_all", "contains_none", "is_empty", "is_not_empty"),
    "phase": ("is", "is_not", "is_one_of", "is_not_one_of", "is_empty"),
    "card": ("is", "is_not", "is_one_of", "is_empty", "is_not_empty"),
    "tags": ("has_any", "has_all", "has_none", "is_empty", "is_not_empty"),
    "stakeholder_role": ("has_anyone", "has_nobody", "has_user", "not_has_user"),
    "relation": ("has_any", "has_none", "count_gte", "count_lte", "count_eq"),
    "change": (
        "changed",
        "changed_from",
        "changed_to",
        "increased_above",
        "decreased_below",
        "crossed_above",
        "crossed_below",
        "entered_phase",
        "left_phase",
    ),
}

#: Operators that take no value.
NO_VALUE_OPS = frozenset(
    {
        "is_empty",
        "is_not_empty",
        "is_true",
        "is_false",
        "has_anyone",
        "has_nobody",
        "has_any",
        "has_none",
        "changed",
    }
)
#: Operators whose value is a list.
LIST_VALUE_OPS = frozenset(
    {"is_one_of", "is_not_one_of", "contains_any", "contains_all", "contains_none", "has_all"}
)
#: Operators whose value is a number of related cards.
COUNT_VALUE_OPS = frozenset({"count_gte", "count_lte", "count_eq"})
#: Operators whose value is an integer: a number of days, or a count.
INT_VALUE_OPS = (
    frozenset(
        {"within_next_days", "within_past_days", "more_than_days_ago", "more_than_days_ahead"}
    )
    | COUNT_VALUE_OPS
)
#: Operators whose value is a range, a user, a lifecycle phase.
RANGE_VALUE_OPS = frozenset({"between"})
USER_VALUE_OPS = frozenset({"has_user", "not_has_user"})
PHASE_VALUE_OPS = frozenset({"entered_phase", "left_phase"})

#: Card-level fields that every subject type has, with their types.
CARD_FIELDS: dict[str, str] = {
    "name": "text",
    "description": "text",
    "alias": "text",
    "reference": "text",
    "subtype": "select",
    "parent_id": "card",
    "approval_status": "select",
    "data_quality": "number",
    "created_at": "date",
    "updated_at": "date",
    "lifecycle.phase": "phase",
    "tags": "tags",
}

_APPROVAL_STATUSES = ("DRAFT", "APPROVED", "BROKEN", "REJECTED")

#: Card types whose end of life is tracked (not a metamodel concept, so it
#: cannot be read off ``fields_schema``). The ``eol.*`` fields exist on
#: these types only.
EOL_TYPES = ("Application", "ITComponent")

#: The ``eol.*`` condition fields: the resolved end-of-life status, from the
#: product cycle when the card links a product and the manual End of Life
#: date otherwise. A card with neither has every field empty.
EOL_FIELDS: dict[str, str] = {
    "status": "select",
    "date": "date",
    "support_date": "date",
    "source": "select",
    "linked": "boolean",
}
EOL_STATUSES = ("eol", "approaching", "supported", "unknown")
EOL_SOURCES = ("api", "manual", "custom")

#: The subject key of a rule about surveys rather than cards. Conditions
#: read these flat fields on a survey subject.
SURVEY_SUBJECT = "__surveys__"
SURVEY_FIELDS: dict[str, str] = {
    "name": "text",
    "target_type": "select",
    "sent_days_ago": "number",
    "requests": "number",
    "answered": "number",
    "pending": "number",
    "completion": "number",
    "people": "number",
}
#: What a notification about one survey may name.
SURVEY_NOTIFY_PLACEHOLDERS = SURVEY_TEXT_PLACEHOLDERS | {
    f"survey.{key}" for key in SURVEY_FIELDS if key != "target_type"
}
SURVEY_SUMMARY_PLACEHOLDERS = frozenset({"rule.name", "count", "surveys"})

#: Metamodel field types -> condition field types.
ATTRIBUTE_TYPES: dict[str, str] = {
    "text": "text",
    "multiline_text": "text",
    "url": "text",
    "number": "number",
    "cost": "number",
    "boolean": "boolean",
    "date": "date",
    "single_select": "select",
    "multiple_select": "multiselect",
}

#: kind: required parameter names.
ACTION_KINDS: dict[str, tuple[str, ...]] = {
    "set_field": ("field", "value"),
    "clear_field": ("field",),
    "set_lifecycle_date": ("phase", "date"),
    "set_subtype": ("subtype",),
    "set_parent": ("target",),
    "set_name": ("template",),
    "set_description": ("template",),
    "set_tags": ("tag_ids", "mode"),
    "create_related_card": ("card_type", "name_template", "relation_type"),
    "link_relation": ("relation_type", "target"),
    "archive_card": ("confirm",),
    "assign_stakeholder": ("role", "assignee"),
    "remove_stakeholder": ("role", "assignee"),
    "create_todo": ("description_template", "assignee"),
    "notify": ("recipients", "title_template"),
    "create_risk": ("title_template", "category", "probability", "impact"),
    "update_risk": (),
    "create_decision": ("title_template",),
    "send_survey": ("name_template", "roles", "fields"),
    "remind_survey": ("title_template",),
    "webhook": ("url",),
    "stop": (),
}

#: Actions known to the model but not offered yet.
UNRELEASED_ACTIONS = ("inherit_lifecycle",)

#: All that a rule about surveys may do.
SURVEY_ACTIONS = ("remind_survey", "notify", "webhook", "stop")

RELEASED_ACTIONS = frozenset(ACTION_KINDS)

#: Parameters an action may carry beyond the required ones.
_OPTIONAL_PARAMS: dict[str, tuple[str, ...]] = {
    "set_name": ("mode",),
    "set_description": ("mode",),
    "create_related_card": ("subtype", "description_template"),
    "archive_card": ("cascade_children",),
    "create_todo": ("due",),
    "notify": ("message_template", "summary_title_template"),
    "create_risk": ("description_template", "owner", "target"),
    "update_risk": (
        "source_ref_template",
        "title_template",
        "description_template",
        "owner",
        "target",
    ),
    "create_decision": ("context_template",),
    "send_survey": ("message_template", "description_template"),
    "remind_survey": ("message_template", "after_days", "max_reminders"),
    "webhook": ("secret",),
}

_ACTION_CATEGORIES = {
    "assign_stakeholder": "people",
    "remove_stakeholder": "people",
    "create_todo": "people",
    "notify": "people",
    "send_survey": "people",
    "remind_survey": "people",
    "create_risk": "governance",
    "update_risk": "governance",
    "create_decision": "governance",
    "stop": "flow",
    "webhook": "integration",
}

MAX_RECIPIENTS = 20
#: What a summary title may name: it is about several cards.
SUMMARY_PLACEHOLDERS = frozenset({"rule.name", "count", "cards"})

#: Actions that hand a person a stakeholder role, which confers card
#: permissions: authoring one needs ``automations.grant_roles``.
ROLE_ACTIONS = frozenset({"assign_stakeholder", "remove_stakeholder"})

#: Actions that write the attribute named by their ``field``.
ATTRIBUTE_WRITE_ACTIONS = ("set_field", "clear_field")

#: Who an "assignee" / "owner" / "target" points at.
PERSON_REFS = ("user", "role_holder", "actor", "parent_role_holder")
CARD_REFS = ("card", "subject", "parent", "related", "trigger_card")

RISK_CATEGORIES = (
    "security",
    "compliance",
    "operational",
    "technology",
    "financial",
    "reputational",
    "strategic",
)
RISK_PROBABILITIES = ("very_high", "high", "medium", "low")
RISK_IMPACTS = ("critical", "high", "medium", "low")

_THRESHOLD_OPS = ("increased_above", "decreased_below", "crossed_above", "crossed_below")
_NUMBER_OPS = ("eq", "ne", "gt", "gte", "lt", "lte")

#: Every code a :class:`Problem` can carry; the client has one sentence per code.
PROBLEM_CODES = frozenset(
    {
        "fallback_user_invalid",
        "fallback_grant_required",
        "rule_not_object",
        "name_required",
        "name_too_long",
        "card_type_unknown",
        "trigger_invalid",
        "not_available",
        "role_permission_required",
        "read_scope_restricted",
        "cost_view_required",
        "cost_edit_required",
        "cron_required",
        "cron_invalid",
        "survey_schedule_too_often",
        "relation_not_reaching",
        "group_not_object",
        "group_mode_invalid",
        "group_members_not_list",
        "too_many_members",
        "group_too_deep",
        "condition_not_object",
        "condition_field_unknown",
        "change_needs_update_trigger",
        "condition_operator_invalid",
        "condition_value_required",
        "condition_value_not_list",
        "condition_value_not_count",
        "condition_value_not_number",
        "condition_tag_unknown",
        "condition_phase_invalid",
        "condition_subtype_unknown",
        "actions_required",
        "too_many_actions",
        "action_not_object",
        "action_unknown",
        "action_param_required",
        "template_too_long",
        "value_too_deep",
        "action_value_invalid",
        "action_field_unknown",
        "action_phase_invalid",
        "action_subtype_unknown",
        "tag_mode_invalid",
        "action_tag_unknown",
        "relation_card_type_mismatch",
        "archive_confirm_required",
        "role_unknown",
        "person_ref_invalid",
        "person_ref_user_required",
        "too_many_recipients",
        "placeholder_unknown",
        "card_ref_invalid",
        "card_ref_card_required",
        "card_ref_relation_required",
        "card_ref_unknown",
        "person_ref_unknown",
        "risk_category_invalid",
        "risk_probability_invalid",
        "risk_impact_invalid",
        "options_not_object",
        "option_not_boolean",
        "organization_needs_admin",
        "action_needs_schedule",
        "survey_action_repeated",
        "too_many_survey_fields",
        "survey_field_repeated",
        "survey_field_is_cost",
        "action_not_for_subject",
        "number_out_of_range",
        "survey_permission_required",
        "webhook_host_invalid",
        "webhook_too_many_hosts",
        "webhook_secret_invalid",
        "webhook_too_many_secrets",
        "webhook_url_invalid",
        "webhook_host_not_allowed",
        "webhook_secret_unknown",
    }
)

#: Setup problems that do not make a template unusable: the rule it makes is paused and the editor
#: lists what to fix.
TEMPLATE_SETUP_CODES = frozenset({"webhook_host_not_allowed"})


@dataclass(frozen=True)
class Problem:
    """One thing wrong with a rule (or worth a warning): ``code`` names the
    sentence, ``path`` locates the field, ``params`` fill the sentence."""

    code: str
    path: str
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "path": self.path, "params": dict(self.params)}


def _p(code: str, path: str, **params: Any) -> Problem:
    return Problem(code, path, params)


def unknown_card_ref(path: str) -> Problem:
    """A hidden-card token that stands for no card the saved rule names."""
    return _p("card_ref_unknown", path)


def unknown_person_ref(path: str) -> Problem:
    """A person named by their id who does not exist."""
    return _p("person_ref_unknown", path)


def unknown_text_slot(slot: str) -> Problem:
    """A text sent for a slot the template does not have."""
    return _p("action_value_invalid", f"texts.{slot}", field=slot)


def read_scope_restricted_problem() -> Problem:
    """The caller's read scope does not cover every card, so they may not save or enable a rule."""
    return _p("read_scope_restricted", "")


def survey_permission_problem(path: str) -> Problem:
    """A part of the rule that needs ``surveys.manage``."""
    return _p("survey_permission_required", path)


def fallback_user_problem() -> Problem:
    """The settings refuse a fallback person who is unknown or not active."""
    return _p("fallback_user_invalid", "fallback_user_id")


def fallback_grant_problem() -> Problem:
    """Naming or clearing the fallback person needs ``automations.grant_roles``."""
    return _p("fallback_grant_required", "fallback_user_id")


def webhook_host_problem(index: int) -> Problem:
    """An allowed host that is no plain host name."""
    return _p("webhook_host_invalid", f"webhook_allow_hosts[{index}]")


def webhook_too_many_hosts_problem(most: int) -> Problem:
    return _p("webhook_too_many_hosts", "webhook_allow_hosts", max=most)


def webhook_secret_problem(path: str, shortest: int, longest: int) -> Problem:
    """A signing secret whose ``name`` or ``value`` is refused; the limits are the value's."""
    return _p("webhook_secret_invalid", path, min=shortest, max=longest)


def webhook_too_many_secrets_problem(most: int) -> Problem:
    return _p("webhook_too_many_secrets", "name", max=most)


@dataclass(frozen=True)
class Metamodel:
    """The slice of the instance's metamodel the validator needs: plain data,
    built from the database by the gateway and by tests by hand."""

    #: card type key -> {"subtypes": [keys], "fields": {key: field_type},
    #: "has_hierarchy": bool}; an optional "options": {field key: [{"key"}]}
    #: feeds the editor's vocabulary, an optional "cost_fields": the keys that hold a cost
    #: (never written into a text, marked in the vocabulary).
    card_types: dict[str, dict[str, Any]]
    #: relation type key -> {"source": type key, "target": type key}
    relation_types: dict[str, dict[str, str]] = field(default_factory=dict)
    #: card type key -> [role keys]
    stakeholder_roles: dict[str, list[str]] = field(default_factory=dict)
    #: tag id -> tag group id
    tags: dict[str, str] = field(default_factory=dict)


def _known(value: Any, container: Any) -> bool:
    """``value`` is a string the container holds (a list from a client is never a key)."""
    return isinstance(value, str) and value in container


def _blank(value: Any) -> bool:
    return value is None or value == "" or value == []


#: Action parameters that hold a date spec (``set_field.value`` only when it is one).
_DATE_PARAMS = frozenset(
    {
        ("set_lifecycle_date", "date"),
        ("create_todo", "due"),
        ("create_risk", "target"),
        ("update_risk", "target"),
    }
)


def _fixed_date_without_a_day(kind: str, param: str, value: Any) -> bool:
    """A ``fixed`` date spec that names no day is a missing parameter, not a filled one."""
    if not isinstance(value, dict):
        return False
    spec_kind = value.get("kind", "fixed" if (kind, param) in _DATE_PARAMS else None)
    return spec_kind == "fixed" and _blank(value.get("date"))


# ---------------------------------------------------------------------------
# Field typing
# ---------------------------------------------------------------------------


def field_type(path: str, subject_type: str, mm: Metamodel) -> str | None:
    """The condition field type of a dotted path on ``subject_type``, or
    ``None`` when the path names nothing the type has."""
    if subject_type == SURVEY_SUBJECT:
        return SURVEY_FIELDS.get(path)
    if path in CARD_FIELDS:
        return CARD_FIELDS[path]
    head, _, rest = path.partition(".")
    if head == "attributes" and rest:
        fields = mm.card_types.get(subject_type, {}).get("fields", {})
        raw = fields.get(rest)
        return ATTRIBUTE_TYPES.get(raw) if raw else None
    if head == "lifecycle" and rest in LIFECYCLE_PHASES:
        return "date"
    if head == "eol" and rest in EOL_FIELDS and subject_type in EOL_TYPES:
        return EOL_FIELDS[rest]
    if head == "stakeholders" and rest:
        roles = mm.stakeholder_roles.get(subject_type, [])
        return "stakeholder_role" if rest in roles else None
    if head == "relations" and rest:
        rt = mm.relation_types.get(rest)
        if rt and subject_type in (rt.get("source"), rt.get("target")):
            return "relation"
        return None
    if head == "change" and rest:
        inner = field_type(rest, subject_type, mm)
        return "change" if inner is not None else None
    return None


def change_operators(inner_type: str) -> tuple[str, ...]:
    """The ``change.*`` operators that make sense for the wrapped field."""
    base = ("changed", "changed_from", "changed_to")
    if inner_type == "number":
        return base + _THRESHOLD_OPS
    if inner_type == "phase":
        return base + ("entered_phase", "left_phase")
    return base


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _value_shape(op: str, ftype: str, value: Any, vpath: str) -> list[Problem]:
    """The value's shape for the operator."""
    if op in LIST_VALUE_OPS and not isinstance(value, list):
        return [_p("condition_value_not_list", vpath)]
    if op in INT_VALUE_OPS and not (_is_number(value) and int(value) == value and value >= 0):
        return [_p("condition_value_not_count", vpath)]
    if op == "between":
        ok = isinstance(value, list) and len(value) == 2 and all(_is_number(v) for v in value)
        return [] if ok else [_p("condition_value_required", vpath)]
    numeric = (ftype == "number" and op in _NUMBER_OPS) or (
        ftype == "change" and op in _THRESHOLD_OPS
    )
    if numeric and not _is_number(value):
        return [_p("condition_value_not_number", vpath)]
    return []


def _value_meaning(
    path: str, op: str, ftype: str, value: Any, subject_type: str, mm: Metamodel, vpath: str
) -> list[Problem]:
    """The value names things that exist: tags, a phase, a subtype."""
    problems: list[Problem] = []
    if ftype == "tags" and isinstance(value, list):
        unknown = [t for t in value if not _known(t, mm.tags)]
        if unknown:
            problems.append(_p("condition_tag_unknown", vpath, tags=[str(t) for t in unknown]))
    if ftype == "phase" and op in ("is", "is_not") and value not in LIFECYCLE_PHASES:
        problems.append(_p("condition_phase_invalid", vpath, value=value))
    if path == "subtype" and op in ("is", "is_not"):
        subtypes = mm.card_types.get(subject_type, {}).get("subtypes", [])
        if subtypes and value not in subtypes:
            problems.append(
                _p("condition_subtype_unknown", vpath, value=value, subject_type=subject_type)
            )
    return problems


def _validate_row(
    row: dict, subject_type: str, mm: Metamodel, trigger_kind: str, where: str
) -> list[Problem]:
    path = row.get("field")
    op = row.get("op")
    ftype = field_type(path, subject_type, mm) if isinstance(path, str) and path else None
    if ftype is None:
        return [_p("condition_field_unknown", f"{where}.field")]
    if ftype == "change" and trigger_kind not in CHANGE_TRIGGERS:
        return [_p("change_needs_update_trigger", f"{where}.field", trigger=trigger_kind)]
    if ftype == "change":
        inner = field_type(str(path).partition(".")[2], subject_type, mm) or "text"
        allowed = change_operators(inner)
    else:
        allowed = OPERATORS[ftype]
    if op not in allowed:
        return [_p("condition_operator_invalid", f"{where}.op")]
    if op in NO_VALUE_OPS:
        return []
    value = row.get("value")
    vpath = f"{where}.value"
    if _blank(value):
        return [_p("condition_value_required", vpath)]
    return _value_shape(op, ftype, value, vpath) + _value_meaning(
        str(path), op, ftype, value, subject_type, mm, vpath
    )


def _validate_group(
    group: Any, subject_type: str, mm: Metamodel, trigger_kind: str, depth: int, where: str
) -> list[Problem]:
    if not isinstance(group, dict):
        return [_p("group_not_object", where)]
    problems: list[Problem] = []
    if group.get("mode", "all") not in ("all", "any"):
        problems.append(_p("group_mode_invalid", f"{where}.mode"))
    members = group.get("members", [])
    if not isinstance(members, list):
        return [*problems, _p("group_members_not_list", f"{where}.members")]
    if len(members) > MAX_MEMBERS:
        problems.append(_p("too_many_members", where, max=MAX_MEMBERS))
    for i, member in enumerate(members):
        here = f"{where}.members[{i}]"
        if isinstance(member, dict) and "members" in member:
            if depth >= MAX_GROUP_DEPTH:
                problems.append(_p("group_too_deep", here, max=MAX_GROUP_DEPTH))
                continue
            problems += _validate_group(member, subject_type, mm, trigger_kind, depth + 1, here)
        elif isinstance(member, dict):
            problems += _validate_row(member, subject_type, mm, trigger_kind, here)
        else:
            problems.append(_p("condition_not_object", here))
    return problems


def _role_unknown(role: Any, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    if _known(role, mm.stakeholder_roles.get(subject_type, [])):
        return []
    return [_p("role_unknown", where, role=role, subject_type=subject_type)]


def canonical_user_id(value: Any) -> str | None:
    """One spelling per user id, so one person is told once; ``None`` when it is no id."""
    if not isinstance(value, str):
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


def _validate_person_ref(ref: Any, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    if not isinstance(ref, dict) or ref.get("kind") not in PERSON_REFS:
        return [_p("person_ref_invalid", where, allowed=list(PERSON_REFS))]
    kind = ref["kind"]
    if kind == "user" and not canonical_user_id(ref.get("user_id")):
        return [_p("person_ref_user_required", f"{where}.user_id")]
    if kind in ("role_holder", "parent_role_holder"):
        return _role_unknown(ref.get("role"), subject_type, mm, f"{where}.role")
    return []


def _validate_card_ref(ref: Any, where: str) -> list[Problem]:
    if not isinstance(ref, dict) or ref.get("kind") not in CARD_REFS:
        return [_p("card_ref_invalid", where, allowed=list(CARD_REFS))]
    if ref["kind"] == "card" and not ref.get("card_id"):
        return [_p("card_ref_card_required", f"{where}.card_id")]
    if ref["kind"] == "related" and not ref.get("relation_type"):
        return [_p("card_ref_relation_required", f"{where}.relation_type")]
    return []


def _reaches(relation_type: Any, subject_type: str, mm: Metamodel) -> dict[str, str] | None:
    rt = mm.relation_types.get(relation_type) if isinstance(relation_type, str) else None
    return rt if rt and subject_type in (rt.get("source"), rt.get("target")) else None


#: Field types whose value is not a single scalar: a list of choices, a date spec.
_STRUCTURED_FIELD_TYPES = ("multiple_select", "date")


def _check_field(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    fields = mm.card_types.get(subject_type, {}).get("fields", {})
    if not _known(a["field"], fields):
        return [
            _p(
                "action_field_unknown",
                f"{where}.field",
                field=a["field"],
                subject_type=subject_type,
            )
        ]
    if (
        a["kind"] == "set_field"
        and isinstance(a.get("value"), (list, dict))
        and fields.get(a["field"]) not in _STRUCTURED_FIELD_TYPES
    ):
        return [_p("action_value_invalid", f"{where}.value", field=a["field"])]
    return []


def _check_phase(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    if a["phase"] in LIFECYCLE_PHASES:
        return []
    return [_p("action_phase_invalid", f"{where}.phase", value=a["phase"])]


def _check_subtype(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    if a["subtype"] in mm.card_types.get(subject_type, {}).get("subtypes", []):
        return []
    return [
        _p(
            "action_subtype_unknown",
            f"{where}.subtype",
            value=a["subtype"],
            subject_type=subject_type,
        )
    ]


def _check_tags(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    problems: list[Problem] = []
    if a["mode"] not in ("replace", "add", "remove"):
        problems.append(_p("tag_mode_invalid", f"{where}.mode"))
    tag_ids = a["tag_ids"] if isinstance(a["tag_ids"], list) else [a["tag_ids"]]
    unknown = [t for t in tag_ids if not _known(t, mm.tags)]
    if unknown:
        problems.append(
            _p("action_tag_unknown", f"{where}.tag_ids", tags=[str(t) for t in unknown])
        )
    return problems


def _check_relation(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    rt = _reaches(a["relation_type"], subject_type, mm)
    not_reaching = (
        []
        if rt
        else [
            _p(
                "relation_not_reaching",
                f"{where}.relation_type",
                relation_type=a["relation_type"],
                subject_type=subject_type,
            )
        ]
    )
    if a["kind"] == "link_relation":
        return not_reaching + _validate_card_ref(a["target"], f"{where}.target")
    if rt is None:
        return not_reaching
    other = rt["target"] if rt["source"] == subject_type else rt["source"]
    if a["card_type"] == other:
        return []
    return [
        _p(
            "relation_card_type_mismatch",
            f"{where}.card_type",
            relation_type=a["relation_type"],
            subject_type=subject_type,
            expected=other,
        )
    ]


def _check_parent(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    return _validate_card_ref(a["target"], f"{where}.target")


def _check_archive(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    return [] if a["confirm"] is True else [_p("archive_confirm_required", f"{where}.confirm")]


def _check_stakeholder(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    return _role_unknown(a["role"], subject_type, mm, f"{where}.role") + _validate_person_ref(
        a["assignee"], subject_type, mm, f"{where}.assignee"
    )


def _check_todo(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    return _validate_person_ref(a["assignee"], subject_type, mm, f"{where}.assignee")


def _unknown_placeholders(
    a: dict, params: tuple[str, ...], allowed: frozenset[str], where: str
) -> list[Problem]:
    """Each text parameter must be text and name only ``allowed`` paths."""
    problems: list[Problem] = []
    for param in params:
        text = a.get(param)
        if _not_text(text):
            problems.append(_p("action_value_invalid", f"{where}.{param}", field=param))
        else:
            problems += [
                _p("placeholder_unknown", f"{where}.{param}", placeholder=name)
                for name in templating.variables(text)
                if name not in allowed
            ]
    return problems


def _check_survey_notify(a: dict, where: str) -> list[Problem]:
    """A survey has no role holders: a recipient is a person."""
    recipients = a["recipients"]
    path = f"{where}.recipients"
    problems: list[Problem] = []
    if not isinstance(recipients, list):
        problems.append(_p("person_ref_invalid", path, allowed=["user"]))
    elif len(recipients) > MAX_RECIPIENTS:
        problems.append(_p("too_many_recipients", path, max=MAX_RECIPIENTS))
    else:
        for i, ref in enumerate(recipients):
            if not isinstance(ref, dict) or ref.get("kind") != "user":
                problems.append(_p("person_ref_invalid", f"{path}[{i}]", allowed=["user"]))
            elif not canonical_user_id(ref.get("user_id")):
                problems.append(_p("person_ref_user_required", f"{path}[{i}].user_id"))
    problems += _unknown_placeholders(
        a, ("title_template", "message_template"), SURVEY_NOTIFY_PLACEHOLDERS, where
    )
    return problems + _unknown_placeholders(
        a, ("summary_title_template",), SURVEY_SUMMARY_PLACEHOLDERS, where
    )


def _check_reminder(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    problems = _unknown_placeholders(
        a, ("title_template", "message_template"), REMINDER_TEXT_PLACEHOLDERS, where
    )
    for param, top in (("after_days", MAX_AFTER_DAYS), ("max_reminders", MAX_REMINDERS_CAP)):
        value = a.get(param)
        if value is not None and not (type(value) is int and 1 <= value <= top):
            problems.append(_p("number_out_of_range", f"{where}.{param}", min=1, max=top))
    return problems


def _check_notify(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    if subject_type == SURVEY_SUBJECT:
        return _check_survey_notify(a, where)
    recipients = a["recipients"]
    path = f"{where}.recipients"
    problems: list[Problem] = []
    if not isinstance(recipients, list):
        problems.append(_p("person_ref_invalid", path, allowed=list(PERSON_REFS)))
    elif len(recipients) > MAX_RECIPIENTS:
        problems.append(_p("too_many_recipients", path, max=MAX_RECIPIENTS))
    else:
        for i, ref in enumerate(recipients):
            problems += _validate_person_ref(ref, subject_type, mm, f"{path}[{i}]")
    summary = a.get("summary_title_template")
    if isinstance(summary, str):
        problems += [
            _p("placeholder_unknown", f"{where}.summary_title_template", placeholder=name)
            for name in templating.variables(summary)
            if name not in SUMMARY_PLACEHOLDERS
        ]
    return problems


def _check_risk(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    problems: list[Problem] = []
    if a["category"] not in RISK_CATEGORIES:
        problems.append(_p("risk_category_invalid", f"{where}.category", value=a["category"]))
    if a["probability"] not in RISK_PROBABILITIES:
        problems.append(
            _p("risk_probability_invalid", f"{where}.probability", value=a["probability"])
        )
    if a["impact"] not in RISK_IMPACTS:
        problems.append(_p("risk_impact_invalid", f"{where}.impact", value=a["impact"]))
    if a.get("owner") is not None:
        problems += _validate_person_ref(a["owner"], subject_type, mm, f"{where}.owner")
    return problems


def _check_survey_field(
    item: Any, seen: set[str], subject_type: str, mm: Metamodel, where: str
) -> list[Problem]:
    info = mm.card_types.get(subject_type, {})
    key = item.get("key") if isinstance(item, dict) else None
    if not isinstance(key, str) or not key or item.get("action") not in ("maintain", "confirm"):
        return [_p("action_value_invalid", where, field="fields")]
    if key in seen:
        return [_p("survey_field_repeated", where, field=key)]
    seen.add(key)
    if key in info.get("cost_fields", ()):
        return [_p("survey_field_is_cost", where, field=key)]
    if key not in info.get("fields", {}):
        return [_p("action_field_unknown", where, field=key, subject_type=subject_type)]
    return []


def _check_survey(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    problems: list[Problem] = []
    roles, rows = a["roles"], a["fields"]
    if not isinstance(roles, list):
        problems.append(_p("action_value_invalid", f"{where}.roles", field="roles"))
    else:
        for j, role in enumerate(roles):
            problems += _role_unknown(role, subject_type, mm, f"{where}.roles[{j}]")
    if not isinstance(rows, list):
        problems.append(_p("action_value_invalid", f"{where}.fields", field="fields"))
    elif len(rows) > MAX_SURVEY_FIELDS:
        problems.append(_p("too_many_survey_fields", f"{where}.fields", max=MAX_SURVEY_FIELDS))
    else:
        seen: set[str] = set()
        for j, item in enumerate(rows):
            problems += _check_survey_field(item, seen, subject_type, mm, f"{where}.fields[{j}]")
    texts = ("name_template", "message_template", "description_template")
    return problems + _unknown_placeholders(a, texts, SURVEY_TEXT_PLACEHOLDERS, where)


def _extra_webhook_keys(a: dict) -> bool:
    """Only ``url`` is masked for a reader, so any other key would be shown to them in full."""
    return a.get("kind") == "webhook" and not a.keys() <= {"kind", "url", "secret"}


def _check_webhook(a: dict, subject_type: str, mm: Metamodel, where: str) -> list[Problem]:
    problems: list[Problem] = []
    if _extra_webhook_keys(a):
        problems.append(_p("action_not_object", where))
    url = a["url"]
    if not isinstance(url, str) or webhook_url.host_of(url) is None:
        problems.append(_p("webhook_url_invalid", f"{where}.url"))
    if _not_text(a.get("secret")):
        problems.append(_p("action_value_invalid", f"{where}.secret", field="secret"))
    return problems


def webhook_actions(rule: dict) -> list[tuple[int, dict]]:
    """``(index, action)`` of each webhook action; the rule may be malformed."""
    actions = rule.get("actions")
    return [
        (i, a)
        for i, a in enumerate(actions if isinstance(actions, list) else [])
        if isinstance(a, dict) and a.get("kind") == "webhook"
    ]


def webhook_setup_problems(
    rule: dict, hosts: Collection[str], secret_names: Collection[str]
) -> list[Problem]:
    """What the instance lacks for the rule's webhooks: a listed host, a stored secret."""
    problems: list[Problem] = []
    for i, action in webhook_actions(rule):
        url, secret = action.get("url"), action.get("secret")
        host = webhook_url.host_of(url) if isinstance(url, str) else None
        if host is not None and host not in hosts:
            problems.append(_p("webhook_host_not_allowed", f"actions[{i}].url", host=host))
        if isinstance(secret, str) and secret not in secret_names:
            problems.append(_p("webhook_secret_unknown", f"actions[{i}].secret", name=secret))
    return problems


_ACTION_CHECKS = {
    "webhook": _check_webhook,
    "send_survey": _check_survey,
    "remind_survey": _check_reminder,
    "set_field": _check_field,
    "clear_field": _check_field,
    "set_lifecycle_date": _check_phase,
    "set_subtype": _check_subtype,
    "set_parent": _check_parent,
    "set_tags": _check_tags,
    "create_related_card": _check_relation,
    "link_relation": _check_relation,
    "archive_card": _check_archive,
    "assign_stakeholder": _check_stakeholder,
    "remove_stakeholder": _check_stakeholder,
    "create_todo": _check_todo,
    "notify": _check_notify,
    "create_risk": _check_risk,
}


def _fits_subject(kind: str, subject_type: str) -> bool:
    """A rule about surveys has its own few actions; only it reminds."""
    return kind in SURVEY_ACTIONS if subject_type == SURVEY_SUBJECT else kind != "remind_survey"


def _validate_action(
    action: Any,
    subject_type: str,
    mm: Metamodel,
    available_actions: frozenset[str],
    where: str,
) -> list[Problem]:
    if not isinstance(action, dict):
        return [_p("action_not_object", where)]
    kind = action.get("kind")
    kpath = f"{where}.kind"
    if not isinstance(kind, str) or (kind not in ACTION_KINDS and kind not in UNRELEASED_ACTIONS):
        return [_p("action_unknown", kpath, kind=kind)]
    if kind not in ACTION_KINDS:
        return [_p("not_available", kpath, kind=kind)]
    if not _fits_subject(kind, subject_type):
        return [_p("action_not_for_subject", kpath, kind=kind)]
    if kind not in available_actions:
        return [_p("role_permission_required", kpath, kind=kind)]
    missing = [
        _p("action_param_required", f"{where}.{param}", param=param)
        for param in (*ACTION_KINDS[kind], *_OPTIONAL_PARAMS.get(kind, ()))
        if (param in ACTION_KINDS[kind] and _blank(action.get(param)))
        or _fixed_date_without_a_day(kind, param, action.get(param))
    ]
    long_templates = [
        _p("template_too_long", f"{where}.{key}", max=MAX_TEMPLATE_LENGTH)
        for key, value in action.items()
        if key.endswith("template") and isinstance(value, str) and len(value) > MAX_TEMPLATE_LENGTH
    ]
    if missing:
        return missing + long_templates
    check = _ACTION_CHECKS.get(kind)
    return (check(action, subject_type, mm, where) if check else []) + long_templates


def _validate_trigger(
    trigger: Any, subject_type: str, mm: Metamodel, available_triggers: frozenset[str]
) -> list[Problem]:
    """Problems with the trigger; a non-empty result means the rest cannot be judged."""
    kind = trigger.get("kind") if isinstance(trigger, dict) else None
    if subject_type == SURVEY_SUBJECT and kind != "schedule":
        return [_p("trigger_invalid", "trigger.kind", allowed=["schedule"])]
    if not isinstance(kind, str) or kind not in TRIGGER_KINDS:
        allowed = [k for k in TRIGGER_KINDS if k in RELEASED_TRIGGERS and k in available_triggers]
        return [_p("trigger_invalid", "trigger.kind", allowed=allowed)]
    if kind not in RELEASED_TRIGGERS or kind not in available_triggers:
        return [_p("not_available", "trigger.kind", kind=kind)]
    problems: list[Problem] = []
    if kind == "schedule":
        cron_expr = trigger.get("cron")
        if not isinstance(cron_expr, str) or not cron_expr.strip():
            problems.append(_p("cron_required", "trigger.cron"))
        elif cron.validate(cron_expr) is not None:
            problems.append(_p("cron_invalid", "trigger.cron"))
    relation_type = trigger.get("relation_type")
    if (
        kind.startswith("relation.")
        and relation_type
        and _reaches(relation_type, subject_type, mm) is None
    ):
        problems.append(
            _p(
                "relation_not_reaching",
                "trigger.relation_type",
                relation_type=relation_type,
                subject_type=subject_type,
            )
        )
    return problems


def _validate_name(name: Any) -> list[Problem]:
    if not isinstance(name, str) or not name.strip():
        return [_p("name_required", "name")]
    if len(name) > MAX_NAME_LENGTH:
        return [_p("name_too_long", "name", max=MAX_NAME_LENGTH)]
    return []


def _validate_options(options: Any) -> list[Problem]:
    """``chained`` was dropped: a stored key is ignored, not judged."""
    if not isinstance(options, dict):
        return [_p("options_not_object", "options")]
    return [
        _p("option_not_boolean", f"options.{key}", option=key)
        for key in ("once_per_subject", "reconcile")
        if key in options and not isinstance(options[key], bool)
    ]


def _survey_placement(actions: list, trigger_kind: str) -> list[Problem]:
    """A survey and its reminders are a scan's, and a scan sends each once."""
    problems: list[Problem] = []
    found: set[str] = set()
    for i, action in enumerate(actions):
        kind = action.get("kind") if isinstance(action, dict) else None
        if kind not in ("send_survey", "remind_survey"):
            continue
        if kind == "send_survey" and trigger_kind != "schedule":
            problems.append(_p("action_needs_schedule", f"actions[{i}].kind"))
        if kind in found:
            problems.append(_p("survey_action_repeated", f"actions[{i}].kind"))
        found.add(kind)
    return problems


def _survey_frequency(actions: list, trigger: dict, found: list[Problem]) -> list[Problem]:
    """A survey writes to people: its schedule fires at most once a day."""
    if (
        trigger["kind"] != "schedule"
        or any(p.path == "trigger.cron" for p in found)
        or not any(isinstance(a, dict) and a.get("kind") == "send_survey" for a in actions)
        or cron.at_most_daily(trigger["cron"])
    ):
        return []
    return [_p("survey_schedule_too_often", "trigger.cron")]


def validate_rule(
    rule: Any,
    mm: Metamodel,
    *,
    available_actions: frozenset[str],
    available_triggers: frozenset[str],
) -> list[Problem]:
    """Every problem with ``rule`` against ``mm``, in editor order. An empty
    list means the rule can run. A trigger or action kind outside the
    available sets is refused with ``not_available``."""
    if not isinstance(rule, dict):
        return [_p("rule_not_object", "")]
    problems = _validate_name(rule.get("name"))
    subject_type = rule.get("subject_type")
    if not isinstance(subject_type, str) or (
        subject_type not in mm.card_types and subject_type != SURVEY_SUBJECT
    ):
        return [*problems, _p("card_type_unknown", "subject_type", subject_type=subject_type)]
    trigger = rule.get("trigger")
    problems += _validate_trigger(trigger, subject_type, mm, available_triggers)
    if any(p.path == "trigger.kind" for p in problems):
        return problems
    conditions = rule.get("conditions") or {"mode": "all", "members": []}
    problems += _validate_group(
        conditions, subject_type, mm, rule["trigger"]["kind"], 1, "conditions"
    )
    actions = rule.get("actions")
    if not isinstance(actions, list) or not actions:
        problems.append(_p("actions_required", "actions"))
    else:
        if len(actions) > MAX_ACTIONS:
            problems.append(_p("too_many_actions", "actions", max=MAX_ACTIONS))
        for i, action in enumerate(actions):
            problems += _validate_action(
                action, subject_type, mm, available_actions, f"actions[{i}]"
            )
        problems += _survey_placement(actions, rule["trigger"]["kind"])
        problems += _survey_frequency(actions, rule["trigger"], problems)
    return problems + _validate_options(rule.get("options") or {})


def rule_warnings(rule: Any, mm: Metamodel) -> list[Problem]:
    """Non-blocking warnings, as :class:`Problem` objects."""
    if isinstance(rule, dict) and rule.get("subject_type") == "Organization":
        return [_p("organization_needs_admin", "subject_type")]
    return []


# ---------------------------------------------------------------------------
# Defaults and what the actions need
# ---------------------------------------------------------------------------


def normalise_rule(rule: dict) -> dict:
    """Fill defaults so the engine never branches on a missing key. Only the
    two current options are kept: a stored ``chained`` is dropped."""
    out = dict(rule)
    out["name"] = str(out.get("name", "")).strip()
    out["description"] = str(out.get("description") or "")
    out["conditions"] = _normalise_group(out.get("conditions") or {"mode": "all", "members": []})
    out.setdefault("actions", [])
    options = {"once_per_subject": True, "reconcile": True}
    stored = out.get("options")
    if isinstance(stored, dict):
        options.update({k: stored[k] for k in options if k in stored})
    if out.get("subject_type") == SURVEY_SUBJECT:
        options = dict.fromkeys(options, False)  # a survey is never held nor caught up
    out["options"] = options
    out["enabled"] = bool(out.get("enabled", False))
    return out


def _normalise_group(group: dict) -> dict:
    """A group with its members copied; what is not a group or a row is left as it came, for the
    validator to report."""
    raw = group.get("members", []) or []
    if not isinstance(raw, list):
        return {"mode": group.get("mode", "all"), "members": raw}
    members: list[Any] = []
    for member in raw:
        if not isinstance(member, dict):
            members.append(member)
        elif "members" in member:
            members.append(_normalise_group(member))
        else:
            members.append(dict(member))
    return {"mode": group.get("mode", "all"), "members": members}


def _too_deep(value: Any) -> bool:
    """Is a list or object nested more than ``MAX_VALUE_DEPTH`` levels deep? Walks with a stack and
    stops at the limit, so no input can exhaust the interpreter's recursion limit."""
    stack = [(value, 0)]
    while stack:
        node, level = stack.pop()
        if isinstance(node, dict):
            children: Any = node.values()
        elif isinstance(node, list):
            children = node
        else:
            continue
        if level >= MAX_VALUE_DEPTH:
            return True
        stack.extend((child, level + 1) for child in children)
    return False


def _deep_problems(container: Any, where: str) -> list[Problem]:
    """A ``value_too_deep`` for each entry of an object (or the value itself) nested too deep."""
    entries = (
        [(f"{where}.{key}", item) for key, item in container.items()]
        if isinstance(container, dict)
        else [(where, container)]
    )
    return [
        _p("value_too_deep", path, max=MAX_VALUE_DEPTH) for path, item in entries if _too_deep(item)
    ]


def _long_text(where: str) -> list[Problem]:
    return [_p("template_too_long", where, max=MAX_TEMPLATE_LENGTH)]


def _size_problems(value: Any, where: str) -> list[Problem]:
    """A text over the template cap, a list over the member cap, or a long text in a list."""
    if isinstance(value, str):
        return _long_text(where) if len(value) > MAX_TEMPLATE_LENGTH else []
    if not isinstance(value, list):
        return []
    if len(value) > MAX_MEMBERS:
        return [_p("too_many_members", where, max=MAX_MEMBERS)]
    return [
        p
        for i, item in enumerate(value)
        if isinstance(item, str) and len(item) > MAX_TEMPLATE_LENGTH
        for p in _long_text(f"{where}[{i}]")
    ]


def _not_text(value: Any) -> bool:
    return value is not None and not isinstance(value, str)


def _too_many_keys(entry: dict, limit: int) -> bool:
    return len(entry) > limit or any(len(str(k)) > MAX_NAME_LENGTH for k in entry)


def _group_shape(group: dict, depth: int, where: str) -> list[Problem]:
    """The shape and size problems of a group; it never looks below the deepest allowed level."""
    members = group.get("members", [])
    if not isinstance(members, list):
        return [_p("group_members_not_list", f"{where}.members")]
    problems: list[Problem] = []
    if _not_text(group.get("mode")):
        problems.append(_p("group_mode_invalid", f"{where}.mode"))
    if len(members) > MAX_MEMBERS:
        problems.append(_p("too_many_members", where, max=MAX_MEMBERS))
    for i, member in enumerate(members):
        here = f"{where}.members[{i}]"
        if not isinstance(member, dict):
            problems.append(_p("condition_not_object", here))
        elif "members" in member:
            if depth >= MAX_GROUP_DEPTH:
                problems.append(_p("group_too_deep", here, max=MAX_GROUP_DEPTH))
            else:
                problems += _group_shape(member, depth + 1, here)
        else:
            if _not_text(member.get("field")):
                problems.append(_p("condition_field_unknown", f"{here}.field"))
            if _not_text(member.get("op")):
                problems.append(_p("condition_operator_invalid", f"{here}.op"))
            if _too_many_keys(member, MAX_MEMBER_KEYS):
                problems.append(_p("condition_not_object", here))
                continue
            for key, value in member.items():
                problems += _deep_problems(value, f"{here}.{key}")
                problems += _size_problems(value, f"{here}.{key}")
    return problems


def _trigger_shape(trigger: Any) -> list[Problem]:
    problems = _deep_problems(trigger, "trigger")
    if isinstance(trigger, dict):
        if _too_many_keys(trigger, MAX_TRIGGER_KEYS):
            problems.append(_p("trigger_invalid", "trigger"))
        for key, value in trigger.items():
            problems += _size_problems(value, f"trigger.{key}")
        if _not_text(trigger.get("kind")):
            problems.append(_p("trigger_invalid", "trigger.kind"))
        if _not_text(trigger.get("cron")):
            problems.append(_p("cron_required", "trigger.cron"))
    return problems


def _not_finite(value: Any) -> bool:
    """Is there a NaN or an infinity anywhere inside? PostgreSQL JSONB stores neither."""
    pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, float) and not math.isfinite(node):
            return True
        if isinstance(node, dict):
            pending += node.values()
        elif isinstance(node, list):
            pending += node
    return False


def _action_shape(i: int, action: dict) -> list[Problem]:
    problems = _deep_problems(action, f"actions[{i}]")
    if (
        _too_many_keys(action, MAX_ACTION_KEYS)
        or _extra_webhook_keys(action)
        or _not_finite(action)
    ):
        problems.append(_p("action_not_object", f"actions[{i}]"))
    if _not_text(action.get("kind")):
        problems.append(_p("action_unknown", f"actions[{i}].kind"))
    for key, value in action.items():
        problems += _size_problems(value, f"actions[{i}].{key}")
    return problems


def structure_problems(rule: Any) -> list[Problem]:
    """The problems of shape and size that make a definition unsafe to store or to walk (a member
    that is no object, a group that is too deep, too many actions, an over-long template, a value
    nested too deep, a code that is no text, a number that is not finite, an unknown key on a
    webhook). They need no metamodel, and a rule is refused for
    them whether it is on or off."""
    if not isinstance(rule, dict):
        return []
    problems = _trigger_shape(rule.get("trigger"))
    problems += _deep_problems(rule.get("options"), "options")
    for part, code in (
        ("trigger", "trigger_invalid"),
        ("conditions", "condition_not_object"),
        ("options", "options_not_object"),
    ):
        if _not_finite(rule.get(part)):
            problems.append(_p(code, part))
    if isinstance(rule.get("conditions"), dict):
        problems += _group_shape(rule["conditions"], 1, "conditions")
    actions = rule.get("actions")
    if isinstance(actions, list):
        if len(actions) > MAX_ACTIONS:
            problems.append(_p("too_many_actions", "actions", max=MAX_ACTIONS))
        for i, action in enumerate(actions):
            if isinstance(action, dict):
                problems += _action_shape(i, action)
    return problems


def identity_problems(rule: Any) -> list[Problem]:
    """A missing or over-long name, or no card type at all: a rule with these is never stored,
    on or off (an unknown but named card type is stored paused, for a type deleted later)."""
    if not isinstance(rule, dict):
        return []
    problems = _validate_name(rule.get("name"))
    if rule.get("subject_type") == "":
        problems.append(_p("card_type_unknown", "subject_type", subject_type=""))
    return problems


def _condition_users(group: Any, where: str) -> list[tuple[str, str]]:
    members = group.get("members") if isinstance(group, dict) else None
    found: list[tuple[Any, str]] = []
    for i, member in enumerate(members if isinstance(members, list) else []):
        here = f"{where}.members[{i}]"
        if not isinstance(member, dict):
            continue
        if "members" in member:
            found += _condition_users(member, here)
            continue
        op, value = member.get("op"), member.get("value")
        if not isinstance(op, str) or op not in USER_VALUE_OPS:
            continue
        if isinstance(value, list):
            found += [(v, f"{here}.value[{j}]") for j, v in enumerate(value)]
        else:
            found.append((value, f"{here}.value"))
    return [(v, path) for v, path in found if isinstance(v, str) and v]


def user_refs(rule: dict) -> list[tuple[str, str]]:
    """``(user id, path)`` of every person the rule names by id: condition values, then actions."""
    found = _condition_users(rule.get("conditions"), "conditions")
    actions = rule.get("actions")
    for i, action in enumerate(actions if isinstance(actions, list) else []):
        if not isinstance(action, dict):
            continue
        for key, value in action.items():
            here = f"actions[{i}].{key}"
            refs = (
                [(ref, f"{here}[{j}]") for j, ref in enumerate(value)]
                if isinstance(value, list)
                else [(value, here)]
            )
            found += [
                (ref["user_id"], path)
                for ref, path in refs
                if isinstance(ref, dict)
                and ref.get("kind") == "user"
                and isinstance(ref.get("user_id"), str)
                and ref["user_id"]
            ]
    return found


def role_permission_problems(rule: Any) -> list[Problem]:
    """One ``role_permission_required`` for each action that hands out a stakeholder role."""
    actions = rule.get("actions") if isinstance(rule, dict) else None
    return [
        _p("role_permission_required", f"actions[{i}].kind", kind=action["kind"])
        for i, action in enumerate(actions if isinstance(actions, list) else [])
        if isinstance(action, dict)
        and isinstance(action.get("kind"), str)
        and action["kind"] in ROLE_ACTIONS
    ]


def _cost_condition_paths(
    group: Any, cost_keys: frozenset[str], depth: int, where: str
) -> list[str]:
    """Paths of the condition rows that name a cost field (``attributes.<key>`` or its
    ``change.`` form), nested groups included, no deeper than a valid rule goes."""
    members = group.get("members") if isinstance(group, dict) else None
    found: list[str] = []
    for i, member in enumerate(members if isinstance(members, list) else []):
        here = f"{where}.members[{i}]"
        if not isinstance(member, dict):
            continue
        if "members" in member:
            if depth < MAX_GROUP_DEPTH:
                found += _cost_condition_paths(member, cost_keys, depth + 1, here)
            continue
        path = member.get("field")
        while isinstance(path, str) and path.startswith("change."):
            path = path.removeprefix("change.")
        if (
            isinstance(path, str)
            and path.startswith("attributes.")
            and path.removeprefix("attributes.") in cost_keys
        ):
            found.append(here)
    return found


def cost_use_problems(
    rule: Any, cost_keys: Iterable[str], *, can_view: bool, can_edit: bool
) -> list[Problem]:
    """What a caller lacks to use the cost fields of a rule: ``cost_view_required`` at each
    condition member that reads one and each action that writes one, and ``cost_edit_required``
    at each action that writes one when the caller cannot edit costs. A test run's matched / would
    outcome and a written value are an oracle on a cost, so reading one is gated like writing it."""
    keys = frozenset(cost_keys)
    if not isinstance(rule, dict) or not keys or (can_view and can_edit):
        return []
    problems: list[Problem] = []
    if not can_view:
        problems += [
            _p("cost_view_required", path)
            for path in _cost_condition_paths(rule.get("conditions"), keys, 1, "conditions")
        ]
    actions = rule.get("actions")
    for i, action in enumerate(actions if isinstance(actions, list) else []):
        if not (
            isinstance(action, dict)
            and action.get("kind") in ATTRIBUTE_WRITE_ACTIONS
            and isinstance(action.get("field"), str)
            and action["field"] in keys
        ):
            continue
        if not can_view:
            problems.append(_p("cost_view_required", f"actions[{i}]"))
        if not can_edit:
            problems.append(_p("cost_edit_required", f"actions[{i}]"))
    return problems


def action_kinds_available(*, can_grant_roles: bool) -> list[str]:
    """The actions the editor may offer: the released ones, minus the
    stakeholder actions for a caller without ``automations.grant_roles``."""
    return [k for k in ACTION_KINDS if can_grant_roles or k not in ROLE_ACTIONS]


# ---------------------------------------------------------------------------
# The editor's vocabulary
# ---------------------------------------------------------------------------


def _field(
    path: str, ftype: str, group: str, source: str, key: str | None = None, options: Any = None
) -> dict[str, Any]:
    """A field entry of identifiers only: the client finds the label from ``source`` and ``key``."""
    entry: dict[str, Any] = {"path": path, "type": ftype, "group": group, "source": source}
    if key is not None:
        entry["key"] = key
    if options:
        entry["options"] = [{"key": k} for k in options]
    return entry


def _card_fields(subject_type: str, mm: Metamodel) -> list[dict[str, Any]]:
    subtypes = mm.card_types.get(subject_type, {}).get("subtypes") or []
    options = {"subtype": subtypes, "approval_status": _APPROVAL_STATUSES}
    out = [
        _field(
            p,
            t,
            "lifecycle" if p.startswith("lifecycle") else "card",
            "tag" if p == "tags" else "builtin",
            options=options.get(p),
        )
        for p, t in CARD_FIELDS.items()
    ]
    out += [_field(f"lifecycle.{ph}", "date", "lifecycle", "builtin") for ph in LIFECYCLE_PHASES]
    return out


def _attribute_fields(subject_type: str, mm: Metamodel) -> list[dict[str, Any]]:
    info = mm.card_types.get(subject_type, {})
    options = info.get("options", {})
    cost_keys = info.get("cost_fields", ())
    out = []
    for key in info.get("fields", {}):
        ftype = field_type(f"attributes.{key}", subject_type, mm)
        if ftype is not None:
            choices = [o["key"] for o in options.get(key, [])]
            entry = _field(f"attributes.{key}", ftype, "attributes", "attribute", key, choices)
            if key in cost_keys:
                entry["cost"] = True
            out.append(entry)
    return out


def _eol_fields(subject_type: str) -> list[dict[str, Any]]:
    if subject_type not in EOL_TYPES:
        return []
    choices = {"status": EOL_STATUSES, "source": EOL_SOURCES}
    return [
        _field(f"eol.{k}", t, "eol", "eol", options=choices.get(k)) for k, t in EOL_FIELDS.items()
    ]


def _link_fields(subject_type: str, mm: Metamodel) -> list[dict[str, Any]]:
    out = [
        _field(f"stakeholders.{role}", "stakeholder_role", "stakeholders", "stakeholder", role)
        for role in mm.stakeholder_roles.get(subject_type, [])
    ]
    out += [
        _field(f"relations.{key}", "relation", "relations", "relation", key)
        for key, rt in mm.relation_types.items()
        if subject_type in (rt.get("source"), rt.get("target"))
    ]
    return out


def audit_codes() -> frozenset[str]:
    """Every code the system itself names, whatever the subject type: released trigger kinds,
    action kinds and the built-in condition paths. The admin log passes on these and no other
    text."""
    return frozenset(
        {
            *RELEASED_TRIGGERS,
            *ACTION_KINDS,
            *CARD_FIELDS,
            *SURVEY_FIELDS,
            *(f"lifecycle.{ph}" for ph in LIFECYCLE_PHASES),
            *(f"eol.{k}" for k in EOL_FIELDS),
        }
    )


def vocabulary(mm: Metamodel, subject_type: str, *, can_grant_roles: bool) -> dict[str, Any]:
    """Everything the editor offers for rules on ``subject_type``: the one
    source of the trigger, field, operator and action tables."""
    surveys = subject_type == SURVEY_SUBJECT
    if surveys:
        triggers = ["schedule"]
        fields = [
            _field(k, t, "survey", "survey", k, list(mm.card_types) if k == "target_type" else None)
            for k, t in SURVEY_FIELDS.items()
        ]
    else:
        triggers = [k for k in TRIGGER_KINDS if k in RELEASED_TRIGGERS]
        fields = (
            _card_fields(subject_type, mm)
            + _attribute_fields(subject_type, mm)
            + _eol_fields(subject_type)
            + _link_fields(subject_type, mm)
        )
    return {
        "triggers": triggers,
        "fields": fields,
        "operators": {t: list(ops) for t, ops in OPERATORS.items() if t != "change"},
        "change_operators": {t: list(change_operators(t)) for t in OPERATORS if t != "change"},
        "no_value_ops": sorted(NO_VALUE_OPS),
        "list_value_ops": sorted(LIST_VALUE_OPS),
        "int_value_ops": sorted(INT_VALUE_OPS),
        "count_value_ops": sorted(COUNT_VALUE_OPS),
        "range_value_ops": sorted(RANGE_VALUE_OPS),
        "user_value_ops": sorted(USER_VALUE_OPS),
        "phase_value_ops": sorted(PHASE_VALUE_OPS),
        "actions": [
            {
                "kind": kind,
                "category": _ACTION_CATEGORIES.get(kind, "cards"),
                "params": [*ACTION_KINDS[kind], *_OPTIONAL_PARAMS.get(kind, ())],
                "required": list(ACTION_KINDS[kind]),
            }
            for kind in action_kinds_available(can_grant_roles=can_grant_roles)
            if _fits_subject(kind, subject_type)
        ],
        "person_refs": ["user"] if surveys else list(PERSON_REFS),
        "card_refs": [] if surveys else list(CARD_REFS),
        "risk": {
            "categories": list(RISK_CATEGORIES),
            "probabilities": list(RISK_PROBABILITIES),
            "impacts": list(RISK_IMPACTS),
        },
        "limits": {
            "max_depth": MAX_GROUP_DEPTH,
            "max_members": MAX_MEMBERS,
            "max_actions": MAX_ACTIONS,
            "name_length": MAX_NAME_LENGTH,
            "template_length": MAX_TEMPLATE_LENGTH,
        },
    }
