"""Per-occurrence appearance parsing uses closed, bounded JSON."""

import json

import pytest

from app.services.archimate.validate import validate_exchange
from tests.services.test_archimate_sync_exchange import MULTIVIEW


def appearance_xml(value):
    from xml.sax.saxutils import escape

    xml = MULTIVIEW.read_text(encoding="utf-8")
    return xml.replace(
        "</model>",
        '<propertyDefinitions><propertyDefinition identifier="propid-turboea-viewAppearance" '
        'type="string"><name>turboea:viewAppearance</name></propertyDefinition>'
        "</propertyDefinitions><properties><property "
        'propertyDefinitionRef="propid-turboea-viewAppearance"><value>'
        + escape(value)
        + "</value></property></properties></model>",
    )


def test_selected_local_name_preserves_shared_name_and_other_view():
    from app.services.archimate.sync_exchange import parse_sync_snapshot, with_local_name

    snapshot = parse_sync_snapshot(MULTIVIEW.read_text(encoding="utf-8"))
    updated = parse_sync_snapshot(with_local_name(snapshot, "id-multi-v1", "id-multi-n1", "New"))
    assert updated.appearance["views"]["id-multi-v1"]["nodes"]["id-multi-n1"] == {
        "localName": "New"
    }
    assert updated.elements["id-multi-actor"].name == "Customer"
    assert "id-multi-v2" not in updated.appearance["views"]
    cleared = with_local_name(updated, "id-multi-v1", "id-multi-n1", "Customer")
    assert "propid-turboea-viewAppearance" not in cleared
    assert snapshot.appearance == {"v": 1, "views": {}}


def test_appearance_fixture_round_trip():
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    payload = {
        "v": 1,
        "views": {
            "id-multi-v1": {
                "nodes": {
                    "id-multi-n1": {
                        "font": "Arial",
                        "size": 26,
                        "color": [21, 68, 110],
                        "horizontal": "left",
                        "vertical": "middle",
                        "localName": "Billing <Cloud>",
                    }
                },
                "connections": {"id-multi-c1": {"dx": -80, "dy": 62, "orientation": "vertical"}},
            }
        },
    }
    xml = appearance_xml(json.dumps(payload))
    snapshot = parse_sync_snapshot(xml)
    assert snapshot.appearance == payload
    assert parse_sync_snapshot(snapshot.to_xml()).appearance == payload


def test_appearance_preserves_two_connection_occurrences_and_style_colors():
    from app.services.archimate.sync_exchange import parse_sync_snapshot, with_local_name

    payload = {
        "v": 1,
        "views": {
            "id-multi-v1": {
                "nodes": {"id-multi-n1": {"size": 48, "localName": "First"}},
                "connections": {"id-multi-c1": {"dx": 100000, "dy": -100000}},
            },
            "id-multi-v2": {
                "nodes": {"id-multi-n3": {"font": "Georgia"}},
                "connections": {"c2": {"orientation": "vertical"}},
            },
        },
    }
    xml = (
        appearance_xml(json.dumps(payload))
        .replace(
            '<name xml:lang="en">Second</name>',
            '<name xml:lang="en">Second</name>'
            '<node identifier="n4" xsi:type="Element" elementRef="id-multi-process"/>'
            '<connection identifier="c2" relationshipRef="id-multi-r1" '
            'source="id-multi-n3" target="n4"/>',
        )
        .replace(
            'target="id-multi-n2"/>',
            'target="id-multi-n2"><style><lineColor r="4" g="5" b="6"/></style></connection>',
        )
        .replace(
            'x="10" y="10" w="120" h="55"/>',
            'x="10" y="10" w="120" h="55"><style><fillColor r="1" g="2" b="3"/>'
            '<lineColor r="7" g="8" b="9"/></style></node>',
        )
    )
    snapshot = parse_sync_snapshot(xml)
    updated = parse_sync_snapshot(
        with_local_name(snapshot, "id-multi-v1", "id-multi-n1", "Revised")
    )
    assert updated.appearance["views"]["id-multi-v2"] == payload["views"]["id-multi-v2"]
    assert (
        updated.appearance["views"]["id-multi-v1"]["connections"]
        == payload["views"]["id-multi-v1"]["connections"]
    )
    ns = "{http://www.opengroup.org/xsd/archimate/3.0/}"
    assert updated.connections["id-multi-c1"].xml.find(f"{ns}style/{ns}lineColor").attrib == {
        "r": "4",
        "g": "5",
        "b": "6",
    }
    assert updated.nodes["id-multi-n1"].xml.find(f"{ns}style/{ns}fillColor").attrib == {
        "r": "1",
        "g": "2",
        "b": "3",
    }


def test_label_appearance_preserves_plain_note_and_rejects_local_name():
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    payload = {
        "v": 1,
        "views": {
            "id-multi-v1": {
                "nodes": {
                    "custom": {
                        "border": [0, 0, 0],
                        "fill": [255, 255, 255],
                        "font": "Courier New",
                        "size": 8,
                    }
                }
            }
        },
    }
    xml = appearance_xml(json.dumps(payload)).replace(
        '<name xml:lang="en">First</name>',
        '<name xml:lang="en">First</name><node identifier="custom" xsi:type="Label">'
        '<label>Custom</label></node><node identifier="note" xsi:type="Label">'
        "<label>Plain note</label></node>",
    )
    snapshot = parse_sync_snapshot(xml)
    assert snapshot.appearance == payload
    assert snapshot.nodes["custom"].subject_id is None
    assert "note" not in snapshot.appearance["views"]["id-multi-v1"]["nodes"]
    assert parse_sync_snapshot(snapshot.to_xml()).appearance == payload
    assert "invalid_view_appearance" in {
        issue.code
        for issue in validate_exchange(xml.replace('"size": 8', '"size": 8, "localName":"Wrong"'))
    }


@pytest.mark.parametrize(
    "entry",
    [
        {"local_name": "Wrong"},
        {"localName": "Forbidden\x01"},
        {"localName": "\ud800"},
        {"font": None},
        {"size": 8.5},
        {"size": True},
        {"vertical": "center"},
        {"horizontal": "middle"},
    ],
)
def test_invalid_node_fields_are_rejected(entry):
    payload = {"v": 1, "views": {"id-multi-v1": {"nodes": {"id-multi-n1": entry}}}}
    assert "invalid_view_appearance" in {
        issue.code for issue in validate_exchange(appearance_xml(json.dumps(payload)))
    }


@pytest.mark.parametrize(
    "payload",
    [
        '{"v":1,"v":1,"views":{}}',
        '{"v":1,"views":{},"css":"evil"}',
        '{"v":2,"views":{}}',
        '{"v":true,"views":{}}',
        '{"v":1,"views":{"ghost":{}}}',
        '{"v":1,"views":{"id-multi-v2":{"nodes":{"id-multi-n1":{}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"nodes":{"id-multi-n1":{"font":"url(evil)"}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"nodes":{"id-multi-n1":{"color":[true,0,0]}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"nodes":{"id-multi-n1":{"color":[256,0,0]}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"nodes":{"id-multi-n1":{"border":[0,0,0]}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"nodes":{"id-multi-n1":{"size":7}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"connections":{"id-multi-c1":{"dx":100001}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"connections":{"id-multi-c1":{"dy":NaN}}}}}',
        '{"v":1,"views":{"id-multi-v1":{"connections":{"id-multi-c1":{"localName":"bad"}}}}}',
    ],
)
def test_invalid_appearance_is_rejected_before_persistence(payload):
    assert "invalid_view_appearance" in {
        issue.code for issue in validate_exchange(appearance_xml(payload))
    }


@pytest.mark.parametrize("kind", ["container", "unreferenced-connection"])
def test_appearance_cannot_target_occurrences_discarded_by_reader(kind):
    if kind == "container":
        payload = {"v": 1, "views": {"id-multi-v1": {"nodes": {"unsupported": {"font": "Arial"}}}}}
        occurrence = '<node identifier="unsupported" xsi:type="Container"/>'
    else:
        payload = {"v": 1, "views": {"id-multi-v1": {"connections": {"unsupported": {"dx": 10}}}}}
        occurrence = (
            '<connection identifier="unsupported" source="id-multi-n1" target="id-multi-n2"/>'
        )
    xml = appearance_xml(json.dumps(payload)).replace(
        '<name xml:lang="en">First</name>',
        '<name xml:lang="en">First</name>' + occurrence,
    )
    assert "invalid_view_appearance" in {issue.code for issue in validate_exchange(xml)}


def test_appearance_rejects_duplicate_model_properties_containers():
    payload = {"v": 1, "views": {"id-multi-v1": {"nodes": {"id-multi-n1": {"size": 12}}}}}
    xml = appearance_xml(json.dumps(payload)).replace(
        '<properties><property propertyDefinitionRef="propid-turboea-viewAppearance">',
        '<properties><property propertyDefinitionRef="unrelated"><value>Keep</value>'
        "</property></properties><properties>"
        '<property propertyDefinitionRef="propid-turboea-viewAppearance">',
    )
    assert "duplicate_properties" in {issue.code for issue in validate_exchange(xml)}


@pytest.mark.parametrize(
    "view,group,identifier,style,message",
    [
        ("ghost", "nodes", "id-multi-n1", {"size": 12}, "Appearance references an unknown view"),
        (
            "id-multi-v2",
            "nodes",
            "id-multi-n1",
            {"size": 12},
            "Appearance references an unknown occurrence",
        ),
        (
            "id-multi-v2",
            "connections",
            "id-multi-c1",
            {"dx": 10.0},
            "Appearance references an unknown connection",
        ),
        (
            "id-multi-v1",
            "nodes",
            "id-multi-n1",
            {"fill": [0, 0, 0]},
            "Only Label occurrences accept appearance fill and border",
        ),
        (
            "id-multi-v1",
            "nodes",
            "note",
            {"localName": "Renamed"},
            "Only element occurrences accept local names",
        ),
    ],
)
def test_appearance_reader_reports_precise_occurrence_scope_failure(
    view,
    group,
    identifier,
    style,
    message,
):
    from defusedxml import ElementTree

    from app.services.archimate.appearance import read_appearance

    payload = {"v": 1, "views": {view: {group: {identifier: style}}}}
    xml = appearance_xml(json.dumps(payload)).replace(
        '<name xml:lang="en">First</name>',
        '<name xml:lang="en">First</name>'
        '<node identifier="note" xsi:type="Label"><label>Note</label></node>',
    )
    with pytest.raises(ValueError) as exc:
        read_appearance(ElementTree.fromstring(xml))
    assert str(exc.value) == message


@pytest.mark.parametrize(
    "payload,message",
    [
        ('{"v":1,"views":{},"v":1}', "Duplicate appearance key"),
        (
            '{"v":1,"views":{"id-multi-v1":{"connections":{"id-multi-c1":{"dx":NaN}}}}}',
            "Non-finite appearance number",
        ),
    ],
)
def test_appearance_reader_explains_invalid_json(payload, message):
    from defusedxml import ElementTree

    from app.services.archimate.appearance import read_appearance

    with pytest.raises(ValueError) as exc:
        read_appearance(ElementTree.fromstring(appearance_xml(payload)))
    assert str(exc.value) == message
