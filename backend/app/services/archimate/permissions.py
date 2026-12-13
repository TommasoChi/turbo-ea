"""Viewpoint-aware native diagram permissions shared by writer adapters."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.archimate_viewpoint import ArchimateViewpointObject
from app.models.enterprise_object import EnterpriseObject
from app.models.user import User
from app.services.archimate.taxonomy import TAB_LAYERS
from app.services.permission_service import PermissionService


async def viewpoint_tabs(db: AsyncSession, viewpoint_key: str) -> set[str]:
    rows = await db.execute(
        select(EnterpriseObject.layer)
        .join(
            ArchimateViewpointObject,
            ArchimateViewpointObject.enterprise_object_key == EnterpriseObject.key,
        )
        .where(ArchimateViewpointObject.viewpoint_key == viewpoint_key)
    )
    layers = {layer for layer in rows.scalars().all() if layer}
    return {tab for tab, tab_layers in TAB_LAYERS.items() if tab_layers & layers}


async def has_archimate_permission(
    db: AsyncSession, user: User, viewpoint_key: str | None, action: str | tuple[str, ...]
) -> bool:
    actions = (action,) if isinstance(action, str) else action
    tabs = await viewpoint_tabs(db, viewpoint_key) if viewpoint_key else set()
    for tab in sorted(tabs or TAB_LAYERS):
        for requested_action in actions:
            allowed = await PermissionService.has_app_permission(
                db, user, f"archimatediagrams.{tab}.{requested_action}", fresh=True
            )
            if allowed:
                return True
    return False


async def require_archimate_permission(
    db: AsyncSession, user: User, viewpoint_key: str | None, action: str | tuple[str, ...]
) -> None:
    if not await has_archimate_permission(db, user, viewpoint_key, action):
        raise HTTPException(403, "Insufficient permissions")
