"""Hidden card references in a rule's definition: the token, the masking and the way back."""

from __future__ import annotations

import uuid

from app.services.automations import hidden_refs

RULE = str(uuid.uuid4())
OTHER_RULE = str(uuid.uuid4())
SEEN = str(uuid.uuid4())
HIDDEN = str(uuid.uuid4())


def definition(card_id: str = HIDDEN, other: str = SEEN) -> dict:
    return {
        "trigger": {"kind": "card.updated"},
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "parent_id", "op": "is", "value": card_id},
                {"field": "parent_id", "op": "is_one_of", "value": [card_id, other]},
                {"field": "name", "op": "is", "value": card_id},
                {"mode": "any", "members": [{"field": "change.parent_id", "op": "changed_to"}]},
            ],
        },
        "actions": [
            {
                "kind": "link_relation",
                "relation_type": "r",
                "target": {"kind": "card", "card_id": card_id},
            },
            {"kind": "set_parent", "target": {"kind": "card", "card_id": other}},
            {"kind": "set_parent", "target": {"kind": "parent"}},
        ],
        "options": {},
    }


COND = "condition"
TARGET = "link_relation.target"


def test_the_token_is_stable_per_rule_and_differs_between_rules_cards_and_roles():
    assert hidden_refs.token(RULE, HIDDEN, COND) == hidden_refs.token(RULE, HIDDEN, COND)
    assert hidden_refs.token(RULE, HIDDEN, COND) != hidden_refs.token(OTHER_RULE, HIDDEN, COND)
    assert hidden_refs.token(RULE, HIDDEN, COND) != hidden_refs.token(RULE, SEEN, COND)
    assert hidden_refs.token(RULE, HIDDEN, COND) != hidden_refs.token(RULE, HIDDEN, TARGET)
    assert HIDDEN not in hidden_refs.token(RULE, HIDDEN, COND)


def test_card_ids_lists_references_and_card_condition_values_only():
    assert hidden_refs.card_ids(definition()) == {HIDDEN, SEEN}


def test_mask_replaces_what_the_reader_cannot_read_and_keeps_the_rest():
    masked = hidden_refs.mask(definition(), RULE, visible={SEEN})
    cond = hidden_refs.token(RULE, HIDDEN, COND)
    target = hidden_refs.token(RULE, HIDDEN, TARGET)
    members = masked["conditions"]["members"]
    assert members[0]["value"] == f"hidden:{cond}"
    assert members[1]["value"] == [f"hidden:{cond}", SEEN]
    assert members[2]["value"] == HIDDEN  # not a card field: left as the text it is
    assert masked["actions"][0]["target"] == {"kind": "card", "hidden": target}
    assert masked["actions"][1]["target"] == {"kind": "card", "card_id": SEEN}
    assert repr(masked).count(HIDDEN) == 1


def test_mask_does_not_change_its_input():
    original = definition()
    hidden_refs.mask(original, RULE, visible=set())
    assert original == definition()


def test_a_card_that_does_not_exist_is_masked_like_a_hidden_one():
    masked = hidden_refs.mask(definition(), RULE, visible=set())
    assert masked["actions"][1]["target"].get("hidden")


def test_unmask_turns_a_token_back_into_the_stored_id():
    stored = definition()
    sent = hidden_refs.mask(stored, RULE, visible={SEEN})
    restored, problems = hidden_refs.unmask(sent, RULE, stored)
    assert problems == []
    assert restored == stored


def test_unmask_refuses_a_token_that_matches_nothing_stored():
    stored = definition()
    sent = hidden_refs.mask(definition(card_id=str(uuid.uuid4())), RULE, visible=set())
    _, problems = hidden_refs.unmask(sent, RULE, stored)
    assert {p.code for p in problems} == {"card_ref_unknown"}
    assert {p.path for p in problems} == {
        "conditions.members[0].value",
        "conditions.members[1].value[0]",
        "actions[0].target",
    }


def test_a_token_of_another_rule_is_refused():
    stored = definition()
    sent = hidden_refs.mask(stored, OTHER_RULE, visible=set())
    _, problems = hidden_refs.unmask(sent, RULE, stored)
    assert problems


def test_without_a_stored_rule_every_token_is_refused():
    sent = hidden_refs.mask(definition(), RULE, visible=set())
    _, problems = hidden_refs.unmask(sent, None, None)
    assert len(problems) == 5


def test_a_token_moved_to_another_role_is_refused_like_a_forged_one():
    stored = definition()
    sent = hidden_refs.mask(stored, RULE, visible={SEEN})
    cond_token = sent["conditions"]["members"][0]["value"].removeprefix("hidden:")
    sent["actions"][1]["target"] = {"kind": "card", "hidden": cond_token}  # set_parent.target
    sent["actions"][0]["target"] = {"kind": "card", "hidden": cond_token}  # link_relation.target
    sent["conditions"]["members"][0]["value"] = "hidden:" + hidden_refs.token(RULE, HIDDEN, TARGET)
    _, problems = hidden_refs.unmask(sent, RULE, stored)
    assert {(p.code, p.path) for p in problems} == {
        ("card_ref_unknown", "actions[0].target"),
        ("card_ref_unknown", "actions[1].target"),
        ("card_ref_unknown", "conditions.members[0].value"),
    }


def test_a_role_is_the_action_kind_and_the_parameter_so_a_reorder_keeps_the_token():
    stored = definition()
    sent = hidden_refs.mask(stored, RULE, visible={SEEN})
    sent["actions"].reverse()
    restored, problems = hidden_refs.unmask(sent, RULE, stored)
    assert problems == []
    assert restored["actions"][2] == stored["actions"][0]


def test_a_blank_id_names_no_card():
    blank = {
        "conditions": {
            "mode": "all",
            "members": [{"field": "parent_id", "op": "is", "value": ""}],
        },
        "actions": [{"kind": "set_parent", "target": {"kind": "card", "card_id": ""}}],
    }
    assert hidden_refs.raw_refs(blank) == []
    assert hidden_refs.mask(blank, RULE, visible=set()) == blank


def test_canonical_id_spells_a_uuid_one_way_and_leaves_anything_else_alone():
    plain = str(uuid.uuid4())
    assert hidden_refs.canonical_id(plain.upper()) == plain
    assert hidden_refs.canonical_id(plain.replace("-", "")) == plain
    assert hidden_refs.canonical_id("not-an-id") == "not-an-id"


def test_canonicalise_rewrites_every_named_card_and_keeps_tokens():
    plain = str(uuid.uuid4())
    sent = {
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "parent_id", "op": "is_one_of", "value": [plain.upper(), "hidden:abc"]},
                {"field": "name", "op": "is", "value": plain.upper()},
            ],
        },
        "actions": [
            {"kind": "set_parent", "target": {"kind": "card", "card_id": plain.upper()}},
            {"kind": "set_parent", "target": {"kind": "card", "hidden": "tok"}},
        ],
    }
    out = hidden_refs.canonicalise(sent)
    assert out["conditions"]["members"][0]["value"] == [plain, "hidden:abc"]
    assert out["conditions"]["members"][1]["value"] == plain.upper()  # not a card field
    assert out["actions"][0]["target"]["card_id"] == plain
    assert out["actions"][1]["target"] == {"kind": "card", "hidden": "tok"}
    assert sent["actions"][0]["target"]["card_id"] == plain.upper()


def test_real_ids_pass_through_unmask_untouched():
    restored, problems = hidden_refs.unmask(definition(), None, None)
    assert problems == [] and restored == definition()


def test_raw_refs_list_each_raw_id_with_its_path_and_skip_tokens():
    definition = {
        "conditions": {
            "mode": "all",
            "members": [
                {"field": "parent_id", "op": "is", "value": "c1"},
                {"field": "parent_id", "op": "is", "value": "hidden:abc"},
                {"mode": "any", "members": [{"field": "parent_id", "op": "in", "value": ["c2"]}]},
            ],
        },
        "actions": [
            {"kind": "link_relation", "target": {"kind": "card", "card_id": "c3"}},
            {"kind": "link_relation", "target": {"kind": "card", "hidden": "tok"}},
        ],
    }
    assert sorted(hidden_refs.raw_refs(definition)) == [
        ("c1", "conditions.members[0].value"),
        ("c2", "conditions.members[2].members[0].value[0]"),
        ("c3", "actions[0].target"),
    ]
