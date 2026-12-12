"""Complete native-model reference checks shared by reads and writes."""

from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.diagram import Diagram
from app.models.relation import Relation
from app.models.user import User
from app.services.archimate.sync_exchange import SyncSnapshot
from app.services.card_read_scope import CardReadScope


@dataclass(frozen=True)
class NativeReferences:
    cards: dict[UUID, Card]
    relations: dict[UUID, Relation]
    relation_state_query: Select | None = None

    @property
    def card_ids(self) -> set[UUID]:
        return set(self.cards)


async def load_snapshot_references(
    db: AsyncSession,
    snapshots: Collection[SyncSnapshot],
    *,
    extra_relation_ids: Collection[UUID] = (),
    lock_relations: bool = False,
    include_state_query: bool = False,
) -> NativeReferences:
    relation_ids = {rid for snapshot in snapshots for rid in snapshot.inventory_relation_ids} | set(
        extra_relation_ids
    )
    query = select(Relation).where(Relation.id.in_(relation_ids))
    if lock_relations:
        query = query.order_by(Relation.id).with_for_update()
    relations = (
        {row.id: row for row in await db.scalars(query.execution_options(populate_existing=True))}
        if relation_ids
        else {}
    )
    card_ids = {cid for snapshot in snapshots for cid in snapshot.card_ids}
    for relation in relations.values():
        card_ids.update((relation.source_id, relation.target_id))
    cards = (
        {
            row.id: row
            for row in await db.scalars(
                select(Card).where(Card.id.in_(card_ids)).execution_options(populate_existing=True)
            )
        }
        if card_ids
        else {}
    )
    state_query = (
        select(
            Relation.id,
            Relation.type,
            Relation.source_id,
            Relation.target_id,
            Relation.lifecycle,
            func.jsonb_build_object(
                "crudRead",
                Relation.attributes["crudRead"],
                "crudCreate",
                Relation.attributes["crudCreate"],
                "crudUpdate",
                Relation.attributes["crudUpdate"],
                "crudDelete",
                Relation.attributes["crudDelete"],
            ).label("semantic_attributes"),
        ).where(Relation.id.in_(relation_ids))
        if include_state_query
        else None
    )
    return NativeReferences(cards, relations, state_query)


def snapshot_readable(
    snapshot: SyncSnapshot, references: NativeReferences, scope: CardReadScope
) -> bool:
    if snapshot.invalid_card_references:
        return False
    card_ids = set(snapshot.card_ids)
    for native in snapshot.relationships.values():
        if native.relation_id is None:
            continue
        relation = references.relations.get(native.relation_id)
        if relation is None:
            for endpoint in (native.source, native.target):
                element = snapshot.elements.get(endpoint)
                if element is None or element.card_id is None:
                    return False
                card_ids.add(element.card_id)
        else:
            card_ids.update((relation.source_id, relation.target_id))
    return all(
        (card := references.cards.get(card_id)) is not None
        and scope.readable(card.id, card.type, subtype=card.subtype, mode="module")
        for card_id in card_ids
    )


async def authorize_snapshot(
    db: AsyncSession,
    user: User,
    snapshot: SyncSnapshot,
    *,
    scope: CardReadScope | None = None,
    references: NativeReferences | None = None,
) -> set[UUID]:
    references = references or await load_snapshot_references(db, [snapshot])
    scope = scope or await CardReadScope.load(db, user, fresh=True)
    scope = await scope.with_candidate_grants(db, references.card_ids, mode="module")
    if not snapshot_readable(snapshot, references, scope):
        raise HTTPException(404, "Diagram not found")
    return set(snapshot.card_ids)


async def acquire_diagram_lock(db: AsyncSession, diagram_id: UUID) -> Diagram:
    diagram = await db.scalar(
        select(Diagram)
        .where(Diagram.id == diagram_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if diagram is None:
        raise HTTPException(404, "Diagram not found")
    return diagram
