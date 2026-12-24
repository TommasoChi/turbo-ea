from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user, path_uuid_or_404
from app.database import get_db
from app.models.card import Card
from app.models.user import User
from app.schemas.cost_items import (
    KEY_PATTERN,
    CardCostsOut,
    CostImportResultOut,
    CostItemTypeOut,
    CostItemWrite,
    ProviderCandidateOut,
    YearCostsDetailOut,
    YearCostsOut,
)
from app.schemas.uuid_path import UUIDPath
from app.services import (
    audit_log,
    card_costs,
    cost_import,
    cost_import_template,
    cost_item_types,
    cost_providers,
)
from app.services.attachment_upload import read_validated_upload
from app.services.card_costs import COST_ITEM_TYPES, UNSET, CostError, YearCosts, _Unset
from app.services.card_read_scope import CardReadScope, require_card_readable
from app.services.event_bus import event_bus
from app.services.fiscal_year import MAX_FISCAL_YEAR, MIN_FISCAL_YEAR, get_fiscal_year_start
from app.services.permission_service import PermissionService

router = APIRouter(tags=["card-costs"])

_KEY = Path(pattern=KEY_PATTERN)
_FY = Path(ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR)
COST_ERROR_STATUS = {"archived_item": 409, "invalid_provider": 400}


@router.post("/costs/import", response_model=CostImportResultOut)
async def import_costs(
    file: UploadFile,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    dry_run: bool = Query(True),
):
    await PermissionService.require_permission(db, user, "costs.view")
    await db.commit()
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "Expected an .xlsx workbook")
    _, data = await read_validated_upload(file)
    try:
        rows = await run_in_threadpool(cost_import.parse_workbook, data)
    except cost_import.ImportFileError as exc:
        raise HTTPException(400, str(exc)) from exc
    await db.refresh(user, attribute_names=["role"])
    await PermissionService.require_permission(db, user, "costs.view")
    plan = await cost_import.plan_import(db, user, rows, for_apply=not dry_run)
    applied = 0
    deferred_messages: list[dict] = []
    if not dry_run:
        try:
            applied = await cost_import.apply_import(db, user.id, plan, deferred_messages)
            await db.commit()
        except Exception as exc:
            await db.rollback()
            raise HTTPException(409, {"code": "cost_import_write_failed", "applied": 0}) from exc
        for message in deferred_messages:
            event_bus.fanout(message)
    return CostImportResultOut(
        matched=plan.matched,
        applied=applied,
        clears_renewal_count=plan.clears_renewal_count,
        skipped=plan.skipped,
    )


@router.get(
    "/costs/import/template",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
                    "schema": {"type": "string", "format": "binary"}
                }
            }
        },
        503: {"description": "Cost import template is unavailable"},
    },
)
async def download_cost_import_template(
    db: Annotated[AsyncSession, Depends(get_db)], user: Annotated[User, Depends(get_current_user)]
):
    await PermissionService.require_permission(db, user, "costs.view")
    snapshot = await cost_import_template.catalogue_snapshot(db)
    await db.commit()
    try:
        content = await cost_import_template.template_bytes(snapshot)
    except Exception as exc:
        raise HTTPException(503, "Cost import template is unavailable") from exc
    await audit_log.record(
        db, action="access.export.cost_import_template", category="access", actor=user
    )
    await db.commit()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="cost-import-template.xlsx"',
            "Cache-Control": "private, no-store",
        },
    )


async def _load_for_edit(db: AsyncSession, user: User, card_id: str) -> Card:
    """Writing takes the right to see the card's costs, plus `costs.edit` or a `card.edit_costs`
    stakeholder role on it."""
    card_uuid = path_uuid_or_404(card_id)
    card_type = await require_card_readable(db, user, card_uuid, mode="module")
    if card_type not in COST_ITEM_TYPES:
        raise HTTPException(404, "Card not found")
    if not await PermissionService.can_edit_costs(db, user, card_uuid):
        raise HTTPException(403, "Not enough permissions")
    return (await db.execute(select(Card).where(Card.id == card_uuid))).scalar_one()


async def _load_for_read(db: AsyncSession, user: User, card_id: str) -> tuple[uuid.UUID, bool]:
    card_uuid = path_uuid_or_404(card_id)
    card_type = await require_card_readable(db, user, card_uuid, mode="module")
    can_view, can_edit = await PermissionService.cost_permissions(db, user, card_uuid)
    if not can_view:
        raise HTTPException(403, "Not enough permissions")
    if card_type not in COST_ITEM_TYPES:
        raise HTTPException(404, "Card not found")
    return card_uuid, can_edit


async def years_out(db: AsyncSession, user: User, years: list[YearCosts]) -> list[YearCostsOut]:
    """Shape the years; a provider the reader cannot see is shown as no provider."""
    outs = [YearCostsOut.model_validate(y, from_attributes=True) for y in years]
    ids = {
        pid
        for o in outs
        for i in o.items
        if (pid := cost_providers.parse_provider_id(i.provider_id))
    }
    names = await cost_providers.provider_names(db, await CardReadScope.load(db, user), ids)
    for out in outs:
        for item in out.items:
            pid = cost_providers.parse_provider_id(item.provider_id)
            name = names.get(pid) if pid else None
            item.provider_name = name
            if name is None:
                item.provider_id = None
    return outs


async def costs_payload(
    db: AsyncSession, user: User, years: list[YearCosts], can_edit: bool
) -> CardCostsOut:
    return CardCostsOut(
        can_edit=can_edit,
        years=await years_out(db, user, years),
        catalogue=[
            CostItemTypeOut(**cost_item_types.serialize(r))
            for r in await cost_item_types.list_items(db)
        ],
    )


async def _write(
    db: AsyncSession,
    user: User,
    card_id: str,
    fiscal_year: int,
    op: Callable[[uuid.UUID], Awaitable[object]],
) -> YearCostsOut:
    card = await _load_for_edit(db, user, card_id)
    deferred_messages: list[dict] = []
    try:
        new = await card_costs.apply_write(
            db, card, user.id, fiscal_year, lambda: op(card.id), deferred_messages=deferred_messages
        )
    except CostError as e:
        raise HTTPException(COST_ERROR_STATUS.get(e.code, 422), e.code) from e
    await db.commit()
    for message in deferred_messages:
        event_bus.fanout(message)
    return (await years_out(db, user, [new]))[0]


@router.get("/cards/{card_id}/costs", response_model=CardCostsOut)
async def get_card_costs(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card_uuid, can_edit = await _load_for_read(db, user, card_id)
    years = await card_costs.get_window(db, card_uuid, await get_fiscal_year_start(db))
    return await costs_payload(db, user, years, can_edit)


@router.get("/cards/{card_id}/cost-providers", response_model=list[ProviderCandidateOut])
async def get_cost_provider_candidates(
    card_id: UUIDPath,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card = await _load_for_edit(db, user, card_id)
    scope = await CardReadScope.load(db, user)
    found = await cost_providers.candidate_providers(db, scope, card.id, card.type)
    return [ProviderCandidateOut(id=str(i), name=n) for i, n in found]


@router.get("/cards/{card_id}/costs/{fiscal_year}", response_model=YearCostsDetailOut)
async def get_card_costs_year(
    card_id: UUIDPath,
    fiscal_year: int = _FY,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    card_uuid, can_edit = await _load_for_read(db, user, card_id)
    row = await card_costs.get_year_row(db, card_uuid, fiscal_year, await get_fiscal_year_start(db))
    return YearCostsDetailOut(
        **(await years_out(db, user, [row]))[0].model_dump(),
        can_edit=can_edit,
    )


@router.put("/cards/{card_id}/costs/{fiscal_year}/items/{key}", response_model=YearCostsOut)
async def put_card_cost_item(
    card_id: UUIDPath,
    body: CostItemWrite,
    fiscal_year: int = _FY,
    key: str = _KEY,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    provider: str | None | _Unset = UNSET
    if "provider_id" in body.model_fields_set:
        provider = None if body.provider_id is None else str(body.provider_id)

    async def op(cid: uuid.UUID) -> None:
        scope = None if provider is UNSET else await CardReadScope.load(db, user)
        await card_costs.upsert_item(
            db,
            cid,
            fiscal_year,
            key,
            body.amount,
            body.renewal_date,
            provider_id=provider,
            read_scope=scope,
        )

    return await _write(db, user, card_id, fiscal_year, op)


@router.delete("/cards/{card_id}/costs/{fiscal_year}/items/{key}", status_code=204)
async def delete_card_cost_item(
    card_id: UUIDPath,
    fiscal_year: int = _FY,
    key: str = _KEY,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await _write(
        db,
        user,
        card_id,
        fiscal_year,
        lambda cid: card_costs.delete_item(db, cid, fiscal_year, key),
    )
    return Response(status_code=204)


@router.post("/cards/{card_id}/costs/{fiscal_year}/confirm", response_model=YearCostsOut)
async def confirm_card_cost_year(
    card_id: UUIDPath,
    fiscal_year: int = _FY,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await _write(
        db, user, card_id, fiscal_year, lambda cid: card_costs.confirm_year(db, cid, fiscal_year)
    )


@router.post(
    "/cards/{card_id}/costs/{fiscal_year}/items/{key}/copy-to-forecast",
    response_model=YearCostsOut,
)
async def copy_card_cost_to_forecast(
    card_id: UUIDPath,
    fiscal_year: int = _FY,
    key: str = _KEY,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # The edit happens on the Forecast year, so that is the year the event diffs.
    sm = await get_fiscal_year_start(db)
    forecast = card_costs.current_fiscal_year(sm) + card_costs.FISCAL_YEAR_LOOKAHEAD
    return await _write(
        db,
        user,
        card_id,
        forecast,
        lambda cid: card_costs.copy_to_forecast(db, cid, fiscal_year, key),
    )
