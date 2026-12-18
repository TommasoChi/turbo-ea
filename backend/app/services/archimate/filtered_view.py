"""Classify complete native models and project only verified first-view objects."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4
from xml.etree.ElementTree import Element

from fastapi import HTTPException
from sqlalchemy import Uuid, any_, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.diagram import Diagram
from app.models.relation_type import RelationType
from app.models.user import User
from app.schemas.archimate_view import (
    FilteredArchimateConnection,
    FilteredArchimateNode,
    FilteredArchimateView,
    FilteredBendpoint,
    FilteredTextStyle,
)
from app.services.archimate.exchange_properties import NS
from app.services.archimate.ldv_creation import relation_outcome
from app.services.archimate.sync_access import (
    NativeReferences,
    load_snapshot_references,
    snapshot_readable,
)
from app.services.archimate.sync_exchange import (
    NativeOccurrence,
    NativeRelationship,
    SyncSnapshot,
    parse_sync_snapshot,
)
from app.services.archimate.taxonomy import ALL_ELEMENT_TYPES
from app.services.card_read_scope import CardReadScope

RESTRICTED_TITLE = "Restricted diagram"


@dataclass(frozen=True)
class NativeRead:
    snapshot: SyncSnapshot | None
    full: bool


def _snapshots(xmls: dict[UUID, str]) -> dict[UUID, SyncSnapshot | None]:
    snapshots: dict[UUID, SyncSnapshot | None] = {}
    for ident, xml in xmls.items():
        try:
            snapshots[ident] = parse_sync_snapshot(xml)
        except (ValueError, TypeError):
            snapshots[ident] = None
    return snapshots


async def classify_native_reads(
    db: AsyncSession,
    user: User,
    diagrams: Sequence[Diagram],
    *,
    after_parse: Callable[[], Awaitable[None]] | None = None,
) -> tuple[dict[UUID, NativeRead], NativeReferences, CardReadScope]:
    xmls = {d.id: (d.data or {}).get("xml", "") for d in diagrams}
    snapshots = await run_in_threadpool(_snapshots, xmls)
    if after_parse is not None:
        await after_parse()
    current = (
        list(
            await db.scalars(
                select(Diagram)
                .where(Diagram.id == any_(literal(list(xmls), ARRAY(Uuid()))))
                .execution_options(populate_existing=True)
            )
        )
        if xmls
        else []
    )
    if len(current) != len(xmls) or any(
        d.kind != "archimate" or (d.data or {}).get("xml", "") != xmls[d.id] for d in current
    ):
        raise HTTPException(409, "diagram_changed")
    references = await load_snapshot_references(
        db, [s for s in snapshots.values() if s is not None]
    )
    scope = await CardReadScope.load(db, user, fresh=True)
    scope = await scope.with_candidate_grants(db, references.card_ids, mode="module")
    return (
        {
            ident: NativeRead(s, s is not None and snapshot_readable(s, references, scope))
            for ident, s in snapshots.items()
        },
        references,
        scope,
    )


def _readable(card_id: UUID | None, references: NativeReferences, scope: CardReadScope) -> bool:
    card = references.cards.get(card_id) if card_id else None
    return card is not None and scope.readable(
        card.id, card.type, subtype=card.subtype, mode="module"
    )


def _color(item: Element, channel: str) -> list[int] | None:
    color = item.find(f"{NS}style/{NS}{channel}")
    if color is None:
        return None
    try:
        channels = [int(color.attrib[c]) for c in ("r", "g", "b")]
    except (ValueError, KeyError):
        return None
    return channels if all(0 <= value <= 255 for value in channels) else None


def build_filtered_view(
    snapshot: SyncSnapshot | None,
    references: NativeReferences,
    scope: CardReadScope,
    relation_types: dict[str, RelationType],
) -> FilteredArchimateView:
    result = FilteredArchimateView()
    if snapshot is None or snapshot.first_view_id is None:
        return result
    view = snapshot.views[snapshot.first_view_id]
    appearance = snapshot.appearance.get("views", {}).get(snapshot.first_view_id, {})
    retained: dict[str, FilteredArchimateNode] = {}

    pending: list[tuple[Element, str | None]] = [
        (node, None) for node in reversed(view.findall(f"{NS}node"))
    ]
    while pending:
        node, parent_id = pending.pop()
        ident = node.get("identifier", "")
        element = snapshot.elements.get(node.get("elementRef", ""))
        if (
            element is None
            or element.type not in ALL_ELEMENT_TYPES
            or not _readable(element.card_id, references, scope)
        ):
            continue
        card = references.cards.get(element.card_id) if element.card_id is not None else None
        if card is None:
            continue
        try:
            text_values = {
                k: v
                for k, v in appearance.get("nodes", {}).get(ident, {}).items()
                if k in FilteredTextStyle.model_fields
            }
            text = FilteredTextStyle.model_validate(text_values) if text_values else None
            projected = FilteredArchimateNode(
                id=str(uuid4()),
                parent_id=parent_id,
                element_type=element.type,
                label=card.name,
                x=int(node.attrib["x"]),
                y=int(node.attrib["y"]),
                width=int(node.attrib["w"]),
                height=int(node.attrib["h"]),
                fill=_color(node, "fillColor"),
                border=_color(node, "lineColor"),
                text=text,
            )
        except (ValueError, KeyError):
            continue
        retained[ident] = projected
        result.nodes.append(projected)
        pending.extend((child, projected.id) for child in reversed(node.findall(f"{NS}node")))

    for occurrence in snapshot.connections.values():
        if occurrence.view_id != snapshot.first_view_id:
            continue
        connection = _project_connection(
            occurrence,
            snapshot,
            references,
            scope,
            relation_types,
            retained,
            appearance.get("connections", {}),
        )
        if connection is not None:
            result.connections.append(connection)
    return result


def _verified_relationship(
    occurrence: NativeOccurrence,
    snapshot: SyncSnapshot,
    references: NativeReferences,
    scope: CardReadScope,
    relation_types: dict[str, RelationType],
) -> tuple[NativeRelationship, RelationType] | None:
    native = snapshot.relationships.get(occurrence.subject_id or "")
    if native is None or native.relation_id is None:
        return None
    relation = references.relations.get(native.relation_id)
    rt = relation_types.get(relation.type) if relation is not None else None
    if relation is None or rt is None or rt.archimate_type != native.type:
        return None
    source, target = snapshot.elements.get(native.source), snapshot.elements.get(native.target)
    if source is None or target is None:
        return None
    actual_ends = (relation.source_id, relation.target_id)
    if not all(_readable(card_id, references, scope) for card_id in actual_ends):
        return None
    if source.card_id is None or target.card_id is None or native.relation_type != relation.type:
        return None
    reason, source_id, target_id, kind, access = relation_outcome(
        rt,
        relation,
        references.cards,
        {source.card_id: source.type, target.card_id: target.type},
    )
    if (
        reason is not None
        or kind != native.type
        or (source.card_id, target.card_id) != (source_id, target_id)
    ):
        return None
    source_node = snapshot.nodes.get(occurrence.xml.get("source", ""))
    target_node = snapshot.nodes.get(occurrence.xml.get("target", ""))
    if source_node is None or target_node is None:
        return None
    if (source_node.subject_id, target_node.subject_id) != (native.source, native.target):
        return None
    # This projection has no representation for an Influence modifier.
    if native.influence_modifier or (
        native.type == "Access" and (native.access_type or "Write") != access
    ):
        return None
    return native, rt


def _project_connection(
    occurrence: NativeOccurrence,
    snapshot: SyncSnapshot,
    references: NativeReferences,
    scope: CardReadScope,
    relation_types: dict[str, RelationType],
    retained: dict[str, FilteredArchimateNode],
    appearances: dict,
) -> FilteredArchimateConnection | None:
    connection = occurrence.xml
    source_id, target_id = connection.get("source", ""), connection.get("target", "")
    if source_id not in retained or target_id not in retained:
        return None
    verified = _verified_relationship(occurrence, snapshot, references, scope, relation_types)
    if verified is None:
        return None
    native, rt = verified
    offsets = appearances.get(occurrence.id, {})
    try:
        return FilteredArchimateConnection.model_validate(
            dict(
                id=str(uuid4()),
                source_id=retained[source_id].id,
                target_id=retained[target_id].id,
                relationship_type=native.type,
                label=(rt.reverse_label or rt.label)
                if native.type != "Access" and rt.archimate_reversed
                else rt.label,
                access_type=(native.access_type or "Write") if native.type == "Access" else None,
                is_directed=(native.is_directed or False) if native.type == "Association" else None,
                bendpoints=[
                    FilteredBendpoint(x=int(p.attrib["x"]), y=int(p.attrib["y"]))
                    for p in connection.findall(f"{NS}bendpoint")
                ],
                line_color=_color(connection, "lineColor"),
                label_dx=offsets.get("dx"),
                label_dy=offsets.get("dy"),
                label_orientation=offsets.get("orientation"),
            )
        )
    except (ValueError, KeyError):
        return None


async def filtered_projection(
    db: AsyncSession, access: NativeRead, references: NativeReferences, scope: CardReadScope
) -> dict:
    keys = {relation.type for relation in references.relations.values()}
    types = (
        {
            row.key: row
            for row in await db.scalars(select(RelationType).where(RelationType.key.in_(keys)))
        }
        if keys
        else {}
    )
    return build_filtered_view(access.snapshot, references, scope, types).model_dump(
        exclude_none=True
    )
