"""The native LDV snapshot round-trips its semantics, links and layout."""

from uuid import uuid4

from defusedxml.ElementTree import fromstring

from app.schemas.archimate_ldv import LdvCreationCard, LdvCreationRelation
from app.services.archimate.ldv_exchange import build_ldv_exchange, linked_ldv_card_ids
from app.services.archimate.validate import validate_exchange


def test_snapshot_preserves_reviewed_layout_and_parallel_relationships():
    def card(label, kind, x):
        return LdvCreationCard.model_validate(
            {
                "id": uuid4(),
                "label": label,
                "element_type": kind,
                "decision": "auto",
                "bounds": {"x": x, "y": -12.5, "width": 120, "height": 55},
            }
        )

    client = card("A&B <app>", "ApplicationComponent", 12.5)
    data = card("Order", "DataObject", 200)
    dropped = data.model_copy(update={"id": uuid4(), "decision": "exclude", "element_type": None})
    read = LdvCreationRelation.model_validate(
        {
            "id": uuid4(),
            "source": data.id,
            "target": client.id,
            "native_source": client.id,
            "native_target": data.id,
            "relationship_type": "Access",
            "access_type": "Read",
            "decision": "include",
            "reason": None,
            "acknowledged": False,
            "bendpoints": [{"x": 180, "y": -8}, {"x": 190, "y": 2}],
        }
    )
    write = read.model_copy(update={"id": uuid4(), "access_type": "Write"})
    skipped = read.model_copy(update={"id": uuid4(), "decision": "exclude"})
    xml = build_ldv_exchange("Review & edit", [client, dropped, data], [read, skipped, write])
    assert validate_exchange(xml) == []
    assert linked_ldv_card_ids(xml) == [client.id, data.id]
    root = fromstring(xml)
    assert root.findtext("{*}name") == "Review & edit"
    elements = root.findall(".//{*}element")
    assert [el.findtext("{*}name") for el in elements] == ["A&B <app>", "Order"]
    view = root.find(".//{*}view")
    nodes = view.findall("{*}node")
    assert [node.get("elementRef") for node in nodes] == [el.get("identifier") for el in elements]
    assert [nodes[0].get(k) for k in ("x", "y", "w", "h")] == ["13", "-12", "120", "55"]
    definition = root.find(".//{*}propertyDefinition")
    assert definition.findtext("{*}name") == "turboea:cardId"
    assert definition.get("type") == "string"
    assert {el.find(".//{*}property").get("propertyDefinitionRef") for el in elements} == {
        definition.get("identifier")
    }
    rels = root.findall(".//{*}relationship")
    assert [r.get("accessType") for r in rels] == ["Read", "Write"]
    connections = view.findall("{*}connection")
    assert [c.get("relationshipRef") for c in connections] == [r.get("identifier") for r in rels]
    for r, c in zip(rels, connections, strict=True):
        assert [r.get("source"), r.get("target")] == [el.get("identifier") for el in elements]
        assert [c.get("source"), c.get("target")] == [node.get("identifier") for node in nodes]
        assert [p.attrib for p in c.findall("{*}bendpoint")] == [
            {"x": "180", "y": "-8"},
            {"x": "190", "y": "2"},
        ]
