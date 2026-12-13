"""Reauthenticate native work after releasing its read transaction or waiting."""

from uuid import UUID

from fastapi import HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.models.mcp_session import McpSession
from app.models.user import User


async def reauthenticate_native(db: AsyncSession, request: Request, user: User) -> User:
    actor_id = user.id
    # Session commits retain ORM state, including any previously checked MCP row.
    db.expire(user)
    session_id = getattr(request.state, "token_claims", {}).get("msid")
    if session_id:
        connection = db.identity_map.get((McpSession, (UUID(session_id),), None))
        if connection is not None:
            db.expire(connection)
    current = await get_current_user(request, db)
    if current.id != actor_id:
        raise HTTPException(401, "Authentication changed")
    return current
