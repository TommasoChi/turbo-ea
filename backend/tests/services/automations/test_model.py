"""Rule model: field typing, operator tables, validation (coded problems), defaults."""

from __future__ import annotations

import inspect
import re
from collections import UserString

import pytest

from app.services.automations import model

MM = model.Metamodel(
    card_types={
        "Application": {
            "subtypes": ["businessApplication", "microservice"],
            "fields": {
                "costTotalAnnual": "cost",
                "hostingType": "single_select",
                "regions": "multiple_select",
                "goLive": "date",
                "isCritical": "boolean",
                "notes": "multiline_text",
            },
            "options": {"hostingType": [{"key": "cloud"}]},
            "cost_fields": ["costTotalAnnual"],
            "has_hierarchy": True,
        },
        "BusinessCapability": {"subtypes": [], "fields": {}, "has_hierarchy": True},
    },
    relation_types={
        "relAppToCapability": {"source": "Application", "target": "BusinessCapability"},
        "relOrgToApp": {"source": "Organization", "target": "Application"},
    },
    stakeholder_roles={"Application": ["owner", "architect"]},
    tags={"t-finance": "g-domains", "t-gold": "g-tier"},
)

AV = {
    "available_actions": model.RELEASED_ACTIONS,
    "available_triggers": model.RELEASED_TRIGGERS,
}


def check(rule_: object, meta: model.Metamodel = MM, **kw: object) -> list[tuple[str, str]]:
    problems = model.validate_rule(rule_, meta, **{**AV, **kw})  # type: ignore[arg-type]
    return [(p.code, p.path) for p in problems]


def rule(**overrides):
    base = {
        "name": "Unowned cost centre",
        "subject_type": "Application",
        "trigger": {"kind": "card.updated"},
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "attributes.costTotalAnnual", "op": "gt", "value": 100000},
                {"field": "stakeholders.owner", "op": "has_nobody"},
            ],
        },
        "actions": [
            {
                "kind": "create_risk",
                "title_template": "{{card.name}} has no owner",
                "category": "financial",
                "probability": "high",
                "impact": "high",
                "owner": {"kind": "role_holder", "role": "architect"},
            }
        ],
    }
    base.update(overrides)
    return base


def one_row(row):
    return check(rule(conditions={"mode": "all", "members": [row]}))


def one_action(action, **kw):
    return check(rule(actions=[action]), **kw)


class TestFieldType:
    def test_card_fields_and_attributes(self):
        assert model.field_type("name", "Application", MM) == "text"
        assert model.field_type("lifecycle.phase", "Application", MM) == "phase"
        assert model.field_type("lifecycle.endOfLife", "Application", MM) == "date"
        assert model.field_type("attributes.costTotalAnnual", "Application", MM) == "number"
        assert model.field_type("attributes.hostingType", "Application", MM) == "select"
        assert model.field_type("attributes.regions", "Application", MM) == "multiselect"
        assert model.field_type("attributes.isCritical", "Application", MM) == "boolean"
        assert model.field_type("attributes.notes", "Application", MM) == "text"
        assert model.field_type("attributes.nope", "Application", MM) is None
        assert model.field_type("tags", "Application", MM) == "tags"

    def test_relations_roles_and_changes(self):
        assert model.field_type("relations.relAppToCapability", "Application", MM) == "relation"
        assert model.field_type("relations.relOrgToApp", "Application", MM) == "relation"
        assert model.field_type("relations.relOrgToApp", "BusinessCapability", MM) is None
        assert model.field_type("stakeholders.owner", "Application", MM) == "stakeholder_role"
        assert model.field_type("stakeholders.ceo", "Application", MM) is None
        assert model.field_type("change.attributes.costTotalAnnual", "Application", MM) == "change"
        assert model.field_type("change.attributes.nope", "Application", MM) is None
        assert model.field_type("lifecycle.bogus", "Application", MM) is None

    def test_change_operators_depend_on_the_inner_type(self):
        assert "crossed_above" in model.change_operators("number")
        assert "crossed_above" not in model.change_operators("text")
        assert "entered_phase" in model.change_operators("phase")

    def test_every_operator_is_classified(self):
        every = {op for ops in model.OPERATORS.values() for op in ops}
        assert model.NO_VALUE_OPS <= every
        assert model.LIST_VALUE_OPS <= every
        assert model.INT_VALUE_OPS <= every


class TestValidate:
    def test_valid_rule_has_no_problems(self):
        assert check(rule()) == []

    def test_reports_every_problem_at_once(self):
        bad = rule(
            name="",
            conditions={
                "mode": "all",
                "members": [
                    {"field": "attributes.nope", "op": "is", "value": "x"},
                    {"field": "attributes.costTotalAnnual", "op": "contains", "value": "x"},
                    {"field": "attributes.costTotalAnnual", "op": "gt"},
                ],
            },
            actions=[{"kind": "fly"}],
        )
        assert check(bad) == [
            ("name_required", "name"),
            ("condition_field_unknown", "conditions.members[0].field"),
            ("condition_operator_invalid", "conditions.members[1].op"),
            ("condition_value_required", "conditions.members[2].value"),
            ("action_unknown", "actions[0].kind"),
        ]

    def test_a_rule_must_be_an_object(self):
        assert check("nope") == [("rule_not_object", "")]

    def test_name_limit(self):
        assert check(rule(name="x" * 200)) == []
        (problem,) = model.validate_rule(rule(name="x" * 201), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "name_too_long",
            "name",
            {"max": 200},
        )

    def test_unknown_type_and_trigger_short_circuit(self):
        assert check(rule(subject_type="Nope")) == [("card_type_unknown", "subject_type")]
        assert check(rule(trigger={"kind": "sunrise"})) == [("trigger_invalid", "trigger.kind")]

    @pytest.mark.parametrize(
        "trigger",
        [
            None,
            {},
            {"kind": None},
            {"kind": ["card.updated"]},
            {"kind": UserString("card.updated")},
        ],
    )
    def test_missing_or_non_string_trigger_kind_is_invalid(self, trigger):
        assert check(rule(trigger=trigger)) == [("trigger_invalid", "trigger.kind")]

    def test_schedule_needs_a_valid_cron(self):
        assert check(rule(trigger={"kind": "schedule"})) == [("cron_required", "trigger.cron")]
        assert check(rule(trigger={"kind": "schedule", "cron": "  "})) == [
            ("cron_required", "trigger.cron")
        ]
        assert check(rule(trigger={"kind": "schedule", "cron": "0 3 * *"})) == [
            ("cron_invalid", "trigger.cron")
        ]
        assert check(rule(trigger={"kind": "schedule", "cron": "0 3 * * *"})) == []

    def test_relation_trigger_must_reach_the_subject(self):
        trig = {"kind": "relation.created", "relation_type": "relAppToCapability"}
        assert check(rule(trigger=trig)) == []
        far = {"kind": "relation.created", "relation_type": "gone"}
        (problem,) = model.validate_rule(rule(trigger=far), MM, **AV)
        assert (problem.code, problem.path) == ("relation_not_reaching", "trigger.relation_type")
        assert problem.params == {"relation_type": "gone", "subject_type": "Application"}

    def test_change_needs_update_trigger(self):
        changed = rule(
            trigger={"kind": "card.created"},
            conditions={
                "mode": "all",
                "members": [{"field": "change.attributes.costTotalAnnual", "op": "changed"}],
            },
        )
        assert check(changed) == [("change_needs_update_trigger", "conditions.members[0].field")]
        crossed = rule(
            conditions={
                "mode": "all",
                "members": [
                    {
                        "field": "change.attributes.costTotalAnnual",
                        "op": "crossed_above",
                        "value": 100000,
                    }
                ],
            }
        )
        assert check(crossed) == []

    def test_groups_nest_two_levels_and_not_three(self):
        two = rule(
            conditions={
                "mode": "all",
                "members": [
                    {
                        "mode": "any",
                        "members": [
                            {"field": "subtype", "op": "is", "value": "microservice"},
                            {"field": "tags", "op": "has_any", "value": ["t-gold"]},
                        ],
                    }
                ],
            }
        )
        assert check(two) == []
        three = rule(
            conditions={
                "mode": "all",
                "members": [
                    {
                        "mode": "any",
                        "members": [
                            {"mode": "all", "members": [{"field": "name", "op": "is_empty"}]}
                        ],
                    }
                ],
            }
        )
        (problem,) = model.validate_rule(three, MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "group_too_deep",
            "conditions.members[0].members[0]",
            {"max": 2},
        )

    def test_a_nested_row_has_a_nested_path(self):
        nested = rule(
            conditions={
                "mode": "all",
                "members": [{"mode": "any", "members": [{"field": "name", "op": "is"}]}],
            }
        )
        assert check(nested) == [
            ("condition_value_required", "conditions.members[0].members[0].value")
        ]

    def test_group_shape(self):
        def groups(**g):
            return check(rule(conditions={"mode": "all", "members": [], **g}))

        assert groups(mode="some") == [("group_mode_invalid", "conditions.mode")]
        assert groups(members="x") == [("group_members_not_list", "conditions.members")]
        assert check(rule(conditions={"mode": "all", "members": ["x"]})) == [
            ("condition_not_object", "conditions.members[0]")
        ]
        assert check(
            rule(conditions={"mode": "all", "members": [{"mode": "any", "members": 3}]})
        ) == [("group_members_not_list", "conditions.members[0].members")]

    def test_member_limit(self):
        rows = [{"field": "name", "op": "is_empty"}] * 50
        assert check(rule(conditions={"mode": "all", "members": rows})) == []
        (problem,) = model.validate_rule(
            rule(conditions={"mode": "all", "members": [*rows, rows[0]]}), MM, **AV
        )
        assert (problem.code, problem.path, problem.params) == (
            "too_many_members",
            "conditions",
            {"max": 50},
        )

    def test_value_shapes(self):
        assert one_row({"field": "attributes.goLive", "op": "within_next_days", "value": 90}) == []
        assert one_row({"field": "attributes.goLive", "op": "within_next_days", "value": -1}) == [
            ("condition_value_not_count", "conditions.members[0].value")
        ]
        assert one_row(
            {"field": "attributes.goLive", "op": "within_next_days", "value": "soon"}
        ) == [("condition_value_not_count", "conditions.members[0].value")]
        assert (
            one_row({"field": "attributes.costTotalAnnual", "op": "between", "value": [1, 2]}) == []
        )
        # the editor reports a bad range as a missing value; so does the server
        assert one_row({"field": "attributes.costTotalAnnual", "op": "between", "value": [1]}) == [
            ("condition_value_required", "conditions.members[0].value")
        ]
        assert one_row({"field": "attributes.costTotalAnnual", "op": "gt", "value": "big"}) == [
            ("condition_value_not_number", "conditions.members[0].value")
        ]
        assert one_row({"field": "attributes.regions", "op": "contains_any", "value": "eu"}) == [
            ("condition_value_not_list", "conditions.members[0].value")
        ]
        assert one_row({"field": "attributes.regions", "op": "contains_any", "value": ["eu"]}) == []
        assert one_row({"field": "tags", "op": "has_all", "value": ["t-gold", "t-nope"]}) == [
            ("condition_tag_unknown", "conditions.members[0].value")
        ]
        assert one_row({"field": "subtype", "op": "is", "value": "mainframe"}) == [
            ("condition_subtype_unknown", "conditions.members[0].value")
        ]
        assert one_row({"field": "lifecycle.phase", "op": "is", "value": "retired"}) == [
            ("condition_phase_invalid", "conditions.members[0].value")
        ]
        assert one_row({"field": "lifecycle.phase", "op": "is", "value": "endOfLife"}) == []
        assert one_row({"field": "attributes.isCritical", "op": "is_true"}) == []

    def test_change_value_must_be_a_number_for_threshold_operators(self):
        row = {"field": "change.attributes.costTotalAnnual", "op": "crossed_above", "value": "x"}
        assert one_row(row) == [("condition_value_not_number", "conditions.members[0].value")]

    def test_actions_required_and_limit(self):
        assert check(rule(actions=[])) == [("actions_required", "actions")]
        assert check(rule(actions="x")) == [("actions_required", "actions")]
        stop = {"kind": "stop"}
        assert check(rule(actions=[stop] * 25)) == []
        (problem,) = model.validate_rule(rule(actions=[stop] * 26), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "too_many_actions",
            "actions",
            {"max": 25},
        )

    def test_a_missing_parameter_is_named(self):
        (problem,) = model.validate_rule(
            rule(actions=[{"kind": "set_field", "field": "hostingType"}]), MM, **AV
        )
        assert (problem.code, problem.path, problem.params) == (
            "action_param_required",
            "actions[0].value",
            {"param": "value"},
        )

    def test_an_action_must_be_an_object(self):
        assert check(rule(actions=["x"])) == [("action_not_object", "actions[0]")]

    def test_actions(self):
        assert one_action({"kind": "set_field", "field": "hostingType", "value": "cloud"}) == []
        assert one_action({"kind": "set_field", "field": "nope", "value": "x"}) == [
            ("action_field_unknown", "actions[0].field")
        ]
        assert one_action({"kind": "clear_field", "field": "nope"}) == [
            ("action_field_unknown", "actions[0].field")
        ]
        assert one_action(
            {"kind": "set_lifecycle_date", "phase": "nope", "date": "2026-01-01"}
        ) == [("action_phase_invalid", "actions[0].phase")]
        assert one_action({"kind": "set_subtype", "subtype": "nope"}) == [
            ("action_subtype_unknown", "actions[0].subtype")
        ]
        assert one_action({"kind": "set_tags", "tag_ids": ["t-gold"], "mode": "add"}) == []
        assert one_action({"kind": "set_tags", "tag_ids": ["t-nope"], "mode": "add"}) == [
            ("action_tag_unknown", "actions[0].tag_ids")
        ]
        assert one_action({"kind": "set_tags", "tag_ids": ["t-gold"], "mode": "toggle"}) == [
            ("tag_mode_invalid", "actions[0].mode")
        ]
        assert one_action({"kind": "archive_card", "confirm": True}) == []
        assert one_action({"kind": "archive_card", "confirm": "yes"}) == [
            ("archive_confirm_required", "actions[0].confirm")
        ]
        assert one_action({"kind": "stop"}) == []

    def test_relation_actions(self):
        related = {
            "kind": "create_related_card",
            "card_type": "BusinessCapability",
            "name_template": "{{card.name}} capability",
            "relation_type": "relAppToCapability",
        }
        assert one_action(related) == []
        assert one_action({**related, "card_type": "Application"}) == [
            ("relation_card_type_mismatch", "actions[0].card_type")
        ]
        assert one_action({**related, "relation_type": "gone"}) == [
            ("relation_not_reaching", "actions[0].relation_type")
        ]
        link = {
            "kind": "link_relation",
            "relation_type": "relAppToCapability",
            "target": {"kind": "card", "card_id": "abc"},
        }
        assert one_action(link) == []
        assert one_action({**link, "target": {"kind": "card"}}) == [
            ("card_ref_card_required", "actions[0].target.card_id")
        ]
        assert one_action({**link, "target": {"kind": "related"}}) == [
            ("card_ref_relation_required", "actions[0].target.relation_type")
        ]
        assert one_action({**link, "target": {"kind": "moon"}}) == [
            ("card_ref_invalid", "actions[0].target")
        ]
        # an unreachable relation does not hide a bad target
        assert one_action({**link, "relation_type": "gone", "target": {"kind": "moon"}}) == [
            ("relation_not_reaching", "actions[0].relation_type"),
            ("card_ref_invalid", "actions[0].target"),
        ]
        assert one_action({"kind": "set_parent", "target": {"kind": "parent"}}) == []
        assert one_action({"kind": "set_parent", "target": "x"}) == [
            ("card_ref_invalid", "actions[0].target")
        ]

    def test_people_actions(self):
        actor = {"kind": "assign_stakeholder", "role": "owner", "assignee": {"kind": "actor"}}
        assert one_action(actor) == []
        assert one_action({**actor, "role": "ceo"}) == [("role_unknown", "actions[0].role")]
        assert one_action({**actor, "assignee": {"kind": "everyone"}}) == [
            ("person_ref_invalid", "actions[0].assignee")
        ]
        assert one_action({**actor, "assignee": {"kind": "user"}}) == [
            ("person_ref_user_required", "actions[0].assignee.user_id")
        ]
        assert one_action({**actor, "assignee": {"kind": "role_holder", "role": "ceo"}}) == [
            ("role_unknown", "actions[0].assignee.role")
        ]
        todo = {"kind": "create_todo", "description_template": "x", "assignee": {"kind": "actor"}}
        assert one_action(todo) == []
        assert one_action({**todo, "assignee": None}) == [
            ("action_param_required", "actions[0].assignee")
        ]

    def test_risk_vocabularies(self):
        risk = {
            "kind": "create_risk",
            "title_template": "x",
            "category": "financial",
            "probability": "high",
            "impact": "high",
        }
        assert one_action(risk) == []
        assert one_action({**risk, "category": "fun"}) == [
            ("risk_category_invalid", "actions[0].category")
        ]
        assert one_action({**risk, "probability": "never"}) == [
            ("risk_probability_invalid", "actions[0].probability")
        ]
        assert one_action({**risk, "impact": "meh"}) == [
            ("risk_impact_invalid", "actions[0].impact")
        ]
        assert one_action({**risk, "owner": {"kind": "nobody"}}) == [
            ("person_ref_invalid", "actions[0].owner")
        ]

    def test_template_length(self):
        todo = {"kind": "set_name", "template": "x" * 4000}
        assert one_action(todo) == []
        (problem,) = model.validate_rule(
            rule(actions=[{"kind": "set_name", "template": "x" * 4001}]), MM, **AV
        )
        assert (problem.code, problem.path, problem.params) == (
            "template_too_long",
            "actions[0].template",
            {"max": 4000},
        )

    def test_options_must_be_booleans(self):
        assert check(rule(options={"once_per_subject": True, "reconcile": False})) == []
        assert check(rule(options="x")) == [("options_not_object", "options")]
        assert check(rule(options={"reconcile": "yes"})) == [
            ("option_not_boolean", "options.reconcile")
        ]

    def test_normalise_fills_defaults(self):
        out = model.normalise_rule(
            {"name": "  x ", "subject_type": "Application", "trigger": {"kind": "card.created"}}
        )
        assert out["name"] == "x"
        assert out["conditions"] == {"mode": "all", "members": []}
        assert out["options"] == {"once_per_subject": True, "reconcile": True}
        assert out["enabled"] is False

    def test_chained_is_dropped(self):
        stored = rule(options={"once_per_subject": False, "chained": True})
        assert model.normalise_rule(stored)["options"] == {
            "once_per_subject": False,
            "reconcile": True,
        }
        assert check(rule(options={"chained": "yes"})) == []

    def test_eol_source_custom_is_valid(self):
        assert model.EOL_SOURCES == ("api", "manual", "custom")
        vocab = model.vocabulary(MM, "Application", can_grant_roles=True)
        source = next(f for f in vocab["fields"] if f["path"] == "eol.source")
        assert [o["key"] for o in source["options"]] == ["api", "manual", "custom"]

    def test_unreleased_action_is_refused(self):
        hook = {"kind": "inherit_lifecycle"}
        (problem,) = model.validate_rule(rule(actions=[hook]), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "not_available",
            "actions[0].kind",
            {"kind": "inherit_lifecycle"},
        )

    def test_an_action_outside_the_offered_set_is_refused(self):
        roles = {"kind": "assign_stakeholder", "role": "owner", "assignee": {"kind": "actor"}}
        offered = model.RELEASED_ACTIONS - model.ROLE_ACTIONS
        # released, but this caller may not author it: its own code
        assert one_action(roles, available_actions=offered) == [
            ("role_permission_required", "actions[0].kind")
        ]
        # outside the release altogether stays not_available, whatever the caller offers
        assert one_action(
            {"kind": "inherit_lifecycle"},
            available_actions=model.RELEASED_ACTIONS | {"inherit_lifecycle"},
        ) == [("not_available", "actions[0].kind")]

    def test_maintain_trigger_is_refused_in_this_release(self):
        assert "maintain" in model.TRIGGER_KINDS
        assert "maintain" not in model.RELEASED_TRIGGERS
        assert check(rule(trigger={"kind": "maintain"})) == [("not_available", "trigger.kind")]

    def test_trigger_invalid_lists_only_released_and_offered_kinds(self):
        everything = frozenset(model.TRIGGER_KINDS)
        problems = model.validate_rule(
            rule(trigger={"kind": "sunrise"}),
            MM,
            available_actions=model.RELEASED_ACTIONS,
            available_triggers=everything,
        )
        (problem,) = problems
        assert problem.code == "trigger_invalid"
        assert "maintain" not in problem.params["allowed"]
        assert problem.params["allowed"] == [
            k for k in model.TRIGGER_KINDS if k in model.RELEASED_TRIGGERS
        ]

    def test_trigger_gating_does_not_trust_the_caller(self):
        everything = frozenset(model.TRIGGER_KINDS)
        r = rule(trigger={"kind": "maintain"})
        problems = model.validate_rule(
            r, MM, available_actions=model.RELEASED_ACTIONS, available_triggers=everything
        )
        assert [(p.code, p.path) for p in problems] == [("not_available", "trigger.kind")]
        narrowed = frozenset({"card.created"})
        assert check(rule(trigger={"kind": "card.updated"}), available_triggers=narrowed) == [
            ("not_available", "trigger.kind")
        ]

    def test_the_released_sets(self):
        assert model.RELEASED_TRIGGERS == set(model.TRIGGER_KINDS) - {"maintain"}
        assert model.RELEASED_ACTIONS == {
            "send_survey",
            "set_field",
            "clear_field",
            "set_lifecycle_date",
            "set_subtype",
            "set_parent",
            "set_name",
            "set_description",
            "set_tags",
            "create_related_card",
            "link_relation",
            "archive_card",
            "assign_stakeholder",
            "remove_stakeholder",
            "create_todo",
            "notify",
            "create_risk",
            "update_risk",
            "create_decision",
            "remind_survey",
            "webhook",
            "stop",
        }
        assert set(model.ACTION_KINDS) == model.RELEASED_ACTIONS

    def test_every_released_action_validates_its_required_parameters(self):
        for kind, required in model.ACTION_KINDS.items():
            made = about_surveys if kind == "remind_survey" else lambda a: rule(actions=[a])
            problems = model.validate_rule(made({"kind": kind}), MM, **AV)
            assert {
                p.params["param"] for p in problems if p.code == "action_param_required"
            } == set(required), kind

    def test_update_risk_needs_no_reference(self):
        assert one_action({"kind": "update_risk"}) == []
        assert one_action({"kind": "update_risk", "source_ref_template": "{{card.id}}"}) == []
        long = {"kind": "update_risk", "source_ref_template": "x" * 4001}
        assert one_action(long) == [("template_too_long", "actions[0].source_ref_template")]

    def test_the_vocabulary_does_not_require_the_update_risk_reference(self):
        action = next(
            a
            for a in model.vocabulary(MM, "Application", can_grant_roles=True)["actions"]
            if a["kind"] == "update_risk"
        )
        assert action["required"] == []
        assert "source_ref_template" in action["params"]

    def test_available_actions(self):
        with_roles = model.action_kinds_available(can_grant_roles=True)
        assert set(with_roles) == model.RELEASED_ACTIONS
        without = model.action_kinds_available(can_grant_roles=False)
        assert set(without) == model.RELEASED_ACTIONS - {"assign_stakeholder", "remove_stakeholder"}
        assert "set_field" in without and "stop" in without

    def test_role_permission_problems_edges(self):
        assert model.role_permission_problems(
            {"actions": [{"kind": "set_field"}, {"kind": "assign_stakeholder"}]}
        )
        assert model.role_permission_problems({"actions": [{"kind": "remove_stakeholder"}]})
        assert not model.role_permission_problems({"actions": [{"kind": "set_field"}, "x"]})
        assert not model.role_permission_problems({"actions": [{"kind": ["assign_stakeholder"]}]})
        assert not model.role_permission_problems({"actions": 5})
        assert not model.role_permission_problems({"actions": "assign_stakeholder"})
        assert not model.role_permission_problems({"actions": []})
        assert not model.role_permission_problems({})
        assert not model.role_permission_problems(None)


class TestWarnings:
    def test_organization_subject_warns(self):
        (warning,) = model.rule_warnings(rule(subject_type="Organization"), MM)
        assert warning.as_dict() == {
            "code": "organization_needs_admin",
            "path": "subject_type",
            "params": {},
        }

    def test_other_subjects_do_not(self):
        assert model.rule_warnings(rule(), MM) == []
        assert model.rule_warnings("x", MM) == []


class TestEolFields:
    def test_eol_fields_exist_on_eol_types_only(self):
        assert model.field_type("eol.status", "Application", MM) == "select"
        assert model.field_type("eol.date", "Application", MM) == "date"
        assert model.field_type("eol.support_date", "Application", MM) == "date"
        assert model.field_type("eol.source", "Application", MM) == "select"
        assert model.field_type("eol.linked", "Application", MM) == "boolean"
        assert model.field_type("eol.nope", "Application", MM) is None
        assert model.field_type("eol.status", "BusinessCapability", MM) is None
        assert "ITComponent" in model.EOL_TYPES
        assert set(model.EOL_FIELDS) == {"status", "date", "support_date", "source", "linked"}
        assert model.EOL_STATUSES == ("eol", "approaching", "supported", "unknown")

    def test_eol_rows_validate_like_any_select_or_date(self):
        r = rule(
            trigger={"kind": "schedule", "cron": "0 4 * * 1"},
            conditions={
                "mode": "all",
                "members": [
                    {"field": "eol.status", "op": "is_one_of", "value": ["eol", "approaching"]},
                    {"field": "eol.date", "op": "within_next_days", "value": 90},
                    {"field": "eol.linked", "op": "is_true"},
                ],
            },
        )
        assert check(r) == []
        bad = {"field": "eol.date", "op": "within_next_days", "value": "soon"}
        assert one_row(bad) == [("condition_value_not_count", "conditions.members[0].value")]


class TestProblem:
    def test_as_dict(self):
        p = model.Problem("name_required", "name", {})
        assert p.as_dict() == {"code": "name_required", "path": "name", "params": {}}

    @pytest.mark.source_scan
    def test_every_problem_the_validator_can_return_is_in_problem_codes(self):
        used = set(re.findall(r'\b_p\(\s*"([a-z_]+)"', inspect.getsource(model)))
        assert used == set(model.PROBLEM_CODES)

    def test_the_editor_codes_are_all_known(self):
        assert {
            "name_required",
            "actions_required",
            "cron_required",
            "condition_field_unknown",
            "condition_operator_invalid",
            "condition_value_required",
            "group_too_deep",
            "too_many_members",
            "too_many_actions",
            "name_too_long",
            "template_too_long",
            "action_param_required",
        } <= model.PROBLEM_CODES


class TestVocabulary:
    def vocab(self, subject="Application", roles=True):
        return model.vocabulary(MM, subject, can_grant_roles=roles)

    def fields(self, subject="Application"):
        return {f["path"]: f for f in self.vocab(subject)["fields"]}

    def test_shape(self):
        v = self.vocab()
        assert set(v) == {
            "triggers",
            "fields",
            "operators",
            "change_operators",
            "no_value_ops",
            "list_value_ops",
            "int_value_ops",
            "count_value_ops",
            "range_value_ops",
            "user_value_ops",
            "phase_value_ops",
            "actions",
            "person_refs",
            "card_refs",
            "risk",
            "limits",
        }
        assert v["limits"] == {
            "max_depth": 2,
            "max_members": 50,
            "max_actions": 25,
            "name_length": 200,
            "template_length": 4000,
        }
        assert v["person_refs"] == list(model.PERSON_REFS)
        assert v["card_refs"] == list(model.CARD_REFS)
        assert v["triggers"] == [k for k in model.TRIGGER_KINDS if k in model.RELEASED_TRIGGERS]
        assert v["risk"] == {
            "categories": list(model.RISK_CATEGORIES),
            "probabilities": list(model.RISK_PROBABILITIES),
            "impacts": list(model.RISK_IMPACTS),
        }

    def test_count_operators_are_int_operators_that_count(self):
        v = self.vocab()
        assert v["count_value_ops"] == ["count_eq", "count_gte", "count_lte"]
        assert set(v["count_value_ops"]) <= set(v["int_value_ops"])

    def test_value_operator_lists(self):
        v = self.vocab()
        assert set(v["no_value_ops"]) == model.NO_VALUE_OPS
        assert set(v["list_value_ops"]) == model.LIST_VALUE_OPS
        assert set(v["int_value_ops"]) == model.INT_VALUE_OPS
        assert v["range_value_ops"] == ["between"]
        assert v["user_value_ops"] == ["has_user", "not_has_user"]
        assert v["phase_value_ops"] == ["entered_phase", "left_phase"]

    def test_fields_of_a_type(self):
        fields = self.fields()
        assert fields["name"] == {
            "path": "name",
            "type": "text",
            "group": "card",
            "source": "builtin",
        }
        assert fields["lifecycle.phase"]["group"] == "lifecycle"
        assert fields["lifecycle.plan"] == {
            "path": "lifecycle.plan",
            "type": "date",
            "group": "lifecycle",
            "source": "builtin",
        }
        assert fields["tags"]["type"] == "tags" and fields["tags"]["source"] == "tag"
        assert fields["attributes.costTotalAnnual"] == {
            "path": "attributes.costTotalAnnual",
            "type": "number",
            "group": "attributes",
            "source": "attribute",
            "key": "costTotalAnnual",
            "cost": True,
        }
        assert "cost" not in fields["attributes.hostingType"]
        assert fields["attributes.hostingType"]["options"] == [{"key": "cloud"}]
        assert fields["stakeholders.owner"] == {
            "path": "stakeholders.owner",
            "type": "stakeholder_role",
            "group": "stakeholders",
            "source": "stakeholder",
            "key": "owner",
        }
        assert fields["relations.relAppToCapability"] == {
            "path": "relations.relAppToCapability",
            "type": "relation",
            "group": "relations",
            "source": "relation",
            "key": "relAppToCapability",
        }
        assert "relations.relOrgToApp" in fields
        assert fields["subtype"]["options"] == [
            {"key": "businessApplication"},
            {"key": "microservice"},
        ]
        assert fields["approval_status"]["options"] == [
            {"key": k} for k in ("DRAFT", "APPROVED", "BROKEN", "REJECTED")
        ]
        assert fields["eol.status"]["group"] == "eol" and fields["eol.status"]["source"] == "eol"
        assert fields["eol.status"]["options"] == [{"key": k} for k in model.EOL_STATUSES]

    def test_the_vocabulary_returns_identifiers_never_display_text(self):
        sources = {"builtin", "attribute", "relation", "stakeholder", "tag", "eol"}
        for subject in MM.card_types:
            for f in self.vocab(subject)["fields"]:
                assert "label" not in f, f["path"]
                assert f["source"] in sources, f["path"]
                assert ("key" in f) == (f["source"] in {"attribute", "relation", "stakeholder"})
                assert all(set(o) == {"key"} for o in f.get("options", [])), f["path"]

    def test_a_cost_field_is_marked_so_the_editor_can_leave_it_out_of_the_variable_menu(self):
        fields = self.fields()
        assert fields["attributes.costTotalAnnual"]["cost"] is True
        marked = {p for p, f in fields.items() if f.get("cost")}
        assert marked == {"attributes.costTotalAnnual"}

    def test_a_type_without_an_end_of_life_has_no_eol_fields(self):
        paths = set(self.fields("BusinessCapability"))
        assert not {p for p in paths if p.startswith("eol.")}
        assert not {p for p in paths if p.startswith("stakeholders.")}
        assert "relations.relAppToCapability" in paths
        assert "relations.relOrgToApp" not in paths

    def test_every_offered_field_has_the_type_the_validator_reads(self):
        for subject in MM.card_types:
            for f in self.vocab(subject)["fields"]:
                assert model.field_type(f["path"], subject, MM) == f["type"], f["path"]

    def test_operators_match_the_validator_both_ways(self):
        v = self.vocab()
        every = sorted({op for ops in model.OPERATORS.values() for op in ops})
        for f in v["fields"]:
            for op in every:
                refused = (
                    "condition_operator_invalid"
                    in dict(one_row({"field": f["path"], "op": op, "value": 1})).keys()
                )
                assert refused == (op not in v["operators"][f["type"]]), (f["path"], op)

    def test_change_operators_match_the_validator_both_ways(self):
        v = self.vocab()
        every = sorted({op for ops in model.OPERATORS.values() for op in ops})
        assert "change" not in v["operators"]
        for f in v["fields"]:
            for op in every:
                row = {"field": f"change.{f['path']}", "op": op, "value": 1}
                problems = check(rule(conditions={"mode": "all", "members": [row]}))
                refused = "condition_operator_invalid" in {code for code, _ in problems}
                assert refused == (op not in v["change_operators"][f["type"]]), (f["path"], op)

    def test_actions(self):
        v = self.vocab()
        offered = model.action_kinds_available(can_grant_roles=True)
        assert [a["kind"] for a in v["actions"]] == [k for k in offered if k != "remind_survey"]
        by = {a["kind"]: a for a in v["actions"]}
        assert by["set_field"] == {
            "kind": "set_field",
            "category": "cards",
            "params": ["field", "value"],
            "required": ["field", "value"],
        }
        assert by["create_todo"]["category"] == "people"
        assert by["create_todo"]["params"] == [
            "description_template",
            "assignee",
            "due",
        ]
        assert by["create_risk"]["category"] == "governance"
        assert by["stop"] == {"kind": "stop", "category": "flow", "params": [], "required": []}
        for a in v["actions"]:
            assert set(model.ACTION_KINDS[a["kind"]]) == set(a["required"])
            assert set(a["required"]) <= set(a["params"])

    def test_actions_without_the_roles_permission(self):
        kinds = {a["kind"] for a in self.vocab(roles=False)["actions"]}
        assert "assign_stakeholder" not in kinds and "remove_stakeholder" not in kinds
        assert "set_field" in kinds

    def test_an_unknown_type_offers_the_card_level_fields_only(self):
        paths = set(self.fields("Nope"))
        assert "name" in paths and "lifecycle.phase" in paths
        assert not {p for p in paths if p.startswith(("attributes.", "eol.", "stakeholders."))}


@pytest.mark.parametrize("trigger", sorted(model.RELEASED_TRIGGERS - {"schedule"}))
def test_every_released_trigger_validates(trigger):
    assert check(rule(trigger={"kind": trigger}, conditions={"mode": "all", "members": []})) == []


class TestADateWithoutADay:
    """A fixed date with no day is a missing parameter, not a filled one."""

    NO_DAY = {"kind": "fixed", "date": ""}

    def test_set_lifecycle_date(self):
        action = {"kind": "set_lifecycle_date", "phase": "active", "date": self.NO_DAY}
        assert one_action(action) == [("action_param_required", "actions[0].date")]
        assert one_action({**action, "date": {"kind": "fixed"}}) == [
            ("action_param_required", "actions[0].date")
        ]

    def test_a_todo_due_date(self):
        todo = {"kind": "create_todo", "description_template": "x", "assignee": {"kind": "actor"}}
        assert one_action({**todo, "due": self.NO_DAY}) == [
            ("action_param_required", "actions[0].due")
        ]

    def test_a_risk_target(self):
        risk = {
            "kind": "create_risk",
            "title_template": "x",
            "category": "financial",
            "probability": "high",
            "impact": "high",
        }
        assert one_action({**risk, "target": self.NO_DAY}) == [
            ("action_param_required", "actions[0].target")
        ]
        assert one_action({"kind": "update_risk", "target": self.NO_DAY}) == [
            ("action_param_required", "actions[0].target")
        ]

    def test_a_date_spec_in_set_field(self):
        action = {"kind": "set_field", "field": "goLive", "value": self.NO_DAY}
        assert one_action(action) == [("action_param_required", "actions[0].value")]

    def test_a_full_fixed_date_and_the_relative_kinds_are_valid(self):
        base = {"kind": "set_lifecycle_date", "phase": "active"}
        assert one_action({**base, "date": {"kind": "fixed", "date": "2026-01-01"}}) == []
        assert one_action({**base, "date": {"kind": "today"}}) == []
        assert one_action({**base, "date": {"kind": "today_plus", "days": 7}}) == []
        field = {"kind": "set_field", "field": "goLive"}
        assert one_action({**field, "value": {"kind": "today"}}) == []
        assert one_action({**field, "value": "2026-01-01"}) == []


# --- shape and caps, judged before anything else touches the definition -----------------


def _codes(problems):
    return [(p.code, p.path) for p in problems]


def test_structure_problems_name_a_member_that_is_not_an_object_and_members_that_are_no_list():
    assert _codes(model.structure_problems({"conditions": {"members": ["x"]}})) == [
        ("condition_not_object", "conditions.members[0]")
    ]
    assert _codes(model.structure_problems({"conditions": {"members": 5}})) == [
        ("group_members_not_list", "conditions.members")
    ]


def test_structure_problems_count_the_caps():
    deep: dict = {"mode": "all", "members": []}
    for _ in range(5):
        deep = {"mode": "all", "members": [deep]}
    assert [p.code for p in model.structure_problems({"conditions": deep})] == ["group_too_deep"]
    many = {"conditions": {"members": [{"field": "name", "op": "is_empty"}] * 51}}
    assert [p.code for p in model.structure_problems(many)] == ["too_many_members"]
    actions = {"actions": [{"kind": "stop"}] * 26}
    assert [p.code for p in model.structure_problems(actions)] == ["too_many_actions"]
    long = {"actions": [{"kind": "set_description", "template": "x" * 4001}]}
    assert _codes(model.structure_problems(long)) == [("template_too_long", "actions[0].template")]


def test_structure_problems_of_a_sound_rule_are_empty():
    sound = {
        "conditions": {"mode": "all", "members": [{"mode": "any", "members": []}]},
        "actions": [{"kind": "stop"}],
    }
    assert model.structure_problems(sound) == []
    assert model.structure_problems({}) == []
    assert model.structure_problems("not a rule") == []


def test_normalising_a_malformed_group_keeps_what_it_cannot_read_for_the_validator():
    rule = model.normalise_rule({"conditions": {"mode": "all", "members": ["x", {"field": "a"}]}})
    assert rule["conditions"]["members"] == ["x", {"field": "a"}]
    assert model.normalise_rule({"conditions": {"members": 5}})["conditions"]["members"] == 5


def _nested(levels: int):
    value: object = "x"
    for _ in range(levels):
        value = [value]
    return value


def test_a_value_nested_four_levels_is_too_deep_and_three_is_not():
    action = {"kind": "set_field", "field": "notes"}
    assert model.structure_problems({"actions": [{**action, "value": _nested(3)}]}) == []
    problems = model.structure_problems({"actions": [{**action, "value": _nested(4)}]})
    assert [(p.code, p.path, p.params) for p in problems] == [
        ("value_too_deep", "actions[0].value", {"max": 3})
    ]
    assert model.structure_problems({"actions": [{**action, "value": {"a": {"b": {"c": [1]}}}}]})


def test_the_depth_walk_never_recurses():
    problems = model.structure_problems(
        {"trigger": {"kind": "card.created", "x": _nested(5000)}, "options": _nested(5000)}
    )
    assert [(p.code, p.path) for p in problems] == [
        ("value_too_deep", "trigger.x"),
        ("value_too_deep", "options"),
    ]


def test_a_code_that_is_not_text_is_a_structure_problem_whatever_the_rule_state():
    rule = {
        "trigger": {"kind": {"x": 1}, "cron": ["0"]},
        "conditions": {
            "mode": ["all"],
            "members": [{"field": {"x": 1}, "op": ["is"]}],
        },
        "actions": [{"kind": {"x": 1}}],
    }
    assert _codes(model.structure_problems(rule)) == [
        ("trigger_invalid", "trigger.kind"),
        ("cron_required", "trigger.cron"),
        ("group_mode_invalid", "conditions.mode"),
        ("condition_field_unknown", "conditions.members[0].field"),
        ("condition_operator_invalid", "conditions.members[0].op"),
        ("action_unknown", "actions[0].kind"),
    ]
    assert all(not p.params for p in model.structure_problems(rule))


def test_a_missing_code_is_left_for_the_validator():
    assert model.structure_problems({"trigger": {}, "actions": [{}]}) == []


class TestSetFieldValueShape:
    def test_a_list_or_object_is_refused_for_a_text_field(self):
        for value in (["x"], {"a": 1}):
            action = {"kind": "set_field", "field": "notes", "value": value}
            assert one_action(action) == [("action_value_invalid", "actions[0].value")]
        action = {"kind": "set_field", "field": "costTotalAnnual", "value": [1]}
        assert one_action(action) == [("action_value_invalid", "actions[0].value")]

    def test_a_list_is_fine_for_a_multiple_select_and_a_spec_for_a_date(self):
        assert one_action({"kind": "set_field", "field": "regions", "value": ["eu"]}) == []
        date = {"kind": "today_plus", "days": 3}
        assert one_action({"kind": "set_field", "field": "goLive", "value": date}) == []

    def test_the_problem_names_the_field(self):
        action = {"kind": "set_field", "field": "notes", "value": ["x"]}
        [problem] = model.validate_rule(rule(actions=[action]), MM, **AV)
        assert problem.params == {"field": "notes"}


def test_role_permission_problems_point_at_each_role_action():
    rule = {
        "actions": [
            {"kind": "stop"},
            {"kind": "assign_stakeholder"},
            {"kind": "remove_stakeholder"},
        ]
    }
    problems = model.role_permission_problems(rule)
    assert [(p.code, p.path, p.params) for p in problems] == [
        ("role_permission_required", "actions[1].kind", {"kind": "assign_stakeholder"}),
        ("role_permission_required", "actions[2].kind", {"kind": "remove_stakeholder"}),
    ]
    assert model.role_permission_problems({"actions": [{"kind": "stop"}]}) == []
    assert model.role_permission_problems({}) == []


class TestAuditCodes:
    def test_the_codes_are_the_kinds_and_the_built_in_paths_of_any_subject(self):
        codes = model.audit_codes()
        assert {"card.created", "schedule", "set_field", "stop"} <= codes
        assert {"name", "description", "lifecycle.phase", "lifecycle.active", "eol.status"} <= codes
        assert not {
            c for c in codes if c.startswith(("attributes.", "stakeholders.", "relations."))
        }

    def test_an_unreleased_trigger_kind_is_not_a_code_and_every_released_one_is(self):
        unreleased = set(model.TRIGGER_KINDS) - model.RELEASED_TRIGGERS
        assert unreleased
        codes = model.audit_codes()
        assert not unreleased & codes
        assert model.RELEASED_TRIGGERS <= codes


class TestFallbackUserProblem:
    def test_it_is_a_problem_code_and_the_body_the_settings_route_answers_with(self):
        assert "fallback_user_invalid" in model.PROBLEM_CODES
        assert model.fallback_user_problem().as_dict() == {
            "code": "fallback_user_invalid",
            "path": "fallback_user_id",
            "params": {},
        }


def test_read_scope_restricted_is_a_known_problem_code():
    assert "read_scope_restricted" in model.PROBLEM_CODES


class TestCostUseProblems:
    COST = frozenset({"costTotalAnnual", "budget"})

    @staticmethod
    def row(field, op="gt", value=1):
        return {"field": field, "op": op, "value": value}

    def problems(self, rule, *, view=False, edit=False):
        found = model.cost_use_problems(rule, self.COST, can_view=view, can_edit=edit)
        return [(p.code, p.path, p.params) for p in found]

    def rule(self, members=(), actions=()):
        return {"conditions": {"mode": "all", "members": list(members)}, "actions": list(actions)}

    def test_new_codes_are_known(self):
        assert {"cost_view_required", "cost_edit_required"} <= model.PROBLEM_CODES

    def test_a_condition_on_a_cost_field_needs_view_at_its_member(self):
        rule = self.rule([self.row("name", "contains"), self.row("attributes.costTotalAnnual")])
        assert self.problems(rule) == [("cost_view_required", "conditions.members[1]", {})]
        assert self.problems(rule, view=True) == []

    def test_every_cost_key_of_the_type_counts_not_only_the_derived_one(self):
        rule = self.rule([self.row("attributes.budget")])
        assert self.problems(rule) == [("cost_view_required", "conditions.members[0]", {})]

    def test_a_nested_group_and_a_change_condition_are_caught(self):
        rule = self.rule(
            [
                {"mode": "any", "members": [self.row("attributes.budget")]},
                self.row("change.attributes.costTotalAnnual", "increased_above"),
            ]
        )
        assert self.problems(rule) == [
            ("cost_view_required", "conditions.members[0].members[0]", {}),
            ("cost_view_required", "conditions.members[1]", {}),
        ]

    def test_a_change_of_a_change_is_still_a_cost_condition(self):
        rule = self.rule([self.row("change.change.attributes.budget", "changed", None)])
        assert self.problems(rule) == [("cost_view_required", "conditions.members[0]", {})]

    def test_a_field_that_is_no_cost_is_never_refused(self):
        rule = self.rule(
            [self.row("attributes.users"), self.row("change.attributes.notes", "changed")],
            [{"kind": "set_field", "field": "notes", "value": 1}],
        )
        assert self.problems(rule) == []

    def test_a_write_to_a_cost_field_needs_view_and_edit_at_its_action(self):
        rule = self.rule(actions=[{"kind": "set_field", "field": "budget", "value": 1}])
        assert self.problems(rule) == [
            ("cost_view_required", "actions[0]", {}),
            ("cost_edit_required", "actions[0]", {}),
        ]
        assert self.problems(rule, view=True) == [("cost_edit_required", "actions[0]", {})]
        assert self.problems(rule, view=True, edit=True) == []

    def test_clearing_a_cost_field_is_a_write_too(self):
        rule = self.rule(actions=[{"kind": "stop"}, {"kind": "clear_field", "field": "budget"}])
        assert self.problems(rule, view=True) == [("cost_edit_required", "actions[1]", {})]

    def test_edit_without_view_still_needs_view(self):
        rule = self.rule(actions=[{"kind": "set_field", "field": "budget", "value": 1}])
        assert self.problems(rule, edit=True) == [("cost_view_required", "actions[0]", {})]

    def test_a_malformed_rule_is_no_cost_use_and_never_raises(self):
        for rule in (
            None,
            {},
            {"conditions": "x", "actions": "y"},
            {"conditions": {"members": "z"}, "actions": [None, 3, {"kind": 4}]},
            {"conditions": {"members": [None, 3, {"field": 7}, {"members": None}]}},
        ):
            assert self.problems(rule) == []

    def test_a_group_nested_past_the_limit_is_not_walked_but_the_walk_ends(self):
        group: dict = {"members": [self.row("attributes.budget")]}
        for _ in range(model.MAX_GROUP_DEPTH + 5):
            group = {"members": [group]}
        assert self.problems({"conditions": group}) == []


def deep_value(levels: int):
    value: object = 1
    for _ in range(levels):
        value = [value]
    return value


class TestSizeBounds:
    LONG = "x" * (model.MAX_TEMPLATE_LENGTH + 1)

    @staticmethod
    def codes(rule):
        return [(p.code, p.path, p.params) for p in model.structure_problems(rule)]

    @staticmethod
    def rule(*, members=(), actions=(), trigger=None):
        return {
            "trigger": trigger or {"kind": "card.created"},
            "conditions": {"mode": "all", "members": list(members)},
            "actions": list(actions),
        }

    def test_an_action_text_over_the_template_cap_is_refused_at_its_parameter(self):
        too_long = {"kind": "set_field", "field": "notes", "value": self.LONG}
        assert self.codes(self.rule(actions=[too_long])) == [
            ("template_too_long", "actions[0].value", {"max": model.MAX_TEMPLATE_LENGTH})
        ]
        fits = {**too_long, "value": "x" * model.MAX_TEMPLATE_LENGTH}
        assert self.codes(self.rule(actions=[fits])) == []

    def test_an_action_list_over_the_member_cap_is_refused(self):
        ids = [str(i) for i in range(model.MAX_MEMBERS + 1)]
        tags = {"kind": "set_tags", "tag_ids": ids, "mode": "add"}
        assert self.codes(self.rule(actions=[tags])) == [
            ("too_many_members", "actions[0].tag_ids", {"max": model.MAX_MEMBERS})
        ]
        assert self.codes(self.rule(actions=[{**tags, "tag_ids": ids[:-1]}])) == []

    def test_a_condition_value_is_bounded_as_a_text_a_list_and_the_texts_in_a_list(self):
        def row(value):
            return {"field": "attributes.notes", "op": "is_one_of", "value": value}

        members = [
            row(self.LONG),
            row(list(range(model.MAX_MEMBERS + 1))),
            row([self.LONG]),
            row(["fine", list(range(model.MAX_MEMBERS))]),
        ]
        assert self.codes(self.rule(members=members)) == [
            ("template_too_long", "conditions.members[0].value", {"max": 4000}),
            ("too_many_members", "conditions.members[1].value", {"max": 50}),
            ("template_too_long", "conditions.members[2].value[0]", {"max": 4000}),
        ]

    def test_a_trigger_with_extra_keys_or_a_huge_key_is_refused(self):
        extra = {"kind": "card.created", **{f"k{i}": 1 for i in range(model.MAX_TRIGGER_KEYS)}}
        assert self.codes(self.rule(trigger=extra)) == [("trigger_invalid", "trigger", {})]
        huge_key = {"kind": "card.created", "k" * (model.MAX_NAME_LENGTH + 1): 1}
        assert self.codes(self.rule(trigger=huge_key)) == [("trigger_invalid", "trigger", {})]
        edge = {"kind": "schedule", "cron": "0 9 * * *", "relation_type": "r"}
        assert self.codes(self.rule(trigger=edge)) == []

    def test_a_condition_member_takes_at_most_the_key_cap_and_short_key_names(self):
        base = {"field": "attributes.notes", "op": "is_one_of", "value": ["a"]}

        def with_keys(count, name_length=5):
            extra = {f"{i:0{name_length}d}": 1 for i in range(count - len(base))}
            return {**base, **extra}

        full = with_keys(model.MAX_MEMBER_KEYS)
        assert len(full) == model.MAX_MEMBER_KEYS and self.codes(self.rule(members=[full])) == []
        over = with_keys(model.MAX_MEMBER_KEYS + 1)
        assert self.codes(self.rule(members=[over])) == [
            ("condition_not_object", "conditions.members[0]", {})
        ]
        huge_key = {**base, "k" * (model.MAX_NAME_LENGTH + 1): 1}
        assert self.codes(self.rule(members=[huge_key])) == [
            ("condition_not_object", "conditions.members[0]", {})
        ]
        edge = {**base, "k" * model.MAX_NAME_LENGTH: 1}
        assert self.codes(self.rule(members=[edge])) == []

    def test_every_value_of_a_condition_member_is_size_checked_not_only_value(self):
        member = {"field": "attributes.notes", "op": "eq", "value": 1, "note": self.LONG}
        assert self.codes(self.rule(members=[member])) == [
            ("template_too_long", "conditions.members[0].note", {"max": 4000})
        ]
        nested = {"field": "attributes.notes", "op": "eq", "extra": deep_value(4)}
        assert self.codes(self.rule(members=[nested])) == [
            ("value_too_deep", "conditions.members[0].extra", {"max": model.MAX_VALUE_DEPTH})
        ]

    def test_an_action_takes_at_most_the_key_cap_and_short_key_names(self):
        base = {"kind": "set_field", "field": "notes", "value": "x"}
        full = {**base, **{f"k{i}": 1 for i in range(model.MAX_ACTION_KEYS - len(base))}}
        assert len(full) == model.MAX_ACTION_KEYS and self.codes(self.rule(actions=[full])) == []
        over = {**full, "one_more": 1}
        assert self.codes(self.rule(actions=[over])) == [("action_not_object", "actions[0]", {})]
        huge_key = {**base, "k" * (model.MAX_NAME_LENGTH + 1): 1}
        assert self.codes(self.rule(actions=[huge_key])) == [
            ("action_not_object", "actions[0]", {})
        ]
        edge = {**base, "k" * model.MAX_NAME_LENGTH: 1}
        assert self.codes(self.rule(actions=[edge])) == []

    def test_the_largest_real_action_fits_the_key_cap(self):
        keys = {"kind", "title_template", "description_template", "category", "probability"}
        keys |= {"impact", "owner", "target", "source_ref_template"}
        assert len(keys) < model.MAX_ACTION_KEYS
        action = dict.fromkeys(keys, "x")
        assert self.codes(self.rule(actions=[action])) == []

    def test_a_trigger_text_over_the_template_cap_is_refused(self):
        trigger = {"kind": "schedule", "cron": self.LONG}
        assert ("template_too_long", "trigger.cron", {"max": 4000}) in self.codes(
            self.rule(trigger=trigger)
        )


NOTIFY = {"kind": "notify", "recipients": [{"kind": "actor"}], "title_template": "{{card.name}}"}


class TestNotify:
    def test_a_valid_notify(self):
        action = {
            **NOTIFY,
            "recipients": [{"kind": "actor"}, {"kind": "role_holder", "role": "owner"}],
            "message_template": "m {{card.name}}",
            "summary_title_template": "{{ rule.name }}: {{count}} {{cards}}",
        }
        assert one_action(action) == []

    def test_recipients_are_required_and_each_is_a_person(self):
        assert one_action({**NOTIFY, "recipients": []}) == [
            ("action_param_required", "actions[0].recipients")
        ]
        assert one_action({**NOTIFY, "recipients": {"kind": "actor"}}) == [
            ("person_ref_invalid", "actions[0].recipients")
        ]
        people = [{"kind": "user"}, {"kind": "role_holder", "role": "nope"}]
        assert one_action({**NOTIFY, "recipients": people}) == [
            ("person_ref_user_required", "actions[0].recipients[0].user_id"),
            ("role_unknown", "actions[0].recipients[1].role"),
        ]

    def test_at_most_20_recipients(self):
        actor = {"kind": "actor"}
        assert one_action({**NOTIFY, "recipients": [actor] * 20}) == []
        assert one_action({**NOTIFY, "recipients": [actor] * 21}) == [
            ("too_many_recipients", "actions[0].recipients")
        ]

    def test_the_summary_title_knows_only_the_summary_placeholders(self):
        (problem,) = model.validate_rule(
            rule(actions=[{**NOTIFY, "summary_title_template": "{{card.name}} {{count}}"}]),
            MM,
            **AV,
        )
        assert (problem.code, problem.path, problem.params) == (
            "placeholder_unknown",
            "actions[0].summary_title_template",
            {"placeholder": "card.name"},
        )

    def test_the_vocabulary_offers_notify(self):
        vocab = model.vocabulary(MM, "Application", can_grant_roles=False)
        (notify,) = [a for a in vocab["actions"] if a["kind"] == "notify"]
        assert notify == {
            "kind": "notify",
            "category": "people",
            "params": [
                "recipients",
                "title_template",
                "message_template",
                "summary_title_template",
            ],
            "required": ["recipients", "title_template"],
        }


@pytest.mark.parametrize("user_id", ["not-a-uuid", ["x"], 5], ids=["text", "list", "number"])
def test_a_person_must_be_a_user_id(user_id):
    people = [{"kind": "user", "user_id": user_id}]
    assert one_action({**NOTIFY, "recipients": people}) == [
        ("person_ref_user_required", "actions[0].recipients[0].user_id")
    ]


SEND = {
    "kind": "send_survey",
    "name_template": "{{rule.name}} {{today}}",
    "roles": ["owner"],
    "fields": [{"key": "notes", "action": "maintain"}],
}


def survey_problems(*actions, trigger=None):
    return check(
        rule(
            trigger=trigger or {"kind": "schedule", "cron": "0 3 * * *"},
            actions=list(actions),
        )
    )


def _problems(rule_: dict, meta: model.Metamodel = MM) -> list[tuple[str, str, dict]]:
    """With ``params``: the client builds its sentence from them."""
    return [(p.code, p.path, p.params) for p in model.validate_rule(rule_, meta, **AV)]


def _scheduled_rule(*actions: dict) -> dict:
    return rule(trigger={"kind": "schedule", "cron": "0 3 * * *"}, actions=list(actions))


class TestSendSurvey:
    def test_a_valid_action(self):
        optional = {"message_template": "{{today}}", "description_template": "{{rule.name}}"}
        assert survey_problems({**SEND, **optional}) == []

    def test_an_event_trigger_is_refused(self):
        assert survey_problems(SEND, trigger={"kind": "card.updated"}) == [
            ("action_needs_schedule", "actions[0].kind")
        ]

    @pytest.mark.parametrize("expr", ["* * * * *", "*/30 * * * *", "0 */6 * * *", "0 8,20 * * *"])
    def test_a_survey_is_scheduled_at_most_once_a_day(self, expr):
        trigger = {"kind": "schedule", "cron": expr}
        assert survey_problems(SEND, trigger=trigger) == [
            ("survey_schedule_too_often", "trigger.cron")
        ]
        assert one_action(NOTIFY) == []
        assert check(rule(trigger=trigger, actions=[NOTIFY])) == []

    @pytest.mark.parametrize("expr", ["0 7 * * *", "0 7 * * 1", "0 7 1 */3 *"])
    def test_a_daily_or_rarer_survey_is_accepted(self, expr):
        assert survey_problems(SEND, trigger={"kind": "schedule", "cron": expr}) == []

    def test_an_invalid_cron_is_only_reported_as_invalid(self):
        assert survey_problems(SEND, trigger={"kind": "schedule", "cron": "* * * *"}) == [
            ("cron_invalid", "trigger.cron")
        ]

    def test_at_most_one_in_a_rule(self):
        assert survey_problems(SEND, SEND) == [("survey_action_repeated", "actions[1].kind")]

    def test_required_parameters(self):
        assert survey_problems({**SEND, "roles": []}) == [
            ("action_param_required", "actions[0].roles")
        ]

    def test_roles_must_exist_on_the_type(self):
        # every unknown role is reported, not only the last
        assert survey_problems({**SEND, "roles": ["owner", "nope", "gone"]}) == [
            ("role_unknown", "actions[0].roles[1]"),
            ("role_unknown", "actions[0].roles[2]"),
        ]
        assert _problems(_scheduled_rule({**SEND, "roles": "owner"})) == [
            ("action_value_invalid", "actions[0].roles", {"field": "roles"})
        ]

    def test_field_rows(self):
        def one(*rows):
            return _problems(_scheduled_rule({**SEND, "fields": list(rows)}))

        notes = {"key": "notes", "action": "confirm"}
        assert one(notes, notes) == [
            ("survey_field_repeated", "actions[0].fields[1]", {"field": "notes"})
        ]
        assert one({"key": "nope", "action": "maintain"}) == [
            (
                "action_field_unknown",
                "actions[0].fields[0]",
                {"field": "nope", "subject_type": "Application"},
            )
        ]
        assert one({"key": "costTotalAnnual", "action": "maintain"}) == [
            ("survey_field_is_cost", "actions[0].fields[0]", {"field": "costTotalAnnual"})
        ]
        for bad in (
            {"key": "notes", "action": "erase"},
            {"action": "maintain"},
            {"key": 5, "action": "confirm"},
            {"key": "", "action": "confirm"},
            "notes",
        ):
            assert one(bad) == [
                ("action_value_invalid", "actions[0].fields[0]", {"field": "fields"})
            ]
        assert _problems(_scheduled_rule({**SEND, "fields": "notes"})) == [
            ("action_value_invalid", "actions[0].fields", {"field": "fields"})
        ]

    def test_at_most_twenty_fields(self):
        assert (model.MAX_SURVEY_FIELDS, model.MAX_SURVEY_CARDS) == (20, 500)
        rows = [{"key": f"f{i}", "action": "maintain"} for i in range(21)]
        (problem,) = model.validate_rule(
            rule(
                trigger={"kind": "schedule", "cron": "0 3 * * *"},
                actions=[{**SEND, "fields": rows}],
            ),
            MM,
            **AV,
        )
        assert (problem.code, problem.path, problem.params) == (
            "too_many_survey_fields",
            "actions[0].fields",
            {"max": 20},
        )

    @pytest.mark.parametrize("param", ["name_template", "message_template", "description_template"])
    def test_texts_take_only_the_rule_name_and_the_date(self, param):
        for name in ("card.name", "count"):
            assert _problems(_scheduled_rule({**SEND, param: f"{{{{{name}}}}}"})) == [
                ("placeholder_unknown", f"actions[0].{param}", {"placeholder": name})
            ]

    def test_a_text_that_is_not_text_is_refused(self):
        assert _problems(_scheduled_rule({**SEND, "message_template": 7})) == [
            (
                "action_value_invalid",
                "actions[0].message_template",
                {"field": "message_template"},
            )
        ]

    def test_the_vocabulary_offers_it(self):
        actions = model.vocabulary(MM, "Application", can_grant_roles=True)["actions"]
        entry = next(a for a in actions if a["kind"] == "send_survey")
        assert entry["category"] == "people"
        assert entry["required"] == ["name_template", "roles", "fields"]
        assert "remind_survey" not in [a["kind"] for a in actions]


REMIND = dict(kind="remind_survey", title_template="{{count}} waiting: {{surveys}}")


def about_surveys(*actions, **overrides):
    base = {
        "name": "Chase",
        "subject_type": "__surveys__",
        "trigger": {"kind": "schedule", "cron": "0 8 * * 1"},
        "conditions": {
            "mode": "all",
            "members": [{"field": "completion", "op": "lt", "value": 100}],
        },
        "actions": list(actions) or [REMIND],
    }
    return {**base, **overrides}


def tell(**kw):
    who = {"kind": "user", "user_id": "00000000-0000-0000-0000-000000000001"}
    return {"kind": "notify", "recipients": [who], "title_template": "t", **kw}


class TestRuleAboutSurveys:
    def test_the_three_allowed_actions(self):
        notify = tell(
            title_template="{{survey.name}} {{survey.completion}} {{rule.name}} {{today}}",
            summary_title_template="{{rule.name}} {{count}} {{surveys}}",
        )
        assert check(about_surveys(REMIND, notify, {"kind": "stop"})) == []

    @pytest.mark.parametrize(
        "action",
        [
            {"kind": "create_todo", "description_template": "d", "assignee": {"kind": "actor"}},
            SEND,
            {"kind": "set_field", "field": "notes", "value": 1},
        ],
        ids=["todo", "survey", "field"],
    )
    def test_any_other_action_is_refused(self, action):
        assert check(about_surveys(action)) == [("action_not_for_subject", "actions[0].kind")]

    def test_a_card_rule_cannot_remind(self):
        assert _problems(rule(actions=[REMIND])) == [
            ("action_not_for_subject", "actions[0].kind", {"kind": "remind_survey"})
        ]

    def test_only_a_schedule_starts_it(self):
        (problem,) = model.validate_rule(about_surveys(trigger={"kind": "card.updated"}), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "trigger_invalid",
            "trigger.kind",
            {"allowed": ["schedule"]},
        )
        assert check(about_surveys(trigger={"kind": "schedule"})) == [
            ("cron_required", "trigger.cron")
        ]

    def test_a_recipient_is_a_person(self):
        role = {"kind": "role_holder", "role": "owner"}
        (problem,) = model.validate_rule(about_surveys(tell(recipients=[role])), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "person_ref_invalid",
            "actions[0].recipients[0]",
            {"allowed": ["user"]},
        )
        assert check(about_surveys(tell(recipients=[{"kind": "user"}]))) == [
            ("person_ref_user_required", "actions[0].recipients[0].user_id")
        ]

    @pytest.mark.parametrize("param", ["after_days", "max_reminders"])
    @pytest.mark.parametrize("value", [0, True, 1.5, "7", 366], ids=repr)
    def test_a_number_out_of_range(self, param, value):
        top = {"after_days": 365, "max_reminders": 20}[param]
        (problem,) = model.validate_rule(about_surveys({**REMIND, param: value}), MM, **AV)
        assert (problem.code, problem.path, problem.params) == (
            "number_out_of_range",
            f"actions[0].{param}",
            {"min": 1, "max": top},
        )

    def test_the_bounds_are_accepted(self):
        for after, most in ((1, 1), (365, 20)):
            action = {**REMIND, "after_days": after, "max_reminders": most}
            assert check(about_surveys(action)) == []
        assert check(about_surveys({**REMIND, "max_reminders": 21})) == [
            ("number_out_of_range", "actions[0].max_reminders")
        ]

    def test_one_reminder_action_per_rule(self):
        assert check(about_surveys(REMIND, REMIND)) == [
            ("survey_action_repeated", "actions[1].kind")
        ]

    @pytest.mark.parametrize(
        ("action", "param"),
        [
            ({**REMIND, "title_template": "{{survey.name}}"}, "title_template"),
            ({**REMIND, "message_template": "{{card.name}}"}, "message_template"),
            (tell(title_template="{{survey.target_type}}"), "title_template"),
            (tell(message_template="{{card.name}}"), "message_template"),
            (tell(summary_title_template="{{cards}}"), "summary_title_template"),
        ],
        ids=["survey-in-reminder", "card-in-reminder", "target-type", "card-in-notify", "cards"],
    )
    def test_a_text_names_only_what_a_survey_has(self, action, param):
        assert check(about_surveys(action)) == [("placeholder_unknown", f"actions[0].{param}")]

    def test_a_text_is_text(self):
        assert check(about_surveys({**REMIND, "message_template": 7})) == [
            ("action_value_invalid", "actions[0].message_template")
        ]

    def test_both_options_are_stored_off(self):
        stored = model.normalise_rule(about_surveys())
        assert stored["options"] == {"once_per_subject": False, "reconcile": False}
        assert model.normalise_rule(rule())["options"]["once_per_subject"] is True

    def test_the_vocabulary_about_surveys(self):
        words = model.vocabulary(MM, "__surveys__", can_grant_roles=True)
        assert words["triggers"] == ["schedule"]
        assert [f["key"] for f in words["fields"]] == list(model.SURVEY_FIELDS)
        assert {f["key"]: f["type"] for f in words["fields"]} == model.SURVEY_FIELDS
        assert [f["key"] for f in words["fields"] if "options" in f] == ["target_type"]
        assert {(f["group"], f["source"]) for f in words["fields"]} == {("survey", "survey")}
        types = next(f for f in words["fields"] if f["path"] == "target_type")
        assert [o["key"] for o in types["options"]] == ["Application", "BusinessCapability"]
        assert [a["kind"] for a in words["actions"]] == [
            "notify",
            "remind_survey",
            "webhook",
            "stop",
        ]
        assert (words["person_refs"], words["card_refs"]) == (["user"], [])

    def test_the_log_knows_the_survey_fields(self):
        assert set(model.SURVEY_FIELDS) <= model.audit_codes()


class TestProblemParams:
    """The client builds its sentence from ``params``: assert them, not the code alone."""

    def test_survey_recipients_must_be_a_list(self):
        assert _problems(about_surveys(tell(recipients="x"))) == [
            ("person_ref_invalid", "actions[0].recipients", {"allowed": ["user"]})
        ]

    def test_survey_recipients_limit(self):
        (who,) = tell()["recipients"]
        assert model.MAX_RECIPIENTS == 20
        assert _problems(about_surveys(tell(recipients=[who] * 20))) == []
        assert _problems(about_surveys(tell(recipients=[who] * 21))) == [
            ("too_many_recipients", "actions[0].recipients", {"max": 20})
        ]

    def test_a_type_that_lists_no_fields_and_no_costs(self):
        bare = model.Metamodel(
            card_types={"Application": {}},
            relation_types={},
            stakeholder_roles={"Application": ["owner"]},
            tags={},
        )
        rule_ = _scheduled_rule({**SEND, "fields": [{"key": "notes", "action": "maintain"}]})
        rule_["conditions"] = {"mode": "all", "members": []}
        assert [(p[0], p[1]) for p in _problems(rule_, bare)] == [
            ("action_field_unknown", "actions[0].fields[0]")
        ]

    def test_exactly_the_field_limit_is_accepted(self):
        keys = [f"f{i}" for i in range(model.MAX_SURVEY_FIELDS)]
        wide = model.Metamodel(
            card_types={"Application": {"fields": dict.fromkeys(keys, "text")}},
            relation_types={},
            stakeholder_roles={"Application": ["owner"]},
            tags={},
        )
        rule_ = _scheduled_rule(
            {**SEND, "fields": [{"key": k, "action": "maintain"} for k in keys]}
        )
        rule_["conditions"] = {"mode": "all", "members": []}
        assert _problems(rule_, wide) == []

    def test_a_survey_after_another_action_still_needs_a_schedule(self):
        assert check(rule(actions=[{"kind": "stop"}, SEND])) == [
            ("action_needs_schedule", "actions[1].kind")
        ]


def test_a_survey_field_of_a_card_type_that_is_gone_is_an_unknown_field():
    """The rule check refuses an unknown type first; this row check must still answer, not crash."""
    row = {"key": "anything", "action": "maintain"}
    assert model._check_survey_field(row, set(), "Gone", MM, "actions[0].fields[0]") == [
        model.Problem(
            "action_field_unknown",
            "actions[0].fields[0]",
            {"field": "anything", "subject_type": "Gone"},
        )
    ]


class TestWebhook:
    URL = "https://hooks.example.com/x"

    def hook(self, **changes):
        return {"kind": "webhook", "url": self.URL, **changes}

    def test_valid_with_and_without_a_secret(self):
        assert one_action(self.hook()) == []
        assert one_action(self.hook(secret="ci")) == []

    @pytest.mark.parametrize(
        "url",
        [
            "http://hooks.example.com/",
            "https://user:pw@hooks.example.com/",
            "https://hooks.example.com:0/",
            "https://hooks.example.com:70000/",
            "https://hooks.example.com:abc/",
            "https://127.0.0.1/",
            "https://hooks.example.com/{{card.name}}",
            "https://hooks.example.com/a b",
            "https://hooks.example.com/" + "a" * 2001,
            "nonsense",
            5,
        ],
    )
    def test_a_bad_address(self, url):
        assert ("webhook_url_invalid", "actions[0].url") in one_action(self.hook(url=url))

    def test_the_address_is_required(self):
        assert one_action({"kind": "webhook"}) == [("action_param_required", "actions[0].url")]

    def test_a_secret_that_is_no_text(self):
        assert one_action(self.hook(secret=5)) == [("action_value_invalid", "actions[0].secret")]

    def test_setup_problems(self):
        saved = rule(actions=[{"kind": "stop"}, self.hook(secret="gone")])
        found = model.webhook_setup_problems(saved, [], [])
        assert [p.as_dict() for p in found] == [
            {
                "code": "webhook_host_not_allowed",
                "path": "actions[1].url",
                "params": {"host": "hooks.example.com"},
            },
            {
                "code": "webhook_secret_unknown",
                "path": "actions[1].secret",
                "params": {"name": "gone"},
            },
        ]
        assert model.webhook_setup_problems(saved, ["other.test"], ["gone"])[0].code == (
            "webhook_host_not_allowed"
        )
        assert model.webhook_setup_problems(saved, ["hooks.example.com"], ["gone"]) == []

    def test_setup_problems_leave_a_bad_address_to_the_validator(self):
        saved = rule(actions=[self.hook(url="nonsense"), "x"])
        assert model.webhook_setup_problems(saved, [], []) == []
        assert model.webhook_setup_problems({"actions": 3}, [], []) == []

    def test_offered_for_surveys_and_in_the_vocabulary(self):
        assert model.SURVEY_ACTIONS == ("remind_survey", "notify", "webhook", "stop")
        for subject in ("Application", model.SURVEY_SUBJECT):
            vocab = model.vocabulary(MM, subject, can_grant_roles=False)
            (hook,) = [a for a in vocab["actions"] if a["kind"] == "webhook"]
            assert hook == {
                "kind": "webhook",
                "category": "integration",
                "params": ["url", "secret"],
                "required": ["url"],
            }
        survey = rule(
            subject_type=model.SURVEY_SUBJECT,
            trigger={"kind": "schedule", "cron": "0 3 * * *"},
            conditions={"mode": "all", "members": []},
            actions=[self.hook()],
        )
        assert check(survey) == []

    def test_templates_ignore_only_the_host_list(self):
        assert model.TEMPLATE_SETUP_CODES == {"webhook_host_not_allowed"}
        assert {"webhook_url_invalid", "webhook_host_not_allowed", "webhook_secret_unknown"} <= (
            model.PROBLEM_CODES
        )


def test_user_refs_finds_every_person_a_rule_names_by_id():
    def who(n):
        return {"kind": "user", "user_id": n}

    definition = {
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "stakeholders.owner", "op": "has_user", "value": "u1"},
                {"field": "name", "op": "is", "value": "not-a-person"},
                {
                    "mode": "any",
                    "members": [
                        {"field": "stakeholders.owner", "op": "not_has_user", "value": "u2"},
                        {"field": "stakeholders.owner", "op": "has_user", "value": ["u3", "u4"]},
                    ],
                },
            ],
        },
        "actions": [
            {"kind": "create_todo", "assignee": who("u5")},
            {"kind": "create_risk", "owner": who("u6"), "target": {"kind": "subject"}},
            {"kind": "notify", "recipients": [{"kind": "actor"}, who("u7")]},
        ],
    }
    assert model.user_refs(definition) == [
        ("u1", "conditions.members[0].value"),
        ("u2", "conditions.members[2].members[0].value"),
        ("u3", "conditions.members[2].members[1].value[0]"),
        ("u4", "conditions.members[2].members[1].value[1]"),
        ("u5", "actions[0].assignee"),
        ("u6", "actions[1].owner"),
        ("u7", "actions[2].recipients[1]"),
    ]


@pytest.mark.parametrize(
    "definition",
    [
        {},
        {"conditions": "x", "actions": "y"},
        {"conditions": {"members": ["x", {"op": ["has_user"], "value": "u1"}]}},
        {"conditions": {"members": [{"op": "has_user", "value": 5}]}},
        {
            "actions": [
                "x",
                {"assignee": {"kind": "user"}},
                {"owner": {"kind": "user", "user_id": 5}},
            ]
        },
    ],
    ids=["empty", "not-containers", "odd-members", "odd-value", "odd-actions"],
)
def test_user_refs_passes_over_a_malformed_rule(definition):
    assert model.user_refs(definition) == []


def _hook() -> dict:
    return {"kind": "webhook", "url": "https://hooks.example.com/t"}


@pytest.mark.parametrize("key", ["headers", "Url", "method"])
def test_a_webhook_action_takes_no_other_key(key):
    action = {**_hook(), "secret": "ci", key: "Bearer T"}
    expected = [("action_not_object", "actions[0]")]
    assert _codes(model.structure_problems({"actions": [action]})) == expected
    # Switching on judges the stored rule with the validator alone.
    assert one_action(action) == expected


def test_the_webhook_keys_are_refused_on_a_webhook_only():
    assert model.structure_problems({"actions": [{"kind": "stop", "headers": "x"}]}) == []
    assert model.structure_problems({"actions": [{**_hook(), "secret": "ci"}]}) == []


@pytest.mark.parametrize("number", [float("nan"), float("inf"), float("-inf")], ids=str)
@pytest.mark.parametrize(
    ("part", "value", "code", "path"),
    [
        ("trigger", lambda n: {"kind": "schedule", "x": n}, "trigger_invalid", "trigger"),
        ("conditions", lambda n: {"members": [], "x": [n]}, "condition_not_object", "conditions"),
        (
            "actions",
            lambda n: [{"kind": "stop", "x": {"y": n}}],
            "action_not_object",
            "actions[0]",
        ),
        ("options", lambda n: {"x": n}, "options_not_object", "options"),
    ],
    ids=["trigger", "conditions", "actions", "options"],
)
def test_a_number_that_is_not_finite_is_a_structure_problem(number, part, value, code, path):
    assert (code, path) in _codes(model.structure_problems({part: value(number)}))


def test_a_finite_number_is_no_structure_problem():
    action = {"kind": "set_field", "field": "x", "value": 1.5e308}
    assert model.structure_problems({"actions": [action], "options": {"x": 10**400}}) == []
