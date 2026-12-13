"""Complete-model indexes and relationship link wire contracts."""

from pathlib import Path
from uuid import UUID

import pytest
from fastapi import HTTPException

MULTIVIEW = (
    Path(__file__).resolve().parents[3]
    / "frontend/src/features/archimate/exchange/fixtures/multiview.xml"
)
CARD = "12345678-1234-1234-1234-123456789abc"
RELATION = "abcdef01-1234-1234-1234-123456789abc"


def test_misplaced_card_property_is_rejected_by_validator_and_snapshot():
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.archimate.validate import validate_exchange

    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</model>",
        '<properties><property propertyDefinitionRef="propid-turboea-cardId">'
        f"<value>{CARD}</value></property></properties></model>",
    )
    assert "invalid_card_property" in {issue.code for issue in validate_exchange(xml)}
    with pytest.raises(ValueError):
        parse_sync_snapshot(xml)


@pytest.mark.parametrize(
    "value_xml",
    [
        f"<value>{CARD}</value><value>{RELATION}</value>",
        f"<value>{CARD}<payload>{RELATION}</payload></value>",
        "",
    ],
)
def test_undrawn_card_property_rejects_ambiguous_value_payload(value_xml):
    from app.services.archimate.sync_exchange import parse_sync_snapshot
    from app.services.archimate.validate import validate_exchange

    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</elements>",
        '<element identifier="undrawn" xsi:type="BusinessActor"><properties>'
        '<property propertyDefinitionRef="propid-turboea-cardId">'
        f"{value_xml}</property></properties></element></elements>",
    )
    assert "invalid_card_property" in {issue.code for issue in validate_exchange(xml)}
    with pytest.raises(ValueError):
        parse_sync_snapshot(xml)
    valid = (
        xml.replace(value_xml, f"<value>{CARD}</value>")
        if value_xml
        else xml.replace(
            'propertyDefinitionRef="propid-turboea-cardId">',
            f'propertyDefinitionRef="propid-turboea-cardId"><value>{CARD}</value>',
        )
    )
    assert validate_exchange(valid) == []
    snapshot = parse_sync_snapshot(valid)
    assert snapshot.card_ids == {UUID(CARD)}
    assert "undrawn" not in snapshot.first_view_element_ids


def test_duplicate_properties_containers_cannot_hide_sync_intent():
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from app.services.archimate.validate import validate_exchange

    linked = with_sync_link(
        parse_sync_snapshot(MULTIVIEW.read_text(encoding="utf-8")),
        "id-multi-r1",
        SyncLink("diagram-only"),
    )
    xml = linked.replace(
        "<ns0:properties>",
        '<ns0:properties><ns0:property propertyDefinitionRef="unrelated">'
        "<ns0:value>Keep</ns0:value></ns0:property></ns0:properties><ns0:properties>",
        1,
    )
    assert "duplicate_properties" in {issue.code for issue in validate_exchange(xml)}
    with pytest.raises(ValueError):
        parse_sync_snapshot(xml)


def test_sync_link_round_trip():
    from app.services.archimate.sync_exchange import (
        SyncLink,
        parse_sync_snapshot,
        with_sync_link,
    )

    xml = MULTIVIEW.read_text(encoding="utf-8")
    snapshot = parse_sync_snapshot(xml)
    assert snapshot.relationships["id-multi-r1"].sync_link is None
    link = SyncLink(intent="inventory", relation_id=UUID(RELATION), relation_type="assigns")
    linked = parse_sync_snapshot(with_sync_link(snapshot, "id-multi-r1", link))
    assert linked.relationships["id-multi-r1"].sync_link == link
    assert linked.inventory_relation_ids == {UUID(RELATION)}
    assert set(linked.views) == {"id-multi-v1", "id-multi-v2"}
    only = parse_sync_snapshot(with_sync_link(linked, "id-multi-r1", SyncLink("diagram-only")))
    assert only.relationships["id-multi-r1"].sync_link == SyncLink("diagram-only")
    assert only.inventory_relation_ids == set()
    cleared = parse_sync_snapshot(with_sync_link(only, "id-multi-r1", None))
    assert cleared.relationships["id-multi-r1"].sync_link is None
    assert snapshot.relationships["id-multi-r1"].sync_link is None


def test_undrawn_and_other_view_subjects_are_indexed_without_becoming_proposals():
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</elements>",
        '<element identifier="undrawn" xsi:type="BusinessActor"><name>Hidden</name>'
        '<properties><property propertyDefinitionRef="propid-turboea-cardId">'
        f"<value>{CARD}</value></property></properties></element></elements>",
    )
    snapshot = parse_sync_snapshot(xml)
    assert snapshot.card_ids == {UUID(CARD)}
    assert snapshot.elements["undrawn"].card_id == UUID(CARD)
    assert "undrawn" not in snapshot.first_view_element_ids
    assert snapshot.other_view_element_ids == {"id-multi-actor"}
    assert snapshot.first_view_relationship_ids == {"id-multi-r1"}
    assert snapshot.nodes["id-multi-n3"].view_id == "id-multi-v2"


@pytest.mark.parametrize("count,denied", [(1000, False), (1001, True)])
def test_distinct_card_limit_is_sync_only(count, denied):
    from app.services.archimate.sync_exchange import check_sync_limits, parse_sync_snapshot

    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</elements>",
        "".join(
            f'<element identifier="e{i}" xsi:type="BusinessActor"><properties>'
            '<property propertyDefinitionRef="propid-turboea-cardId">'
            f"<value>{UUID(int=i + 1)}</value></property></properties></element>"
            for i in range(count)
        )
        + "</elements>",
    )
    snapshot = parse_sync_snapshot(xml)
    assert len(snapshot.card_ids) == count
    if denied:
        with pytest.raises(HTTPException) as exc:
            check_sync_limits(snapshot)
        assert exc.value.status_code == 422
        assert exc.value.detail["code"] == "sync_limit_exceeded"
    else:
        check_sync_limits(snapshot)


@pytest.mark.parametrize("count,denied", [(3000, False), (3001, True)])
def test_relationship_limit_is_sync_only(count, denied):
    from app.services.archimate.sync_exchange import check_sync_limits, parse_sync_snapshot

    xml = MULTIVIEW.read_text(encoding="utf-8").replace(
        "</relationships>",
        "".join(
            f'<relationship identifier="r{i}" xsi:type="Association" '
            'source="id-multi-actor" target="id-multi-process"/>'
            for i in range(count - 1)
        )
        + "</relationships>",
    )
    snapshot = parse_sync_snapshot(xml)
    assert len(snapshot.relationships) == count
    if denied:
        with pytest.raises(HTTPException) as exc:
            check_sync_limits(snapshot)
        assert exc.value.status_code == 422
    else:
        check_sync_limits(snapshot)


@pytest.mark.parametrize(
    "values",
    [
        {"relationId": RELATION},
        {"syncIntent": "inventory"},
        {"syncIntent": "unknown"},
        {"syncIntent": "diagram-only", "relationId": RELATION},
        {"syncIntent": "inventory", "relationId": RELATION.upper(), "relationType": "assigns"},
        {"syncIntent": "inventory", "relationId": RELATION, "relationType": ""},
    ],
)
def test_invalid_sync_link_rejected(values):
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    xml = (
        MULTIVIEW.read_text(encoding="utf-8")
        .replace(
            "</model>",
            "<propertyDefinitions>"
            + "".join(
                f'<propertyDefinition identifier="propid-turboea-{key}" type="string">'
                f"<name>turboea:{key}</name></propertyDefinition>"
                for key in ("relationId", "relationType", "syncIntent")
            )
            + "</propertyDefinitions></model>",
        )
        .replace(
            'target="id-multi-process"/>',
            'target="id-multi-process"><properties>'
            + "".join(
                f'<property propertyDefinitionRef="propid-turboea-{key}">'
                f"<value>{value}</value></property>"
                for key, value in values.items()
            )
            + "</properties></relationship>",
            1,
        )
    )
    with pytest.raises(ValueError):
        parse_sync_snapshot(xml)


def test_native_relationship_semantics_and_localized_names_are_retained():
    from app.services.archimate.sync_exchange import parse_sync_snapshot

    xml = (
        MULTIVIEW.read_text(encoding="utf-8")
        .replace(
            'xsi:type="Assignment"',
            'xsi:type="Association" isDirected="true"',
        )
        .replace(
            '<name xml:lang="en">Customer</name>',
            '<name xml:lang="it">Cliente</name><name xml:lang="en">Customer</name>',
        )
        .replace(
            "</relationships>",
            '<relationship identifier="influence" xsi:type="Influence" '
            'source="goal" target="goal" modifier="++"/></relationships>',
        )
        .replace("</elements>", '<element identifier="goal" xsi:type="Goal"/></elements>')
    )
    snapshot = parse_sync_snapshot(xml)
    assert snapshot.elements["id-multi-actor"].name == "Customer"
    assert snapshot.relationships["id-multi-r1"].is_directed is True
    assert snapshot.relationships["influence"].influence_modifier == "++"


def test_duplicate_values_definitions_and_spoofed_names_are_rejected():
    from app.services.archimate.sync_exchange import SyncLink, parse_sync_snapshot, with_sync_link
    from app.services.archimate.validate import validate_exchange

    snapshot = parse_sync_snapshot(MULTIVIEW.read_text(encoding="utf-8"))
    linked = with_sync_link(
        snapshot, "id-multi-r1", SyncLink("inventory", UUID(RELATION), "assigns")
    )
    root = parse_sync_snapshot(linked).root
    ns = "{http://www.opengroup.org/xsd/archimate/3.0/}"
    from copy import deepcopy
    from xml.etree.ElementTree import tostring

    definitions = root.find(f"{ns}propertyDefinitions")
    definitions.append(deepcopy(definitions[0]))
    assert any(
        issue.code == "invalid_sync_property"
        for issue in validate_exchange(tostring(root, encoding="unicode"))
    )
    root = parse_sync_snapshot(linked).root
    props = root.find(f"{ns}relationships/{ns}relationship/{ns}properties")
    props.append(deepcopy(props[0]))
    assert any(
        issue.code == "invalid_sync_property"
        for issue in validate_exchange(tostring(root, encoding="unicode"))
    )
    assert any(
        issue.code == "invalid_sync_property"
        for issue in validate_exchange(
            linked.replace('identifier="propid-turboea-relationId"', 'identifier="foreign"')
        )
    )
