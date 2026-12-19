"""Presentation allowlists never copy native names, metadata or source identities."""

from uuid import UUID
from xml.etree.ElementTree import SubElement

import pytest
from pydantic import ValidationError

from app.models.card import Card
from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.schemas.archimate_view import FilteredArchimateView
from app.services.archimate.exchange_properties import NS
from app.services.archimate.filtered_view import build_filtered_view
from app.services.archimate.sync_access import NativeReferences
from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
from app.services.card_read_scope import CardReadScope
from tests.api.test_diagrams_archimate_kind import linked_xml

A, B, R = (UUID(int=i) for i in (1, 2, 3))


def projection_fixture():
    xml = (
        linked_xml(A, B)
        .replace(
            "</model>",
            """
      <views><diagrams><view identifier="v" xsi:type="Diagram">
      <node identifier="a" xsi:type="Element" elementRef="e0" x="10" y="20" w="120" h="60">
        <style><fillColor r="12" g="34" b="56"/><lineColor r="2" g="3" b="4"/></style>
      </node>
      <node identifier="b" xsi:type="Element" elementRef="e1" x="200" y="40" w="120" h="60"/>
      <connection identifier="c" xsi:type="Relationship" relationshipRef="r" source="a" target="b">
        <bendpoint x="130" y="50"/><bendpoint x="160" y="60"/>
        <style><lineColor r="5" g="6" b="7"/></style>
      </connection></view></diagrams></views></model>""",
        )
        .replace(
            "<propertyDefinitions>",
            '<relationships><relationship identifier="r" xsi:type="Serving" '
            'source="e0" target="e1"><name>Untrusted label</name></relationship></relationships>'
            "<propertyDefinitions>",
        )
    )
    snapshot = parse_sync_snapshot(
        with_sync_link(parse_sync_snapshot(xml), "r", SyncLink("inventory", R, "serves"))
    )
    references = NativeReferences(
        {
            A: Card(id=A, type="Application", name="Current A"),
            B: Card(id=B, type="Application", name="Current B"),
        },
        {R: Relation(id=R, type="serves", source_id=A, target_id=B)},
    )
    rt = RelationType(
        key="serves", label="Approved serving", archimate_type="Serving", archimate_reversed=False
    )
    return snapshot, references, {"serves": rt}


def test_verified_projection_keeps_geometry_and_checked_style():
    snapshot, refs, types = projection_fixture()
    snapshot.appearance["views"] = {
        "v": {
            "nodes": {
                "a": {
                    "font": "Georgia",
                    "size": 28,
                    "color": [4, 5, 6],
                    "horizontal": "right",
                    "vertical": "bottom",
                    "localName": "Never disclose",
                }
            },
            "connections": {"c": {"dx": -20, "dy": 0, "orientation": "vertical"}},
        }
    }
    view = build_filtered_view(snapshot, refs, CardReadScope.everything(), types)
    assert [n.label for n in view.nodes] == ["Current A", "Current B"]
    assert view.nodes[0].fill == [12, 34, 56]
    assert view.nodes[0].border == [2, 3, 4]
    assert view.nodes[0].text.font == "Georgia"
    connection = view.connections[0]
    assert connection.label == "Approved serving" and connection.relationship_type == "Serving"
    assert connection.source_id == view.nodes[0].id and connection.target_id == view.nodes[1].id
    assert [(p.x, p.y) for p in connection.bendpoints] == [(130, 50), (160, 60)]
    assert connection.line_color == [5, 6, 7]
    assert (connection.label_dx, connection.label_dy, connection.label_orientation) == (
        -20,
        0,
        "vertical",
    )
    assert "Never disclose" not in view.model_dump_json()
    second = build_filtered_view(snapshot, refs, CardReadScope.everything(), types)
    assert {n.id for n in view.nodes}.isdisjoint(n.id for n in second.nodes)


def test_reversed_mapping_uses_verified_native_direction():
    snapshot, refs, types = projection_fixture()
    refs.relations[R].source_id, refs.relations[R].target_id = B, A
    types["serves"].archimate_reversed = True
    types["serves"].reverse_label = "Approved reverse"
    view = build_filtered_view(snapshot, refs, CardReadScope.everything(), types)
    assert len(view.connections) == 1
    assert view.connections[0].label == "Approved reverse"


@pytest.mark.parametrize(
    "kind,attributes,expected",
    [
        ("Association", {"isDirected": "true"}, {"is_directed": True}),
        ("Access", {}, {"access_type": "Write"}),
        ("Access", {"accessType": "Read"}, {"access_type": "Read"}),
    ],
)
def test_verified_native_flags_drive_only_permitted_markers(kind, attributes, expected):
    snapshot, refs, types = projection_fixture()
    native_xml = snapshot.relationships["r"].xml
    native_xml.set("{http://www.w3.org/2001/XMLSchema-instance}type", kind)
    native_xml.attrib.update(attributes)
    if kind == "Access":
        snapshot.elements["e1"].xml.set(
            "{http://www.w3.org/2001/XMLSchema-instance}type", "DataObject"
        )
    snapshot = parse_sync_snapshot(snapshot.to_xml())
    types["serves"].archimate_type = kind
    types["serves"].archimate_access = expected.get("access_type")
    if kind == "Access":
        types["serves"].archimate_reversed = True
        types["serves"].reverse_label = "Dormant reverse"
    projection = build_filtered_view(snapshot, refs, CardReadScope.everything(), types)
    assert len(projection.connections) == 1
    assert projection.connections[0].label == "Approved serving"
    connection = projection.connections[0].model_dump(exclude_none=True)
    assert all(connection[key] == value for key, value in expected.items())


@pytest.mark.parametrize(
    "invalid", ["missing", "wrong_actual_ends", "wrong_type", "unlinked", "wrong_occurrence"]
)
def test_unverified_connection_is_dropped(invalid):
    snapshot, refs, types = projection_fixture()
    if invalid == "missing":
        refs.relations.clear()
    elif invalid == "wrong_actual_ends":
        refs.relations[R].source_id = B
    elif invalid == "wrong_type":
        types["serves"].archimate_type = "Flow"
    elif invalid == "wrong_occurrence":
        snapshot.connections["c"].xml.set("target", "a")
    else:
        snapshot = parse_sync_snapshot(with_sync_link(snapshot, "r", None))
    assert build_filtered_view(snapshot, refs, CardReadScope.everything(), types).connections == []


@pytest.mark.parametrize(
    "payload", [{"svg": "<svg/>"}, {"xml": "<model/>"}, {"nodes": [{"id": "a", "properties": {}}]}]
)
def test_projection_schema_rejects_source_payload(payload):
    with pytest.raises(ValidationError):
        FilteredArchimateView.model_validate(payload)


def test_deep_projection_preserves_preorder_and_parent_ids():
    _, refs, types = projection_fixture()
    depth = 1200
    nested = "".join(
        f'<node identifier="nested-{index}" xsi:type="Element" elementRef="e0" '
        f'x="{index}" y="0" w="120" h="60">'
        for index in range(depth)
    )
    snapshot = parse_sync_snapshot(
        linked_xml(A, B).replace(
            "</model>",
            '<views><diagrams><view identifier="v" xsi:type="Diagram">'
            + nested
            + "</node>" * depth
            + '<node identifier="sibling" xsi:type="Element" elementRef="e1" '
            'x="-1" y="0" w="120" h="60"/>'
            "</view></diagrams></views></model>",
        )
    )
    projected = build_filtered_view(snapshot, refs, CardReadScope.everything(), types)
    assert [node.x for node in projected.nodes] == [*range(depth), -1]
    assert projected.nodes[0].parent_id is None
    assert projected.nodes[-1].parent_id is None
    assert [node.parent_id for node in projected.nodes[1:-1]] == [
        node.id for node in projected.nodes[:-2]
    ]


@pytest.mark.parametrize("blocked", ["hidden", "denied", "unlinked", "malformed"])
def test_projection_drops_unreadable_or_invalid_subtrees(blocked):
    snapshot, refs, types = projection_fixture()
    parent = snapshot.nodes["a"].xml
    scope = CardReadScope.everything()
    if blocked == "hidden":
        refs.cards.pop(A)
    elif blocked == "denied":
        refs.cards[A].type = "Private"
        scope = CardReadScope(
            role_key="restricted",
            wildcard=False,
            base_view=True,
            denied_types=frozenset({"Private"}),
            allowed_types=frozenset(),
            stakeholder_card_ids=frozenset(),
        )
    elif blocked == "unlinked":
        parent.set("elementRef", "unknown")
    else:
        parent.set("x", "invalid")
    SubElement(
        parent,
        f"{NS}node",
        {
            "identifier": "readable-child",
            "elementRef": "e1",
            "x": "1",
            "y": "0",
            "w": "120",
            "h": "60",
        },
    )
    projected = build_filtered_view(snapshot, refs, scope, types)
    assert [(node.label, node.x, node.parent_id) for node in projected.nodes] == [
        ("Current B", 200, None)
    ]
