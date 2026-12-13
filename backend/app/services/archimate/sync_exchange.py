"""Validated complete-artifact indexes and explicit native Exchange edits.

Inventory references are untrusted claims. Callers must authorize every reference,
including undrawn definitions, before exposing or persisting an artifact.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass
from typing import Literal
from uuid import UUID
from xml.etree.ElementTree import Element, tostring

from defusedxml.ElementTree import fromstring
from fastapi import HTTPException

from app.services.archimate.appearance import (
    Appearance,
    NodeAppearance,
    ViewAppearance,
    appearance_dict,
    read_appearance,
)
from app.services.archimate.exchange_properties import (
    CARD_ID_DEFINITION,
    NS,
    RELATION_ID_DEFINITION,
    RELATION_TYPE_DEFINITION,
    SYNC_DEFINITIONS,
    SYNC_INTENT_DEFINITION,
    VIEW_APPEARANCE_DEFINITION,
    XSI,
    ensure_definition,
    localized_text,
    property_values,
    replace_properties,
    reserved_property_errors,
)

MAX_SYNC_CARDS = 1000
MAX_SYNC_RELATIONSHIPS = 3000
MAX_REWRITE_DEPTH = 256


@dataclass(frozen=True)
class SyncLink:
    intent: Literal["inventory", "diagram-only"]
    relation_id: UUID | None = None
    relation_type: str | None = None

    def __post_init__(self) -> None:
        if (
            self.intent == "diagram-only"
            and self.relation_id is None
            and self.relation_type is None
        ):
            return
        if (
            self.intent != "inventory"
            or not isinstance(self.relation_id, UUID)
            or not isinstance(self.relation_type, str)
            or not self.relation_type.strip()
        ):
            raise ValueError("Invalid Sync linkage")


@dataclass(frozen=True)
class NativeElement:
    id: str
    type: str
    name: str
    card_id: UUID | None
    card_reference: str | None
    xml: Element


@dataclass(frozen=True)
class NativeRelationship:
    id: str
    type: str
    source: str
    target: str
    name: str
    access_type: str | None
    is_directed: bool | None
    influence_modifier: str | None
    sync_link: SyncLink | None
    xml: Element

    @property
    def relation_id(self) -> UUID | None:
        return self.sync_link.relation_id if self.sync_link else None

    @property
    def relation_type(self) -> str | None:
        return self.sync_link.relation_type if self.sync_link else None


@dataclass(frozen=True)
class NativeOccurrence:
    id: str
    view_id: str
    subject_id: str | None
    xml: Element


@dataclass(frozen=True)
class SyncSnapshot:
    root: Element
    elements: dict[str, NativeElement]
    relationships: dict[str, NativeRelationship]
    views: dict[str, Element]
    nodes: dict[str, NativeOccurrence]
    connections: dict[str, NativeOccurrence]
    first_view_id: str | None
    first_view_element_ids: frozenset[str]
    first_view_relationship_ids: frozenset[str]
    other_view_element_ids: frozenset[str]
    other_view_relationship_ids: frozenset[str]
    card_ids: frozenset[UUID]
    invalid_card_references: frozenset[str]
    inventory_relation_ids: frozenset[UUID]
    appearance: dict

    def to_xml(self) -> str:
        check_rewrite_depth(self.root)
        return tostring(self.root, encoding="unicode")


def read_sync_link(relationship: Element) -> SyncLink | None:
    values = {ref: property_values(relationship, ref) for ref in SYNC_DEFINITIONS}
    if not any(values.values()):
        return None
    if any(len(value) > 1 for value in values.values()):
        raise ValueError("Duplicate Sync property")
    props = {key: value[0] for key, value in values.items() if value}
    if props == {SYNC_INTENT_DEFINITION: "diagram-only"}:
        return SyncLink("diagram-only")
    if set(props) != set(SYNC_DEFINITIONS) or props[SYNC_INTENT_DEFINITION] != "inventory":
        raise ValueError("Incomplete Sync inventory link")
    relation_id = UUID(props[RELATION_ID_DEFINITION])
    if str(relation_id) != props[RELATION_ID_DEFINITION]:
        raise ValueError("Sync relation UUID must be canonical")
    return SyncLink("inventory", relation_id, props[RELATION_TYPE_DEFINITION])


def sync_property_errors(root: Element) -> Iterator[str]:
    relationships = root.findall(f"{NS}relationships/{NS}relationship")
    yield from reserved_property_errors(root, SYNC_DEFINITIONS, relationships)
    for relationship in relationships:
        try:
            read_sync_link(relationship)
        except ValueError:
            yield "Malformed Sync linkage"


def _card_reference(element: Element) -> str | None:
    values = property_values(element, CARD_ID_DEFINITION)
    if len(values) > 1:
        raise ValueError("Duplicate card reference")
    return values[0] if values else None


def _card_uuid(value: str | None) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


def parse_sync_snapshot(xml: str) -> SyncSnapshot:
    # Local import keeps the validator's reserved-property checks reusable here.
    from app.services.archimate.validate import validate_exchange

    issues = validate_exchange(xml)
    if issues:
        raise ValueError(f"Invalid Exchange XML: {issues[0].code}")
    root = fromstring(xml, forbid_dtd=True)
    elements = {}
    for element in root.findall(f"{NS}elements/{NS}element"):
        ident = element.get("identifier", "")
        reference = _card_reference(element)
        elements[ident] = NativeElement(
            ident,
            element.get(XSI, ""),
            localized_text(element, "name"),
            _card_uuid(reference),
            reference,
            element,
        )
    relationships = {}
    for relationship in root.findall(f"{NS}relationships/{NS}relationship"):
        ident = relationship.get("identifier", "")
        directed = relationship.get("isDirected")
        relationships[ident] = NativeRelationship(
            ident,
            relationship.get(XSI, ""),
            relationship.get("source", ""),
            relationship.get("target", ""),
            localized_text(relationship, "name"),
            relationship.get("accessType"),
            None if directed is None else directed in {"true", "1"},
            relationship.get("modifier"),
            read_sync_link(relationship),
            relationship,
        )
    views = {
        view.get("identifier", ""): view
        for view in root.findall(f"{NS}views/{NS}diagrams/{NS}view")
    }
    nodes = _occurrences(views, "node", "elementRef")
    connections = _occurrences(views, "connection", "relationshipRef")
    first = next(iter(views), None)
    return SyncSnapshot(
        root,
        elements,
        relationships,
        views,
        nodes,
        connections,
        first,
        _subjects(nodes, first, True),
        _subjects(connections, first, True),
        _subjects(nodes, first, False),
        _subjects(connections, first, False),
        frozenset(item.card_id for item in elements.values() if item.card_id is not None),
        frozenset(
            item.card_reference
            for item in elements.values()
            if item.card_reference is not None and item.card_id is None
        ),
        frozenset(
            item.relation_id for item in relationships.values() if item.relation_id is not None
        ),
        appearance_dict(read_appearance(root)),
    )


def _occurrences(views: dict[str, Element], tag: str, ref: str) -> dict[str, NativeOccurrence]:
    return {
        item.get("identifier", ""): NativeOccurrence(
            item.get("identifier", ""), view_id, item.get(ref), item
        )
        for view_id, view in views.items()
        for item in view.iter(f"{NS}{tag}")
    }


def _subjects(
    items: dict[str, NativeOccurrence], first: str | None, selected: bool
) -> frozenset[str]:
    return frozenset(
        item.subject_id
        for item in items.values()
        if item.subject_id is not None and (item.view_id == first) == selected
    )


def check_rewrite_depth(root: Element) -> None:
    """Keep recursive XML copying and serialization away from the recursion limit."""
    pending = [(root, 1)]
    while pending:
        element, depth = pending.pop()
        if depth > MAX_REWRITE_DEPTH:
            raise ValueError(f"Native XML depth exceeds the rewrite limit ({MAX_REWRITE_DEPTH})")
        pending.extend((child, depth + 1) for child in element)


def check_sync_limits(snapshot: SyncSnapshot) -> None:
    try:
        check_rewrite_depth(snapshot.root)
    except ValueError as exc:
        raise HTTPException(
            422, detail={"code": "sync_limit_exceeded", "message": str(exc)}
        ) from exc
    if (
        len(snapshot.card_ids) > MAX_SYNC_CARDS
        or len(snapshot.relationships) > MAX_SYNC_RELATIONSHIPS
    ):
        raise HTTPException(
            422,
            detail={"code": "sync_limit_exceeded", "message": "Sync snapshot exceeds its limits"},
        )


def with_sync_link(snapshot: SyncSnapshot, relationship_id: str, link: SyncLink | None) -> str:
    check_rewrite_depth(snapshot.root)
    root = deepcopy(snapshot.root)
    relation = next(
        (
            item
            for item in root.findall(f"{NS}relationships/{NS}relationship")
            if item.get("identifier") == relationship_id
        ),
        None,
    )
    if relation is None:
        raise ValueError("Unknown native relationship")
    values: dict[str, str | None] = dict.fromkeys(SYNC_DEFINITIONS)
    if link is not None:
        values[SYNC_INTENT_DEFINITION] = link.intent
        values[RELATION_ID_DEFINITION] = str(link.relation_id) if link.relation_id else None
        values[RELATION_TYPE_DEFINITION] = link.relation_type
        for ref, name in SYNC_DEFINITIONS.items():
            ensure_definition(root, ref, name)
    replace_properties(root, relation, values)
    return tostring(root, encoding="unicode")


def with_local_name(snapshot: SyncSnapshot, view_id: str, node_id: str, name: str) -> str:
    occurrence = snapshot.nodes.get(node_id)
    if (
        occurrence is None
        or occurrence.view_id != view_id
        or occurrence.subject_id not in snapshot.elements
    ):
        raise ValueError("Unknown element occurrence")
    shared = snapshot.elements[occurrence.subject_id].name
    check_rewrite_depth(snapshot.root)
    root = deepcopy(snapshot.root)
    appearance = read_appearance(root)
    view = appearance.views.setdefault(view_id, ViewAppearance())
    node = view.nodes.setdefault(node_id, NodeAppearance())
    view.nodes[node_id] = node.model_copy(update={"local_name": None if name == shared else name})
    write_appearance(root, appearance)
    return tostring(root, encoding="unicode")


def write_appearance(root: Element, appearance: Appearance) -> None:
    value = appearance_dict(appearance)
    encoded = (
        json.dumps(value, separators=(",", ":"), ensure_ascii=False) if value["views"] else None
    )
    replace_properties(root, root, {VIEW_APPEARANCE_DEFINITION: encoded})
    if encoded is not None:
        ensure_definition(root, VIEW_APPEARANCE_DEFINITION, "turboea:viewAppearance")
        read_appearance(root)
    else:
        definitions = root.find(f"{NS}propertyDefinitions")
        if definitions is not None:
            for item in list(definitions):
                if item.get("identifier") == VIEW_APPEARANCE_DEFINITION:
                    definitions.remove(item)
