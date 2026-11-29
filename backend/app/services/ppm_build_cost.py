"""Build cost report: pure helpers (no I/O, no clock read) and the loader."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.card_type import CardType
from app.models.ppm_cost_line import PpmBudgetLine, PpmCostLine
from app.models.ppm_invoice import PpmInvoice
from app.models.relation_type import RelationType
from app.models.user import User
from app.schemas.ppm import (
    BuildCostKind,
    PpmBuildCostInitiative,
    PpmBuildCostOut,
    PpmBuildCostRow,
)
from app.schemas.ppm_fields import PmlSectionConfig
from app.services import portal_card_filters as pcf
from app.services.calculation_ppm import root_wbs_completion_map
from app.services.card_read_scope import CardReadScope
from app.services.fiscal_year import FISCAL_YEAR_LOOKAHEAD, FISCAL_YEAR_LOOKBACK, fiscal_year_for
from app.services.permission_service import PermissionService
from app.services.portal_card_filters import has_active_card_filters
from app.services.ppm_portfolio_service import (
    INITIATIVE_TYPE,
    PortfolioScope,
    build_group_map,
    load_initiatives,
)
from app.services.ppm_providers import project_providers

PROVIDER_TYPE = "Provider"


def _facet_keys(type_schema: CardType | None) -> set[str]:
    """Mirror of `isFacetField` (frontend/src/lib/fieldFacets.ts)."""
    keys: set[str] = set()
    for section in (type_schema.fields_schema if type_schema else None) or []:
        for field in section.get("fields", []):
            kind = field.get("type")
            if kind == "boolean" or (
                kind in ("single_select", "multiple_select") and field.get("options")
            ):
                keys.add(field["key"])
    return keys


def offered_attribute_filters(
    filters: dict[str, dict], type_schema: CardType | None
) -> dict[str, dict]:
    """Drop the Initiative attribute filters the type no longer offers, silently."""
    entry = filters.get(INITIATIVE_TYPE)
    if entry is None:
        return filters
    facets = _facet_keys(type_schema)
    kept = {k: v for k, v in (entry.get("attrFilters") or {}).items() if k in facets}
    pruned = {**entry, "attrFilters": kept}
    rest = {k: v for k, v in filters.items() if k != INITIATIVE_TYPE}
    return {**rest, INITIATIVE_TYPE: pruned} if has_active_card_filters(pruned) else rest


def row_fiscal_year(
    kind: BuildCostKind, *, fiscal_year: int | None, when: date | None, start_month: int
) -> int | None:
    """A budget row carries its year; a dated cost or invoice row follows the start month."""
    if kind == "budget":
        return fiscal_year
    return fiscal_year_for(when, start_month)


def _window(current: int) -> tuple[int, int]:
    return current - FISCAL_YEAR_LOOKBACK, current + FISCAL_YEAR_LOOKAHEAD


def offered_years(line_years: Iterable[int], current: int) -> list[int]:
    low, high = _window(current)
    return sorted({current, high} | {y for y in line_years if low <= y <= high})


def resolve_fiscal_year(requested: int | None, current: int) -> int:
    if requested is None:
        return current
    low, high = _window(current)
    if not low <= requested <= high:
        raise ValueError(f"fiscal_year {requested} is outside the offered window")
    return requested


def line_kept(
    kind: BuildCostKind,
    parent_provider: str | None,
    effective_provider: str | None,
    picks: set[str],
) -> bool:
    """Provider narrowing on visible provider ids; an invoice is judged as its cost line."""
    if not picks:
        return True
    if kind == "budget":
        return parent_provider in picks
    return parent_provider in picks or effective_provider in picks


def _visible(display: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """``(id, name)`` of a projected Provider; None for none, deleted or unreadable."""
    if display and "id" in display:
        return display["id"], display["name"]
    return None, None


async def _picked_providers(
    db: AsyncSession, read_scope: CardReadScope, filters: dict[str, dict]
) -> set[str]:
    """The readable Providers an Initiative relation filter names."""
    relation_filters = (filters.get(INITIATIVE_TYPE) or {}).get("relationFilters") or {}
    bases = {key: pcf.parse_side_key(key)[0] for key in relation_filters}
    joining: set[str] = set()
    if bases:
        rows = await db.execute(
            select(
                RelationType.key, RelationType.source_type_key, RelationType.target_type_key
            ).where(RelationType.key.in_(set(bases.values())))
        )
        joining = {
            key for key, src, tgt in rows.all() if {src, tgt} == {INITIATIVE_TYPE, PROVIDER_TYPE}
        }
    named = {
        u
        for key, values in relation_filters.items()
        if key == PROVIDER_TYPE or bases[key] in joining
        for u in pcf.uuids(values)
    }
    if not named:
        return set()
    readable = await db.scalars(
        select(Card.id).where(
            Card.id.in_(named),
            Card.type == PROVIDER_TYPE,
            *read_scope.where(Card, mode="module"),
        )
    )
    return {str(card_id) for card_id in readable}


async def build_cost_report(
    db: AsyncSession,
    user: User,
    read_scope: CardReadScope,
    *,
    config: PmlSectionConfig,
    start_month: int,
    current: int,
    fiscal_year: int,
    group_by: str | None,
    filters: dict[str, dict],
    conditions: list[ColumnElement[bool]],
    page: int,
    page_size: int,
) -> PpmBuildCostOut:
    cards = await load_initiatives(db, PortfolioScope(), read_scope=read_scope, extra=conditions)
    access = await PermissionService.card_ids_with_cost_access(db, user, [c.id for c in cards])
    names = {c.id: c.name for c in cards if c.id in access}
    ids = list(names)
    budgets: list[PpmBudgetLine] = []
    costs: list[PpmCostLine] = []
    invoices: list[PpmInvoice] = []
    if ids:
        budgets = list(
            await db.scalars(select(PpmBudgetLine).where(PpmBudgetLine.initiative_id.in_(ids)))
        )
        costs = list(
            await db.scalars(select(PpmCostLine).where(PpmCostLine.initiative_id.in_(ids)))
        )
        invoices = list(
            await db.scalars(select(PpmInvoice).where(PpmInvoice.initiative_id.in_(ids)))
        )
    budget_view: dict[uuid.UUID, dict[str, Any]] = {}
    cost_view = await project_providers(
        db, user, config, budgets, costs, budget_projection=budget_view
    )
    picks = await _picked_providers(db, read_scope, filters)
    budget_providers = {_visible(v["provider"])[0] for v in budget_view.values()}
    narrowed = bool(picks - budget_providers)

    lifetime_budget: defaultdict[uuid.UUID, float] = defaultdict(float)
    lifetime_cost: defaultdict[uuid.UUID, float] = defaultdict(float)
    undated: defaultdict[uuid.UUID, float] = defaultdict(float)
    with_lines: set[uuid.UUID] = set()
    line_years: set[int] = set()
    rows: list[PpmBuildCostRow] = []

    def add(
        kind: BuildCostKind,
        line: PpmBudgetLine | PpmCostLine | PpmInvoice,
        category: str,
        amount: float,
        when: date | None,
        year: int | None,
        parent: dict[str, Any] | None,
        effective: dict[str, Any] | None,
    ) -> None:
        if year is not None:
            line_years.add(year)
        with_lines.add(line.initiative_id)
        if year != fiscal_year or (kind != "budget" and fiscal_year == current + 1):
            return
        parent_id, parent_name = _visible(parent)
        provider_id, provider_name = _visible(effective)
        rows.append(
            PpmBuildCostRow(
                id=str(line.id),
                kind=kind,
                initiative_id=str(line.initiative_id),
                category=category,
                amount=amount,
                fiscal_year=year,
                date=when,
                parent_provider_id=parent_id,
                parent_provider_name=parent_name,
                provider_id=provider_id,
                provider_name=provider_name,
            )
        )

    for budget in budgets:
        shown = budget_view[budget.id]["provider"]
        visible_id = _visible(shown)[0]
        if not line_kept("budget", visible_id, visible_id, picks):
            continue
        amount = float(budget.amount)
        lifetime_budget[budget.initiative_id] += amount
        year = row_fiscal_year(
            "budget", fiscal_year=budget.fiscal_year, when=None, start_month=start_month
        )
        add("budget", budget, budget.category, amount, None, year, shown, shown)

    kept_costs: dict[uuid.UUID, tuple[PpmCostLine, dict[str, Any] | None]] = {}
    for cost in costs:
        budget_shown = budget_view.get(cost.budget_line_id) if cost.budget_line_id else None
        parent = budget_shown["provider"] if budget_shown else None
        effective = cost_view[cost.id]["provider"]
        if not line_kept("cost", _visible(parent)[0], _visible(effective)[0], picks):
            continue
        kept_costs[cost.id] = (cost, parent)
        actual = float(cost.actual)
        lifetime_cost[cost.initiative_id] += actual
        if cost.date is None:
            undated[cost.initiative_id] += actual
        year = row_fiscal_year("cost", fiscal_year=None, when=cost.date, start_month=start_month)
        add("cost", cost, cost.category, actual, cost.date, year, parent, effective)

    for invoice in invoices:
        found = kept_costs.get(invoice.cost_item_id)
        if found is None:
            continue
        cost, parent = found
        year = row_fiscal_year(
            "invoice", fiscal_year=None, when=invoice.invoice_date, start_month=start_month
        )
        add(
            "invoice",
            invoice,
            cost.category,
            float(invoice.amount),
            invoice.invoice_date,
            year,
            parent,
            cost_view[cost.id]["provider"],
        )

    rows.sort(key=lambda r: (r.kind, names[uuid.UUID(r.initiative_id)], r.id))
    offset = (page - 1) * page_size
    initiatives = None
    if page == 1:
        initiatives = await _initiative_list(
            db, read_scope, names, with_lines, group_by, lifetime_budget, lifetime_cost, undated
        )
    return PpmBuildCostOut(
        fiscal_year=fiscal_year,
        current_fiscal_year=current,
        fiscal_year_start=start_month,
        years=offered_years(line_years, current),
        narrowed_by_child_provider=narrowed,
        initiatives=initiatives,
        rows=rows[offset : offset + page_size],
        total=len(rows),
        page=page,
        page_size=page_size,
    )


async def _initiative_list(
    db: AsyncSession,
    read_scope: CardReadScope,
    names: dict[uuid.UUID, str],
    with_lines: set[uuid.UUID],
    group_by: str | None,
    lifetime_budget: dict[uuid.UUID, float],
    lifetime_cost: dict[uuid.UUID, float],
    undated: dict[uuid.UUID, float],
) -> list[PpmBuildCostInitiative]:
    ids = sorted(with_lines, key=lambda i: (names[i], i))
    groups = await build_group_map(db, ids, group_by, read_scope=read_scope) if group_by else {}
    completion = await root_wbs_completion_map(db, ids)
    return [
        PpmBuildCostInitiative(
            id=str(i),
            name=names[i],
            group_id=str(groups[i][0]) if i in groups else None,
            group_name=groups[i][1] if i in groups else None,
            lifetime_budget=lifetime_budget.get(i, 0.0),
            lifetime_cost=lifetime_cost.get(i, 0.0),
            undated_cost=undated.get(i, 0.0),
            completion=completion.get(str(i)),
        )
        for i in ids
    ]
