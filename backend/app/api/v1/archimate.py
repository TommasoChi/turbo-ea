"""ArchiMate helpers: model validation (the editor, the API and MCP share one rule set)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_current_user
from app.database import async_session, get_db
from app.models.user import User
from app.schemas.archimate_catalogue import has_body_version
from app.schemas.archimate_ldv import LdvCreationViewpoint, LdvDiagramCreate, LdvDiagramCreated
from app.schemas.archimate_sync import (
    ArchimateSyncApplyRequest,
    ArchimateSyncApplyResponse,
    ArchimateSyncPreviewRequest,
    ArchimateSyncPreviewResponse,
)
from app.schemas.archimate_version import (
    VERSION_ERROR_RESPONSE,
    collect_version_query,
    resolve_version_query,
)
from app.schemas.payload_sizes import XmlInput
from app.services.archimate.ldv_creation import (
    check_ldv_submission,
    create_ldv_diagram,
    creation_viewpoints,
    prepare_ldv_document,
)
from app.services.archimate.permissions import require_archimate_permission
from app.services.archimate.reauthorization import reauthenticate_native
from app.services.archimate.sync_apply import apply_sync, read_apply_preflight
from app.services.archimate.sync_preview import (
    SyncReadChangedError,
    parse_review_document,
    read_sync_document,
)
from app.services.archimate.sync_preview import preview_archimate_diagram_sync as preview_sync
from app.services.archimate.validate import validate_exchange

router = APIRouter(prefix="/archimate", tags=["archimate"])


def get_sync_session_factory():
    return async_session


@router.post(
    "/diagrams/{diagram_id}/sync/apply",
    response_model=ArchimateSyncApplyResponse,
    operation_id="apply_archimate_diagram_sync",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Native diagram, module or relation permission denied"},
        404: {"description": "Diagram or referenced inventory unavailable"},
        409: {"description": "Review, submission or result changed"},
        422: {"description": "Invalid snapshot, selection or review limits exceeded"},
        503: {"description": "Transaction rolled back; retry the identical submission"},
    },
)
async def apply_archimate_diagram_sync(
    request: Request,
    diagram_id: UUID,
    body: ArchimateSyncApplyRequest,
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_sync_session_factory)],
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    preflight = await read_apply_preflight(db, user, diagram_id, body)
    await db.commit()
    await db.close()
    return await apply_sync(session_factory, request, diagram_id, body, preflight=preflight)


@router.post(
    "/diagrams/{diagram_id}/sync/preview",
    response_model=ArchimateSyncPreviewResponse,
    operation_id="preview_archimate_diagram_sync",
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Native diagram or module permission denied"},
        404: {"description": "Diagram or referenced inventory unavailable"},
        409: {"description": "Saved diagram revision changed"},
        422: {"description": "Invalid snapshot, selection or review limits exceeded"},
        503: {"description": "Diagram changed repeatedly; retry the review"},
    },
)
async def preview_archimate_diagram_sync(
    request: Request,
    diagram_id: UUID,
    body: ArchimateSyncPreviewRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    for _attempt in range(3):
        document = await read_sync_document(db, user, diagram_id)
        await db.commit()
        prepared = await run_in_threadpool(parse_review_document, document, body)
        user = await reauthenticate_native(db, request, user)
        try:
            return await preview_sync(db, user, diagram_id, body, prepared)
        except SyncReadChangedError:
            continue
    raise HTTPException(503, "sync_retry_later")


@router.get(
    "/dependency-view/viewpoints",
    response_model=list[LdvCreationViewpoint],
    responses={422: VERSION_ERROR_RESPONSE},
)
async def dependency_view_viewpoints(
    http_request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    versions: tuple[str, ...] = Depends(collect_version_query),
):
    viewpoints = await creation_viewpoints(db, user)
    resolve_version_query(versions, misplaced=await has_body_version(http_request))
    return viewpoints


@router.post(
    "/dependency-view/diagrams",
    response_model=LdvDiagramCreated,
    status_code=201,
    responses={422: VERSION_ERROR_RESPONSE},
)
async def create_dependency_view_diagram(
    body: LdvDiagramCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    replay = await check_ldv_submission(
        db, user, body, misplaced_version=bool(collect_version_query(request))
    )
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
    xml: XmlInput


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
