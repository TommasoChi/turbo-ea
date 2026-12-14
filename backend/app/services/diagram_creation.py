"""The native and generic create paths share persistence below the commit boundary."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagram import Diagram, diagram_cards
from app.models.user import User
from app.services.event_bus import event_bus


async def persist_diagram(
    db: AsyncSession,
    user: User,
    *,
    name: str,
    kind: str,
    data: dict,
    viewpoint_key: str | None,
    card_ids: list[str],
    description: str | None = None,
) -> Diagram:
    diagram = Diagram(
        name=name,
        kind=kind,
        archimate_version="3.2" if kind == "archimate" else None,
        description=description,
        data=data,
        created_by=user.id,
        viewpoint_key=viewpoint_key,
    )
    db.add(diagram)
    await db.flush()
    if card_ids:
        await db.execute(
            diagram_cards.insert(),
            [{"diagram_id": diagram.id, "card_id": uuid.UUID(cid)} for cid in card_ids],
        )
    return diagram


async def publish_diagram_created(
    db: AsyncSession, user: User, diagram: Diagram, card_ids: list[str]
) -> None:
    await event_bus.publish(
        "diagram.created",
        {"id": str(diagram.id), "name": diagram.name, "card_ids": card_ids},
        db=db,
        card_id=None,
        user_id=user.id,
    )
