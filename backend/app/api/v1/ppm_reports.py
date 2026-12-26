"""PPM — Portfolio-level dashboard KPIs, Gantt chart data, grouping options and
the data the board's Filters section matches on.

These handlers are thin: the board's rows, KPIs and groups are built by
``app.services.ppm_portfolio_service``, which the account-less portfolio portal
(``/web-portals/public/{slug}/ppm/portfolio``) shares. Keeping one builder is
what stops the authenticated and public boards drifting apart. The filter data
(``/filter-data``, authenticated only) is the reports' portfolio payload
(``app.services.portfolio_payload``) for the Initiative type, cost-redacted and
projected by ``ppm_portfolio_service.card_filter_payload``.

Authorization stays here, in the route layer — the service knows nothing about
users or permissions.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.api.v1.ppm_field_settings import load_section
from app.models.card_type import CardType
from app.models.user import User
from app.schemas.cost_report import CostScopeResponse
from app.schemas.ppm import PpmBuildCostOut, PpmGanttItem, PpmGroupOption
from app.schemas.string_limits import documented_length
from app.services import ppm_portfolio_service as portfolio
from app.services.card_read_scope import CardReadScope
from app.services.card_scope import MAX_PAGE, scope_page
from app.services.cost_filters import MAX_FILTER_CHARS, filter_conditions, parse_card_filters
from app.services.cost_redaction import redact_portfolio_costs
from app.services.fiscal_year import (
    MAX_FISCAL_YEAR,
    MIN_FISCAL_YEAR,
    current_fiscal_year,
    get_fiscal_year_start,
)
from app.services.permission_service import PermissionService
from app.services.portfolio_payload import build_portfolio_payload
from app.services.ppm_build_cost import (
    build_cost_report,
    offered_attribute_filters,
    relation_attribute_schemas,
    resolve_fiscal_year,
)
from app.services.stakeholder_filter_data import with_stakeholder_filter_data

router = APIRouter(prefix="/reports/ppm", tags=["ppm-reports"])


@router.get("/group-options", response_model=list[PpmGroupOption])
async def ppm_group_options(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return card types that Initiative has relation types to (for grouping dropdown)."""
    await PermissionService.require_permission(db, user, "ppm.view")
    return await portfolio.build_group_options(db, read_scope=await CardReadScope.load(db, user))


@router.get("/dashboard")
async def ppm_dashboard(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    await PermissionService.require_permission(db, user, "ppm.view")

    initiatives = await portfolio.load_initiatives(
        db,
        portfolio.PortfolioScope(),
        read_scope=await CardReadScope.load(db, user, include_subtype_denials=True),
    )
    init_ids = [c.id for c in initiatives]
    latest = await portfolio.latest_reports(db, init_ids)
    cost_access = await PermissionService.card_ids_with_cost_access(db, user, init_ids)
    totals = await portfolio.sum_budget_actual(db, list(cost_access))
    result = portfolio.build_dashboard(initiatives, latest, totals, cost_access=cost_access)
    if set(init_ids) - cost_access:
        result["total_budget"] = None
        result["total_actual"] = None
    return result


@router.get("/gantt", response_model=list[PpmGanttItem], response_model_exclude_unset=True)
async def ppm_gantt(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    group_by: str | None = Query(
        None,
        max_length=108,
        description=(
            "Card type key to group by, or subtype:<key> to group every initiative "
            "under the top-most initiative of that Initiative subtype above it"
        ),
    ),
):
    await PermissionService.require_permission(db, user, "ppm.view")

    read_scope = await CardReadScope.load(db, user, include_subtype_denials=True)
    initiatives = await portfolio.load_initiatives(
        db, portfolio.PortfolioScope(), read_scope=read_scope
    )
    latest = await portfolio.latest_reports(db, [c.id for c in initiatives])
    return await portfolio.build_gantt_items(
        db, initiatives, latest, group_by=group_by, read_scope=read_scope, user=user
    )


@router.get("/filter-data")
async def ppm_filter_data(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """What the board's Filters section matches initiatives on: every initiative
    ``/gantt`` returns, with its relations, tags, subtype and attributes, plus the
    relation types, related cards and tag groups the filter options list.

    The same initiatives as ``/gantt``: ``build_portfolio_payload`` selects the
    ACTIVE cards of the type inside the reader's module read scope, as
    ``load_initiatives`` does, and neither consults the type's ``is_hidden``.
    Cost attributes go only to a reader who may see them. An install without an
    Initiative type gets the empty payload, never a 404. A reader who may see
    who is assigned to initiatives also gets each one's ``stakeholders`` and the
    ``stakeholder_roles`` / ``stakeholder_people`` the Stakeholders filter lists.
    """
    await PermissionService.require_permission(db, user, "ppm.view")
    read_scope = await CardReadScope.load(db, user, include_subtype_denials=True)

    all_types = (await db.execute(select(CardType))).scalars().all()
    initiative_type = next((t for t in all_types if t.key == portfolio.INITIATIVE_TYPE), None)
    if initiative_type is None:
        return portfolio.empty_filter_payload()

    payload = await build_portfolio_payload(db, read_scope, initiative_type, all_types)
    payload = await redact_portfolio_costs(db, user, payload, initiative_type)
    await portfolio.scope_board_cost_attributes(db, user, read_scope, payload)
    from app.models.card import Card
    from app.services.ppm_timeline import load_timeline_mapping, visible_date_fields

    mapping = await load_timeline_mapping(db)
    actual_keys = {"actualStart", "actualEnd", "ActualEnd"}
    actual_keys.update(
        key for key in (mapping.actual_start_key, mapping.actual_end_key) if key is not None
    )
    date_keys = {"startDate", "endDate"} | actual_keys
    for item in payload["items"]:
        attrs = item.get("attributes") or {}
        card = Card(attributes=attrs, subtype=item.get("subtype"))
        visible = {
            **portfolio._visible_plan(card, initiative_type),
            **visible_date_fields(card, initiative_type, list(actual_keys)),
        }
        item["attributes"] = {
            key: value for key, value in attrs.items() if key not in date_keys or key in visible
        }
    return await with_stakeholder_filter_data(
        db, user, portfolio.card_filter_payload(payload), initiative_type.key
    )


@router.get("/build-cost", response_model=PpmBuildCostOut)
async def build_cost(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    fiscal_year: int | None = Query(None, ge=MIN_FISCAL_YEAR, le=MAX_FISCAL_YEAR),
    card_filters: Annotated[str, documented_length(MAX_FILTER_CHARS)] | None = Query(None),
    page: int = Query(1, ge=1, le=MAX_PAGE),
    page_size: int = Query(2000, ge=1, le=10000),
):
    """One row per budget line, cost line and ERP value of a fiscal year, for the initiatives
    whose costs the caller may see; the Provider filter narrows the lines, not only the cards."""
    await PermissionService.require_permission(db, user, "ppm.view")
    read_scope = await CardReadScope.load(db, user, include_subtype_denials=True)
    start = await get_fiscal_year_start(db)
    current = current_fiscal_year(start)
    try:
        year = resolve_fiscal_year(fiscal_year, current)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        filters = parse_card_filters(card_filters, [portfolio.INITIATIVE_TYPE])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    initiative_type = await db.scalar(
        select(CardType).where(CardType.key == portfolio.INITIATIVE_TYPE)
    )
    wants_relation_filters = (filters.get(portfolio.INITIATIVE_TYPE) or {}).get("relSubtypeFilters")
    filters = offered_attribute_filters(
        filters,
        initiative_type,
        await relation_attribute_schemas(db) if wants_relation_filters else None,
    )
    conditions = (await filter_conditions(db, read_scope, filters)).get(portfolio.INITIATIVE_TYPE)
    return await build_cost_report(
        db,
        user,
        read_scope,
        config=await load_section(db, "cost_item"),
        budget_config=await load_section(db, "budget"),
        initiative_type=initiative_type,
        start_month=start,
        current=current,
        fiscal_year=year,
        filters=filters,
        conditions=conditions or [],
        page=page,
        page_size=page_size,
    )


@router.get("/initiative-scope", response_model=CostScopeResponse)
async def initiative_scope(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    type: str = Query("Initiative", pattern="^Initiative$"),
    page: int = Query(1, ge=1, le=MAX_PAGE),
    page_size: int = Query(1000, ge=1, le=10000),
    search: str | None = Query(None, max_length=200),
):
    """Initiatives the All cards picker offers; no cost filter, the hierarchy stays whole."""
    await PermissionService.require_permission(db, user, "ppm.view")
    read_scope = await CardReadScope.load(db, user, include_subtype_denials=True)
    return await scope_page(
        db, read_scope, {portfolio.INITIATIVE_TYPE}, page=page, page_size=page_size, search=search
    )
