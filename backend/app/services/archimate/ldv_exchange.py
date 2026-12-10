"""Write a reviewed dependency graph as a blank native Exchange 3.1 model."""

from math import floor
from uuid import UUID, uuid4
from xml.etree.ElementTree import Element, SubElement, tostring

from defusedxml.ElementTree import fromstring

from app.schemas.archimate_ldv import LdvCreationCard, LdvCreationRelation
from app.services.archimate.archi_native_import import EXCHANGE_NS, XSI_URI

CARD_PROPERTY = "propid-turboea-cardId"


def _pixel(value: float) -> str:
    """Exchange geometry is integral; match the native editor's Math.round."""
    return str(floor(value + 0.5))


def build_ldv_exchange(
    name: str, cards: list[LdvCreationCard], relations: list[LdvCreationRelation]
) -> str:
    model = Element(
        "model",
        {
            "identifier": f"id-{uuid4()}",
            "xmlns": EXCHANGE_NS,
            "xmlns:xsi": XSI_URI,
            "xsi:schemaLocation": f"{EXCHANGE_NS} http://www.opengroup.org/xsd/archimate/3.1/archimate3_Diagram.xsd",
        },
    )
    SubElement(model, "name").text = name
    elements = SubElement(model, "elements")
    included = [relation for relation in relations if relation.decision == "include"]
    relationships = SubElement(model, "relationships") if included else None
    definitions = SubElement(model, "propertyDefinitions")
    definition = SubElement(
        definitions, "propertyDefinition", identifier=CARD_PROPERTY, type="string"
    )
    SubElement(definition, "name").text = "turboea:cardId"
    diagrams = SubElement(SubElement(model, "views"), "diagrams")
    view = SubElement(diagrams, "view", {"identifier": "id-view", "xsi:type": "Diagram"})
    SubElement(view, "name").text = name

    indexes = {}
    for i, card in enumerate(cards):
        if card.decision == "exclude":
            continue
        if card.element_type is None:
            raise ValueError("Included card needs a reviewed shape")
        indexes[card.id] = i
        element_id = f"id-element-{i}"
        el = SubElement(
            elements, "element", {"identifier": element_id, "xsi:type": card.element_type}
        )
        SubElement(el, "name").text = card.label
        prop = SubElement(
            SubElement(el, "properties"), "property", propertyDefinitionRef=CARD_PROPERTY
        )
        SubElement(prop, "value").text = str(card.id)
        bounds = card.bounds
        SubElement(
            view,
            "node",
            {
                "identifier": f"id-node-{i}",
                "xsi:type": "Element",
                "elementRef": element_id,
                "x": _pixel(bounds.x),
                "y": _pixel(bounds.y),
                "w": _pixel(bounds.width),
                "h": _pixel(bounds.height),
            },
        )

    for i, row in enumerate(included):
        if (
            relationships is None
            or row.native_source is None
            or row.native_target is None
            or row.relationship_type is None
        ):
            raise ValueError("Included relation needs reviewed endpoints and type")
        source, target = indexes[row.native_source], indexes[row.native_target]
        rel_id = f"id-relation-{i}"
        relation = SubElement(
            relationships,
            "relationship",
            {
                "identifier": rel_id,
                "xsi:type": row.relationship_type,
                "source": f"id-element-{source}",
                "target": f"id-element-{target}",
            },
        )
        if row.access_type is not None:
            relation.set("accessType", row.access_type)
        connection = SubElement(
            view,
            "connection",
            {
                "identifier": f"id-connection-{i}",
                "xsi:type": "Relationship",
                "relationshipRef": rel_id,
                "source": f"id-node-{source}",
                "target": f"id-node-{target}",
            },
        )
        for point in row.bendpoints:
            SubElement(connection, "bendpoint", x=_pixel(point.x), y=_pixel(point.y))

    return tostring(model, encoding="unicode", xml_declaration=True)


def linked_ldv_card_ids(xml: str) -> list[UUID]:
    """Read the inventory links from the accepted LDV document."""
    root = fromstring(xml, forbid_dtd=True)
    path = (
        "./a:elements/a:element/a:properties/"
        f"a:property[@propertyDefinitionRef='{CARD_PROPERTY}']/a:value"
    )
    return [UUID(value.text) for value in root.findall(path, {"a": EXCHANGE_NS})]
