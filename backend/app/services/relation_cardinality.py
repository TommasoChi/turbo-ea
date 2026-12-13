"""Effective relation slots shared by bulk writes and native Sync planning."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.relation import Relation
from app.models.relation_type import RelationType
from app.services.lifecycle import lifecycle_in_effect_sql


@dataclass(frozen=True)
class CapacityTuple:
    type_key: str
    source_id: UUID
    target_id: UUID
    cardinality: str

    @property
    def identity(self) -> tuple[str, UUID, UUID]:
        return self.type_key, self.source_id, self.target_id


def validate_capacity(
    existing: Sequence[CapacityTuple], proposed: Sequence[CapacityTuple]
) -> list[CapacityTuple]:
    """Return every new tuple in an overfull slot; exact links take no slot."""
    occupied = {row.identity: row for row in existing}
    added = {row.identity: row for row in proposed if row.identity not in occupied}
    final = occupied | added
    sources = Counter((row.type_key, row.source_id) for row in final.values())
    targets = Counter((row.type_key, row.target_id) for row in final.values())
    return [
        row
        for row in added.values()
        if (row.cardinality in ("1:1", "1:n") and sources[row.type_key, row.source_id] > 1)
        or (row.cardinality == "1:1" and targets[row.type_key, row.target_id] > 1)
    ]


async def occupied_slots(
    db: AsyncSession, rt: RelationType, source_id: UUID, target_id: UUID
) -> list[CapacityTuple]:
    if rt.cardinality not in ("1:1", "1:n"):
        return []
    slot = Relation.source_id == source_id
    if rt.cardinality == "1:1":
        slot = or_(slot, Relation.target_id == target_id)
    rows = await db.execute(
        select(Relation.source_id, Relation.target_id).where(
            Relation.type == rt.key,
            slot,
            lifecycle_in_effect_sql(Relation),
        )
    )
    return [CapacityTuple(rt.key, row.source_id, row.target_id, rt.cardinality) for row in rows]
