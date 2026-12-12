"""Selection planning is deterministic, scoped and free of persistence."""

from datetime import date
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models.card import Card
from app.schemas.archimate_ldv import LdvCandidate, LdvScope
from app.services.archimate.sync_exchange import parse_sync_snapshot

CARD = UUID("12345678-1234-1234-1234-123456789abc")
XML = f"""<model xmlns="http://www.opengroup.org/xsd/archimate/3.0/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" identifier="m">
 <elements><element identifier="e" xsi:type="Device"><name>Old</name><properties>
 <property propertyDefinitionRef="propid-turboea-cardId"><value>{CARD}</value></property>
 </properties></element></elements>
 <propertyDefinitions><propertyDefinition identifier="propid-turboea-cardId" type="string">
 <name>turboea:cardId</name></propertyDefinition></propertyDefinitions>
 <views><diagrams><view identifier="v" xsi:type="Diagram"><name>View</name>
 <node identifier="n" xsi:type="Element" elementRef="e" x="0" y="0" w="120" h="60"/>
 <node identifier="n2" xsi:type="Element" elementRef="e" x="200" y="0" w="120" h="60"/>
 </view></diagrams></views></model>"""


def facts(**changes):
    from app.services.archimate.sync_preview import SyncFacts

    defaults = dict(
        diagram_id=UUID(int=7),
        cards={
            CARD: Card(
                id=CARD, type="ITComponent", subtype="Hardware", name="Current", status="ACTIVE"
            )
        },
        scopes=[
            LdvScope(
                card_type_key="ITComponent",
                card_subtype_key="Hardware",
                candidates=[
                    LdvCandidate(mapping_id="a", element_type="Device"),
                    LdvCandidate(mapping_id="b", element_type="Node"),
                ],
                default_mapping_id="a",
            )
        ],
        allowed_element_types=frozenset({"Node"}),
        reference_day=date(2026, 12, 12),
    )
    return SyncFacts(**(defaults | changes))


def test_preview_names_are_per_occurrence_and_discovery_is_unchecked():
    from app.services.archimate.sync_preview import build_review

    snapshot = parse_sync_snapshot(XML)
    plan = build_review(snapshot, facts(), [])
    names = [o for o in plan.operations if o.action == "refresh_name"]
    assert {o.subject_id for o in names} == {"n", "n2"}
    assert all(o.before["name"] == "Old" and o.proposed["name"] == "Current" for o in names)
    assert all(not o.selected for o in plan.operations)
    assert plan.summary.selected == 0
    assert snapshot.to_xml() == parse_sync_snapshot(XML).to_xml()


@pytest.mark.parametrize(
    "default,requires,chosen", [(None, True, None), ("a", True, None), ("b", False, "Node")]
)
def test_hardware_resolves_before_viewpoint_filter(default, requires, chosen):
    from app.services.archimate.sync_preview import build_review

    f = facts()
    f.scopes[0].default_mapping_id = default
    row = next(
        o
        for o in build_review(parse_sync_snapshot(XML), f, []).operations
        if o.action == "remap_element"
    )
    assert row.eligible_element_types == ["Node"]
    assert row.requires_choice is requires
    assert row.proposed.get("element_type") == chosen


def test_explicit_choice_fingerprint_and_subject_validation():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot = parse_sync_snapshot(XML)
    choice = SyncChoice(subject_id="e", action="remap_element", element_type="Node")
    plan = build_review(snapshot, facts(), [choice])
    assert plan.summary.selected == 1
    assert plan.review_fingerprint != build_review(snapshot, facts(), []).review_fingerprint
    assert plan.review_fingerprint == build_review(snapshot, facts(), [choice]).review_fingerprint
    for bad in ([choice, choice], [SyncChoice(subject_id="e", action="refresh_name")]):
        with pytest.raises(HTTPException) as exc:
            build_review(snapshot, facts(), bad)
        assert exc.value.status_code == 422


def test_exact_empty_subtype_never_inherits_all():
    from app.services.archimate.sync_preview import build_review

    f = facts(
        scopes=[
            LdvScope(
                card_type_key="ITComponent",
                card_subtype_key="Hardware",
                candidates=[],
                default_mapping_id=None,
            ),
            LdvScope(
                card_type_key="ITComponent",
                card_subtype_key=None,
                candidates=[LdvCandidate(mapping_id="c", element_type="Node")],
                default_mapping_id=None,
            ),
        ]
    )
    row = next(
        o
        for o in build_review(parse_sync_snapshot(XML), f, []).operations
        if o.action == "remap_element"
    )
    assert row.eligible_element_types == []
    assert row.blocked_reason == "no_eligible_shape"


def test_capacity_groups_duplicates_and_links_consume_no_slot():
    from app.services.relation_cardinality import CapacityTuple, validate_capacity

    first = CapacityTuple("r", CARD, UUID(int=2), "1:n")
    other = CapacityTuple("r", CARD, UUID(int=3), "1:n")
    assert validate_capacity([], [first, first]) == []
    assert validate_capacity([first], [first]) == []
    assert validate_capacity([], [first, other])
    assert validate_capacity(
        [],
        [
            CapacityTuple("r", UUID(int=1), CARD, "1:1"),
            CapacityTuple("r", UUID(int=2), CARD, "1:1"),
        ],
    )
    assert (
        validate_capacity(
            [],
            [
                CapacityTuple("r", CARD, UUID(int=2), "n:m"),
                CapacityTuple("r", CARD, UUID(int=3), "n:m"),
            ],
        )
        == []
    )


def relation_env(kind="Serving", reversed=False, cardinality="n:m", access=None, shared=False):
    from dataclasses import replace

    from app.models.relation_type import RelationType

    second = UUID(int=22)
    target_shape = "Artifact" if kind == "Access" else "Node"
    xml = XML.replace(
        "</elements>",
        f'''<element identifier="target" xsi:type="{target_shape}"><name>Target</name><properties>
      <property propertyDefinitionRef="propid-turboea-cardId"><value>{second}</value></property>
      </properties></element></elements>
      <relationships><relationship identifier="r" xsi:type="{kind}" source="e" target="target"
      {('accessType="' + access + '"') if access else ""}/></relationships>''',
    )
    xml = xml.replace(
        "</view>",
        """<node identifier="nt" xsi:type="Element" elementRef="target" x="300" y="0"
      w="120" h="60"/>
      <connection identifier="c" xsi:type="Relationship" relationshipRef="r"
      source="n" target="nt"/></view>""",
    )
    if shared:
        xml = xml.replace(
            "</diagrams>",
            """<view identifier="v2" xsi:type="Diagram"><name>Other</name>
          <node identifier="o1" xsi:type="Element" elementRef="e" x="0" y="0" w="120" h="60"/>
          <node identifier="o2" xsi:type="Element" elementRef="target" x="300" y="0"
      w="120" h="60"/>
          <connection identifier="oc" xsi:type="Relationship" relationshipRef="r"
      source="o1" target="o2"/></view></diagrams>""",
        )
    f = facts()
    f.cards[second] = Card(
        id=second, type="ITComponent", subtype=None, name="Target", status="ACTIVE"
    )
    rt = RelationType(
        key="uses",
        label="uses",
        source_type_key="ITComponent",
        target_type_key="ITComponent",
        cardinality=cardinality,
        archimate_type=kind,
        archimate_reversed=reversed,
        archimate_access=access,
        attributes_schema=[],
        is_hidden=False,
    )
    return parse_sync_snapshot(xml), replace(
        f, relation_types={rt.key: rt}, manageable_card_ids=frozenset(f.cards)
    )


def test_reverse_serving_and_same_type_pairs_store_the_type_axis():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(reversed=True)
    plan = build_review(
        snapshot,
        f,
        [SyncChoice(subject_id="r", action="create_relation", relation_type_key="uses")],
    )
    assert plan.issues == []
    (row,) = plan.relations
    assert row.source_id == UUID(int=22)
    assert row.target_id == CARD
    assert plan.summary.creations == 1


@pytest.mark.parametrize("lifecycle", [{"active": "2099-01-01"}, {"endOfLife": "2020-01-01"}])
def test_future_or_expired_tuple_blocks_creation_and_link(lifecycle):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env()
    f.relations[UUID(int=8)] = RelationFact(UUID(int=8), "uses", CARD, UUID(int=22), {}, lifecycle)
    plan = build_review(
        snapshot, f, [SyncChoice(subject_id="r", action="link_existing", relation_type_key="uses")]
    )
    op = next(o for o in plan.operations if o.selected)
    assert op.blocked_reason == "relation_not_effective"
    assert plan.summary.creations == 0
    assert not any(o.action == "create_relation" for o in plan.operations)


def test_preview_shared_relationship_metadata_link_allowed_semantic_adoption_blocked():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env(kind="Access", access="Read", shared=True)
    f.relations[UUID(int=8)] = RelationFact(UUID(int=8), "uses", CARD, UUID(int=22), {}, {})
    choice = SyncChoice(subject_id="r", action="link_existing", relation_type_key="uses")
    assert build_review(snapshot, f, [choice]).issues == []
    f.relation_types["uses"].archimate_access = "Write"
    f.relations[UUID(int=8)] = RelationFact(UUID(int=8), "uses", CARD, UUID(int=22), {}, {})
    plan = build_review(snapshot, f, [choice])
    assert next(o for o in plan.operations if o.selected).blocked_reason == "shared_object"


def test_duplicate_native_tuples_group_before_selection_capacity():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(cardinality="1:n")
    xml = snapshot.to_xml().replace(
        "</ns0:relationships>",
        '<ns0:relationship identifier="r2" xsi:type="Serving" source="e" target="target"/>'
        "</ns0:relationships>",
    )
    xml = xml.replace(
        "</ns0:view>",
        '<ns0:connection identifier="c2" xsi:type="Relationship" relationshipRef="r2" '
        'source="n" target="nt"/></ns0:view>',
    )
    choices = [
        SyncChoice(subject_id=s, action="create_relation", relation_type_key="uses")
        for s in ("r", "r2")
    ]
    plan = build_review(parse_sync_snapshot(xml), f, choices)
    assert plan.issues == []
    assert plan.summary.creations == 1
    assert plan.relations[0].subject_ids == ("r", "r2")


def test_existing_attributes_are_read_only_and_archived_cards_block_inventory():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env()
    f.cards[CARD].status = "ARCHIVED"
    plan = build_review(
        snapshot,
        f,
        [SyncChoice(subject_id="r", action="create_relation", relation_type_key="uses")],
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "sync_card_archived"


def test_local_name_before_shared_name_and_other_view_excluded():
    from app.services.archimate.sync_exchange import with_local_name
    from app.services.archimate.sync_preview import build_review

    snapshot = parse_sync_snapshot(with_local_name(parse_sync_snapshot(XML), "v", "n", "Current"))
    names = [
        o.subject_id
        for o in build_review(snapshot, facts(), []).operations
        if o.action == "refresh_name"
    ]
    assert names == ["n2"]


def test_linked_mapping_reversal_uses_stored_inventory_direction():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env()
    relation_id = UUID(int=8)
    snapshot = parse_sync_snapshot(
        with_sync_link(snapshot, "r", SyncLink("inventory", relation_id, "uses"))
    )
    f.relations[relation_id] = RelationFact(relation_id, "uses", CARD, UUID(int=22), {}, {})
    f.relation_types["uses"].archimate_reversed = True
    plan = build_review(snapshot, f, [SyncChoice(subject_id="r", action="remap_relationship")])
    op = next(o for o in plan.operations if o.selected)
    assert op.blocked_reason is None
    assert (op.proposed["source"], op.proposed["target"]) == ("target", "e")


def test_selected_source_capacity_and_conflicting_attributes():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(cardinality="1:n")
    xml = (
        snapshot.to_xml()
        .replace(
            "</ns0:relationships>",
            '<ns0:relationship identifier="r2" xsi:type="Serving" source="e" target="target"/>'
            "</ns0:relationships>",
        )
        .replace(
            "</ns0:view>",
            '<ns0:connection identifier="c2" xsi:type="Relationship" relationshipRef="r2" '
            'source="n" target="nt"/></ns0:view>',
        )
    )
    f.relation_types["uses"].attributes_schema = [{"key": "mode", "type": "text"}]
    plan = build_review(
        parse_sync_snapshot(xml),
        f,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes={"mode": "a"},
            ),
            SyncChoice(
                subject_id="r2",
                action="create_relation",
                relation_type_key="uses",
                attributes={"mode": "b"},
            ),
        ],
    )
    assert {o.blocked_reason for o in plan.operations if o.selected} == {"conflicting_attributes"}
    assert plan.summary.creations == 0


async def test_unconstrained_capacity_does_not_read_database(db):
    from sqlalchemy import event

    from app.models.relation_type import RelationType
    from app.services.relation_cardinality import occupied_slots

    statements = []
    connection = (await db.connection()).sync_connection

    def record(*args):
        statements.append(args[2])

    event.listen(connection, "before_cursor_execute", record)
    try:
        assert (
            await occupied_slots(db, RelationType(key="r", cardinality="n:m"), CARD, UUID(int=22))
            == []
        )
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert statements == []


def test_crud_access_never_guesses_flags_and_uses_actual_reviewed_values():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(kind="Access", access="ReadWrite")
    rt = f.relation_types["uses"]
    rt.archimate_access = "crud"
    rt.attributes_schema = [
        {"key": key, "type": "boolean"}
        for key in ("crudRead", "crudCreate", "crudUpdate", "crudDelete")
    ]
    empty = build_review(
        snapshot,
        f,
        [SyncChoice(subject_id="r", action="create_relation", relation_type_key="uses")],
    )
    assert (
        next(o for o in empty.operations if o.selected).blocked_reason
        == "access_attributes_required"
    )
    for attrs, mode in [
        ({"crudRead": True}, "Read"),
        ({"crudUpdate": True}, "Write"),
        ({"crudRead": True, "crudDelete": True}, "ReadWrite"),
    ]:
        plan = build_review(
            snapshot,
            f,
            [
                SyncChoice(
                    subject_id="r",
                    action="create_relation",
                    relation_type_key="uses",
                    attributes=attrs,
                )
            ],
        )
        op = next(o for o in plan.operations if o.selected)
        assert op.proposed["access_type"] == mode
        assert op.blocked_reason is None


def test_selected_current_name_is_noop_and_mapping_change_stales_fingerprint():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot = parse_sync_snapshot(XML.replace("<name>Old</name>", "<name>Current</name>"))
    plan = build_review(snapshot, facts(), [SyncChoice(subject_id="n", action="refresh_name")])
    assert plan.summary.diagram_changes == 0
    choice = SyncChoice(subject_id="e", action="remap_element", element_type="Node")
    f = facts()
    before = build_review(snapshot, f, [choice])
    f.scopes[0].default_mapping_id = None
    assert build_review(snapshot, f, [choice]).review_fingerprint != before.review_fingerprint


@pytest.mark.parametrize("change", ["direction", "kind", "access", "association"])
def test_preview_shared_relationship_blocks_every_semantic_remap(change):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    kind = (
        "Access" if change == "access" else "Association" if change == "association" else "Serving"
    )
    snapshot, f = relation_env(
        kind=kind, access="Read" if change == "access" else None, shared=True
    )
    relation_id = UUID(int=8)
    xml = with_sync_link(snapshot, "r", SyncLink("inventory", relation_id, "uses"))
    if change == "association":
        xml = xml.replace('xsi:type="Association"', 'xsi:type="Association" isDirected="true"')
    snapshot = parse_sync_snapshot(xml)
    f.relations[relation_id] = RelationFact(relation_id, "uses", CARD, UUID(int=22), {}, {})
    rt = f.relation_types["uses"]
    if change == "direction":
        rt.archimate_reversed = True
    elif change == "kind":
        rt.archimate_type = "Flow"
    elif change == "access":
        rt.archimate_access = "Write"
    plan = build_review(snapshot, f, [SyncChoice(subject_id="r", action="remap_relationship")])
    assert next(o for o in plan.operations if o.selected).blocked_reason == "shared_object"


@pytest.mark.parametrize(
    "cardinality,target_competition", [("1:n", False), ("1:1", True), ("n:m", False)]
)
def test_complete_selected_normalized_capacity(cardinality, target_competition):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(cardinality=cardinality)
    extra = UUID(int=33)
    f.cards[extra] = Card(id=extra, type="ITComponent", subtype=None, name="Extra", status="ACTIVE")
    from dataclasses import replace

    f = replace(f, manageable_card_ids=frozenset(f.cards))
    source, target = ("extra", "target") if target_competition else ("e", "extra")
    xml = snapshot.to_xml().replace(
        "</ns0:elements>",
        '<ns0:element identifier="extra" xsi:type="Node"><ns0:properties>'
        '<ns0:property propertyDefinitionRef="propid-turboea-cardId">'
        f"<ns0:value>{extra}</ns0:value></ns0:property></ns0:properties>"
        "</ns0:element></ns0:elements>",
    )
    xml = xml.replace(
        "</ns0:relationships>",
        '<ns0:relationship identifier="r2" xsi:type="Serving" '
        f'source="{source}" target="{target}"/>'
        "</ns0:relationships>",
    )
    xml = xml.replace(
        "</ns0:view>",
        '<ns0:node identifier="nx" xsi:type="Element" elementRef="extra" '
        'x="500" y="0" w="120" h="60"/>'
        f'<ns0:connection identifier="c2" xsi:type="Relationship" relationshipRef="r2" '
        f'source="{"nx" if target_competition else "n"}" '
        f'target="{"nt" if target_competition else "nx"}"/>'
        "</ns0:view>",
    )
    plan = build_review(
        parse_sync_snapshot(xml),
        f,
        [
            SyncChoice(subject_id=s, action="create_relation", relation_type_key="uses")
            for s in ("r", "r2")
        ],
    )
    if cardinality == "n:m":
        assert plan.issues == []
        assert plan.summary.creations == 2
    else:
        assert {o.blocked_reason for o in plan.operations if o.selected} == {"cardinality_exceeded"}
        assert plan.summary.creations == 0


def test_shared_element_and_dependent_incident_relationship_are_blocked():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(shared=True)
    plan = build_review(
        snapshot, f, [SyncChoice(subject_id="e", action="remap_element", element_type="Node")]
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "shared_object"
    snapshot, f = relation_env()
    f.scopes[0].candidates = [LdvCandidate(mapping_id="a", element_type="Artifact")]
    from dataclasses import replace

    f = replace(f, allowed_element_types=frozenset({"Artifact"}))
    plan = build_review(
        snapshot, f, [SyncChoice(subject_id="e", action="remap_element", element_type="Artifact")]
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "dependent_relationship"


@pytest.mark.parametrize(
    "attributes",
    [{"value": float("nan")}, {"value": float("inf")}, {str(i): i for i in range(201)}],
)
def test_choice_attributes_are_bounded_finite_json(attributes):
    from pydantic import ValidationError

    from app.schemas.archimate_sync import SyncChoice

    with pytest.raises(ValidationError):
        SyncChoice(
            subject_id="r",
            action="create_relation",
            relation_type_key="uses",
            attributes=attributes,
        )


@pytest.mark.parametrize(
    "policy,reason",
    [
        ("card", "relation_permission_denied"),
        ("organization", "organization_permission_denied"),
        ("cost", "cost_write_denied"),
        ("required_cost", "cost_write_denied"),
        ("attributes", "invalid_attributes"),
    ],
)
def test_selected_creation_honors_each_existing_inventory_write_policy(policy, reason):
    from dataclasses import replace

    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env()
    rt = f.relation_types["uses"]
    attributes = {}
    if policy == "card":
        f = replace(f, manageable_card_ids=frozenset())
    elif policy == "organization":
        f.cards[CARD].type = "Organization"
        rt.source_type_key = "Organization"
    elif policy in ("cost", "required_cost"):
        rt.attributes_schema = [
            {"key": "amount", "type": "cost", "required": policy == "required_cost"}
        ]
        attributes = {"amount": 42} if policy == "cost" else {}
    else:
        rt.attributes_schema = [
            {
                "key": "mode",
                "type": "single_select",
                "required": True,
                "options": [{"key": "allowed", "label": "Allowed"}],
            }
        ]
        attributes = {"mode": "rejected"}
    plan = build_review(
        snapshot,
        f,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes=attributes,
            )
        ],
    )
    op = next(o for o in plan.operations if o.selected)
    assert op.blocked_reason == reason
    assert plan.summary.creations == 0
    assert any(
        o.action == "keep_diagram_only" and o.blocked_reason is None for o in plan.operations
    )


async def test_one_to_many_slot_query_only_reads_source_and_endpoint_columns(db):
    from sqlalchemy import event

    from app.services.relation_cardinality import occupied_slots
    from tests.conftest import create_card, create_card_type, create_relation, create_relation_type

    await create_card_type(db)
    source, target, other = [await create_card(db) for _ in range(3)]
    rt = await create_relation_type(
        db, key="r", source_type_key="Application", target_type_key="Application", cardinality="1:n"
    )
    await create_relation(db, type_key="r", source_id=other.id, target_id=target.id)
    statements = []
    connection = (await db.connection()).sync_connection

    def record(*args):
        statements.append(args[2])

    event.listen(connection, "before_cursor_execute", record)
    try:
        assert await occupied_slots(db, rt, source.id, target.id) == []
    finally:
        event.remove(connection, "before_cursor_execute", record)
    assert len(statements) == 1
    assert "relations.attributes" not in statements[0]
    assert "relations.target_id =" not in statements[0].split("WHERE")[1]


@pytest.mark.parametrize(
    "kind,value",
    [
        ("multiple_select", ["unknown"]),
        ("multiple_select", "allowed"),
        ("multiline_text", {"bad": "object"}),
        ("percentage", 101),
        ("date", "2026-99-99"),
        ("url", "javascript:alert(1)"),
    ],
)
def test_preview_validates_configured_attribute_kinds(kind, value):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env()
    f.relation_types["uses"].attributes_schema = [
        {"key": "field", "type": kind, "options": [{"key": "allowed", "label": "Allowed"}]}
    ]
    plan = build_review(
        snapshot,
        f,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes={"field": value},
            )
        ],
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "invalid_attributes"


@pytest.mark.parametrize("bad", ["type", "self_loop"])
def test_review_rejects_mismatched_imported_link_with_detach_only(bad):
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env()
    rid = UUID(int=8)
    snapshot = parse_sync_snapshot(
        with_sync_link(
            snapshot, "r", SyncLink("inventory", rid, "wrong" if bad == "type" else "uses")
        )
    )
    f.relations[rid] = RelationFact(
        rid, "uses", CARD, CARD if bad == "self_loop" else UUID(int=22), {}, {}
    )
    rows = [o for o in build_review(snapshot, f, []).operations if o.subject_id == "r"]
    assert [o.action for o in rows] == ["detach_reference"]
    assert rows[0].before == {"status": "unavailable"}


@pytest.mark.parametrize("lifecycle", [{"active": "2099-01-01"}, {"endOfLife": "2020-01-01"}])
def test_linked_ineffective_relationship_has_discovery_diagnosis(lifecycle):
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env()
    rid = UUID(int=8)
    snapshot = parse_sync_snapshot(
        with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses"))
    )
    f.relations[rid] = RelationFact(rid, "uses", CARD, UUID(int=22), {}, lifecycle)
    rows = [o for o in build_review(snapshot, f, []).operations if o.subject_id == "r"]
    assert any(o.blocked_reason == "relation_not_effective" for o in rows)


def test_undrawn_model_relationship_blocks_invalid_element_remap():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env()
    xml = snapshot.to_xml().replace('relationshipRef="r"', 'relationshipRef="r2"')
    xml = xml.replace(
        "</ns0:relationships>",
        '<ns0:relationship identifier="r2" xsi:type="Association" '
        'source="e" target="target"/></ns0:relationships>',
    )
    f.scopes[0].candidates = [LdvCandidate(mapping_id="a", element_type="Artifact")]
    from dataclasses import replace

    f = replace(f, allowed_element_types=frozenset({"Artifact"}))
    plan = build_review(
        parse_sync_snapshot(xml),
        f,
        [SyncChoice(subject_id="e", action="remap_element", element_type="Artifact")],
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "dependent_relationship"


@pytest.mark.parametrize(
    "field,value", [("status", "ARCHIVED"), ("type", "Changed"), ("subtype", "Changed")]
)
def test_refresh_name_fingerprint_binds_current_authorized_card_state(field, value):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    f = facts()
    snapshot = parse_sync_snapshot(XML)
    choices = [SyncChoice(subject_id="n", action="refresh_name")]
    before = build_review(snapshot, f, choices).review_fingerprint
    setattr(f.cards[CARD], field, value)
    assert build_review(snapshot, f, choices).review_fingerprint != before


def test_metadata_link_counts_once_without_diagram_change():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env()
    f.relations[UUID(int=8)] = RelationFact(UUID(int=8), "uses", CARD, UUID(int=22), {}, {})
    plan = build_review(
        snapshot, f, [SyncChoice(subject_id="r", action="link_existing", relation_type_key="uses")]
    )
    assert (plan.summary.links, plan.summary.creations, plan.summary.diagram_changes) == (1, 0, 0)


@pytest.mark.parametrize("value", [[], "", None, 0, 1])
def test_optional_boolean_crud_must_be_boolean_when_supplied(value):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review

    snapshot, f = relation_env(kind="Access", access="Read")
    f.relation_types["uses"].archimate_access = "crud"
    f.relation_types["uses"].attributes_schema = [{"key": "crudRead", "type": "boolean"}]
    plan = build_review(
        snapshot,
        f,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key="uses",
                attributes={"crudRead": value},
            )
        ],
    )
    assert next(o for o in plan.operations if o.selected).blocked_reason == "invalid_attributes"


def er_env():
    from dataclasses import replace

    from app.services.bo_relationship_constants import ER_RELATION

    snapshot, f = relation_env(kind="Association")
    rt = f.relation_types["uses"]
    rt.key = ER_RELATION
    rt.source_type_key = rt.target_type_key = "DataObject"
    rt.attributes_schema = [
        {
            "key": "cardinality",
            "type": "single_select",
            "options": [{"key": key} for key in ("1:1", "1:n", "n:1", "n:m")],
        }
    ]
    for card in f.cards.values():
        card.type = "DataObject"
    return snapshot, replace(f, relation_types={rt.key: rt})


def test_er_reverse_existing_is_linked_without_creation_and_keeps_stored_axis():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import RelationFact, build_review
    from app.services.bo_relationship_constants import ER_RELATION

    snapshot, f = er_env()
    rid = UUID(int=8)
    f.relations[rid] = RelationFact(
        rid, ER_RELATION, UUID(int=22), CARD, {"cardinality": "1:n"}, {}
    )
    plan = build_review(
        snapshot,
        f,
        [SyncChoice(subject_id="r", action="link_existing", relation_type_key=ER_RELATION)],
    )
    (row,) = plan.relations
    assert (row.source_id, row.target_id, row.existing_id) == (UUID(int=22), CARD, rid)
    assert row.attributes == {"cardinality": "1:n"}
    assert plan.summary.creations == 0


def test_er_opposite_creates_group_once_and_invert_descriptive_cardinality():
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import build_review
    from app.services.bo_relationship_constants import ER_RELATION

    snapshot, f = er_env()
    xml = snapshot.to_xml().replace(
        "</ns0:relationships>",
        '<ns0:relationship identifier="r2" '
        'xsi:type="Association" source="target" target="e"/></ns0:relationships>',
    )
    xml = xml.replace(
        "</ns0:view>",
        '<ns0:connection identifier="c2" xsi:type="Relationship" '
        'relationshipRef="r2" source="nt" target="n"/></ns0:view>',
    )
    plan = build_review(
        parse_sync_snapshot(xml),
        f,
        [
            SyncChoice(
                subject_id="r",
                action="create_relation",
                relation_type_key=ER_RELATION,
                attributes={"cardinality": "1:n"},
            ),
            SyncChoice(
                subject_id="r2",
                action="create_relation",
                relation_type_key=ER_RELATION,
                attributes={"cardinality": "n:1"},
            ),
        ],
    )
    assert plan.issues == []
    assert plan.summary.creations == 1
    assert plan.relations[0].subject_ids == ("r", "r2")


def test_review_builds_existing_tuple_index_once_for_multiple_lines():
    from dataclasses import replace

    from app.services.archimate.sync_preview import build_review

    class CountedRelations(dict):
        scans = 0

        def values(self):
            self.scans += 1
            return super().values()

    snapshot, f = relation_env()
    xml = snapshot.to_xml().replace(
        "</ns0:relationships>",
        '<ns0:relationship identifier="r2" '
        'xsi:type="Serving" source="e" target="target"/></ns0:relationships>',
    )
    xml = xml.replace(
        "</ns0:view>",
        '<ns0:connection identifier="c2" xsi:type="Relationship" '
        'relationshipRef="r2" source="n" target="nt"/></ns0:view>',
    )
    relations = CountedRelations()
    build_review(parse_sync_snapshot(xml), replace(f, relations=relations), [])
    assert relations.scans == 1


@pytest.mark.parametrize("single_element", [True, False])
@pytest.mark.parametrize("action", ["link_existing", "remap_relationship"])
@pytest.mark.parametrize("reversed_mapping", [False, True])
def test_same_card_relation_retains_ordered_native_endpoints(
    single_element, action, reversed_mapping
):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env(reversed=reversed_mapping)
    xml = snapshot.to_xml().replace(str(UUID(int=22)), str(CARD))
    if single_element:
        xml = xml.replace('target="target"', 'target="e"').replace(
            'relationshipRef="r" source="n" target="nt"',
            'relationshipRef="r" source="n" target="n2"',
        )
    snapshot = parse_sync_snapshot(xml)
    rid = UUID(int=8)
    f.relations[rid] = RelationFact(rid, "uses", CARD, CARD, {}, {})
    if action == "remap_relationship":
        snapshot = parse_sync_snapshot(
            with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses"))
        )
    choice = SyncChoice(
        subject_id="r",
        action=action,
        relation_type_key="uses" if action == "link_existing" else None,
    )
    plan = build_review(snapshot, f, [choice])
    op = next(o for o in plan.operations if o.selected)
    expected = ("e", "e") if single_element else ("e", "target")
    assert op.blocked_reason is None
    assert (op.proposed["source"], op.proposed["target"]) == expected
    if action == "link_existing":
        assert plan.relations[0].existing_id == rid


@pytest.mark.parametrize("action", ["link_existing", "remap_relationship"])
def test_same_card_reversed_mapping_is_stable_after_applying_first_preview(action):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_exchange import SyncLink, with_sync_link
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env(reversed=True)
    snapshot = parse_sync_snapshot(snapshot.to_xml().replace(str(UUID(int=22)), str(CARD)))
    rid = UUID(int=8)
    f.relations[rid] = RelationFact(rid, "uses", CARD, CARD, {}, {})
    if action == "remap_relationship":
        snapshot = parse_sync_snapshot(
            with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses"))
        )
    first = build_review(
        snapshot,
        f,
        [
            SyncChoice(
                subject_id="r",
                action=action,
                relation_type_key="uses" if action == "link_existing" else None,
            )
        ],
    )
    operation = next(o for o in first.operations if o.selected)
    snapshot.relationships["r"].xml.set("source", operation.proposed["source"])
    snapshot.relationships["r"].xml.set("target", operation.proposed["target"])
    nodes = {"e": "n", "target": "nt"}
    snapshot.connections["c"].xml.set("source", nodes[operation.proposed["source"]])
    snapshot.connections["c"].xml.set("target", nodes[operation.proposed["target"]])
    applied = parse_sync_snapshot(with_sync_link(snapshot, "r", SyncLink("inventory", rid, "uses")))
    second = build_review(applied, f, [])
    assert not any(
        o.subject_id == "r" and o.action == "remap_relationship" for o in second.operations
    )


@pytest.mark.parametrize("reversed_mapping", [False, True])
def test_same_card_access_links_using_ordered_device_artifact_shapes(reversed_mapping):
    from app.schemas.archimate_sync import SyncChoice
    from app.services.archimate.sync_preview import RelationFact, build_review

    snapshot, f = relation_env(kind="Access", access="Read", reversed=reversed_mapping)
    snapshot = parse_sync_snapshot(snapshot.to_xml().replace(str(UUID(int=22)), str(CARD)))
    rid = UUID(int=8)
    f.relations[rid] = RelationFact(rid, "uses", CARD, CARD, {}, {})
    plan = build_review(
        snapshot, f, [SyncChoice(subject_id="r", action="link_existing", relation_type_key="uses")]
    )
    operation = next(o for o in plan.operations if o.selected)
    assert operation.blocked_reason is None
    assert (operation.proposed["source"], operation.proposed["target"]) == ("e", "target")
    assert operation.proposed["access_type"] == "Read"
    assert plan.relations[0].existing_id == rid
