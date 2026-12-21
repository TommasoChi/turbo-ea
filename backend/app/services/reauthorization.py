"""Refresh request identity and permissions after waiting for a write lock."""

from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.services.archimate.reauthorization import reauthenticate_native
from app.services.permission_service import PermissionService


async def reauthorize_after_lock(
    db: AsyncSession, request: Request, user: User, *permissions: str
) -> User:
    current = await reauthenticate_native(db, request, user)
    for permission in permissions:
        if not await PermissionService.has_app_permission(db, current, permission, fresh=True):
            raise HTTPException(403, "Insufficient permissions")
    return current
