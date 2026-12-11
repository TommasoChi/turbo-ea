"""ArchiMate helpers: model validation (the editor, the API and MCP share one rule set)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.diagrams import require_archimate_permission
from app.database import get_db
from app.models.user import User
from app.schemas.archimate_ldv import LdvCreationViewpoint, LdvDiagramCreate, LdvDiagramCreated
from app.services.archimate.ldv_creation import (
    check_ldv_submission,
    create_ldv_diagram,
    creation_viewpoints,
    prepare_ldv_document,
)
from app.services.archimate.validate import validate_exchange

router = APIRouter(prefix="/archimate", tags=["archimate"])


@router.get("/dependency-view/viewpoints", response_model=list[LdvCreationViewpoint])
async def dependency_view_viewpoints(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await creation_viewpoints(db, user)


@router.post("/dependency-view/diagrams", response_model=LdvDiagramCreated, status_code=201)
async def create_dependency_view_diagram(
    body: LdvDiagramCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    replay = await check_ldv_submission(db, user, body)
    if replay is not None:
        return LdvDiagramCreated(id=replay.id)
    await db.commit()
    document = await run_in_threadpool(prepare_ldv_document, body)
    db.expire(user)
    user = await get_current_user(request, db)
    diagram = await create_ldv_diagram(db, user, body, document)
    result = LdvDiagramCreated(id=diagram.id)
    await db.commit()
    return result


class ValidateBody(BaseModel):
    xml: str


@router.post("/validate")
async def validate(
    body: ValidateBody,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await require_archimate_permission(db, user, None, "view")
    # CPU-bound parse: keep it off the event loop.
    issues = await run_in_threadpool(validate_exchange, body.xml)
    return {"valid": not issues, "issues": [asdict(i) for i in issues]}
