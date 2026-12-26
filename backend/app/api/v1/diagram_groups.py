from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, path_uuid_or_404
from app.database import get_db
from app.models.diagram import Diagram
from app.models.diagram_group import DiagramGroup, diagram_group_members
from app.models.user import User
from app.schemas.integer_limits import SortOrder
from app.schemas.string_limits import documented_length
from app.schemas.uuid_path import UUIDPath
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/diagram-groups", tags=["diagrams"])


class GroupCreate(BaseModel):
    name: Annotated[str, documented_length(200)]
    color: Annotated[str, documented_length(20)] | None = None
    sort_order: SortOrder | None = None


class GroupUpdate(BaseModel):
    name: Annotated[str, documented_length(200)] | None = None
    color: Annotated[str, documented_length(20)] | None = None
    sort_order: SortOrder | None = None


def _to_dict(s: DiagramGroup, drawio_count: int, archimate_count: int) -> dict:
    return {
        "id": str(s.id),
        "name": s.name,
        "color": s.color,
        "sort_order": s.sort_order,
        "diagram_count": drawio_count + archimate_count,
        # The sidebar's Groups list shows these two separately (one column per diagram kind)
        # instead of a single blended total.
        "diagram_count_drawio": drawio_count,
        "diagram_count_archimate": archimate_count,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


async def _counts_by_kind(
    db: AsyncSession, group_id: uuid.UUID | None = None
) -> dict[str, dict[str, int]]:
    """Per-group diagram count, split by kind ("drawio"/"archimate")."""
    stmt = (
        select(
            diagram_group_members.c.group_id,
            Diagram.kind,
            func.count(diagram_group_members.c.diagram_id),
        )
        .join(Diagram, Diagram.id == diagram_group_members.c.diagram_id)
        .where(Diagram.kind.in_(("drawio", "archimate")))
        .group_by(diagram_group_members.c.group_id, Diagram.kind)
    )
    if group_id is not None:
        stmt = stmt.where(diagram_group_members.c.group_id == group_id)
    out: dict[str, dict[str, int]] = {}
    for sid, kind, cnt in (await db.execute(stmt)).all():
        out.setdefault(str(sid), {})[kind] = cnt
    return out


@router.get("")
async def list_groups(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "diagrams.view")
    result = await db.execute(
        select(DiagramGroup).order_by(DiagramGroup.sort_order, DiagramGroup.name)
    )
    groups = list(result.scalars().all())

    counts = await _counts_by_kind(db)

    return [
        _to_dict(
            s,
            counts.get(str(s.id), {}).get("drawio", 0),
            counts.get(str(s.id), {}).get("archimate", 0),
        )
        for s in groups
    ]


@router.post("", status_code=201)
async def create_group(
    body: GroupCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "diagrams.manage")
    if not body.name.strip():
        raise HTTPException(400, "name is required")
    s = DiagramGroup(
        name=body.name.strip(),
        color=body.color,
        sort_order=body.sort_order or 0,
        created_by=user.id,
    )
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return _to_dict(s, 0, 0)


@router.patch("/{group_id}")
async def update_group(
    group_id: UUIDPath,
    body: GroupUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "diagrams.manage")
    result = await db.execute(
        select(DiagramGroup).where(DiagramGroup.id == path_uuid_or_404(group_id))
    )
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(404, "Group not found")
    if body.name is not None:
        if not body.name.strip():
            raise HTTPException(400, "name cannot be empty")
        s.name = body.name.strip()
    if body.color is not None:
        s.color = body.color
    if body.sort_order is not None:
        s.sort_order = body.sort_order
    await db.commit()
    await db.refresh(s)

    counts = (await _counts_by_kind(db, s.id)).get(str(s.id), {})
    return _to_dict(s, counts.get("drawio", 0), counts.get("archimate", 0))


@router.delete("/{group_id}", status_code=204)
async def delete_group(
    group_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "diagrams.manage")
    result = await db.execute(
        select(DiagramGroup).where(DiagramGroup.id == path_uuid_or_404(group_id))
    )
    s = result.scalar_one_or_none()
    if not s:
        raise HTTPException(404, "Group not found")
    # Membership rows cascade via FK ondelete=CASCADE.
    await db.delete(s)
    await db.commit()
